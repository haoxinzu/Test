import json
import os
import struct
import threading
import zlib
from collections import OrderedDict, defaultdict
from fnmatch import fnmatchcase


_RECORD = struct.Struct("!II")
_CACHE_ROOTS = 128
_CACHE_FRAGMENTS = 2048
_FRAGMENT_CACHE_BYTES = 64 << 20


def _set_bit(bits, index):
    byte, offset = divmod(index, 8)
    bits[byte] |= 1 << offset


class _Values:
    """Bit planes of positive and negative magnitudes, plus live membership."""

    def __init__(self):
        self._planes = {}
        self._weights = {}
        self._dirty = set()
        self._presence = bytearray()
        self._live = 0
        self._membership_changed = False

    @staticmethod
    def _flip(bits, index):
        byte, offset = divmod(index, 8)
        if byte >= len(bits):
            bits.extend(bytes(max(byte + 1, 2 * len(bits)) - len(bits)))
        bits[byte] ^= 1 << offset

    def change(self, index, old, new):
        if (old is None) != (new is None):
            self._flip(self._presence, index)
            self._membership_changed = True
        old = old or 0
        new = new or 0
        for old_part, new_part, sign in (
            (max(old, 0), max(new, 0), 1),
            (max(-old, 0), max(-new, 0), -1),
        ):
            toggled = old_part ^ new_part
            while toggled:
                bit = toggled & -toggled
                weight = sign * bit
                plane = self._planes.get(weight)
                if plane is None:
                    plane = self._planes[weight] = bytearray()
                self._flip(plane, index)
                self._dirty.add(weight)
                toggled ^= bit

    def summarize(self, paths):
        if self._membership_changed:
            self._live = int.from_bytes(self._presence, "little")
            self._membership_changed = False
        for weight in self._dirty:
            self._weights[weight] = int.from_bytes(self._planes[weight], "little")
        self._dirty.clear()
        total = sum(weight * (bits & paths).bit_count()
                    for weight, bits in self._weights.items())
        return [(self._live & paths).bit_count(), total]


class Engine:
    def __init__(self, store_path):
        self._lock = threading.Lock()
        self._nodes = {}
        self._children = defaultdict(set)
        self._watchers = defaultdict(dict)
        self._edges = {}
        self._cache = OrderedDict()
        self._fragments = OrderedDict()
        self._bridges = {}
        self._volatile_links = set()
        self._ids = {}
        self._values = _Values()
        self._revisions = {}
        self._revision = 0
        self._failed = False
        path = os.fspath(store_path)
        self._log = open(path, "a+b", buffering=0)
        try:
            self._recover()
            # Make the directory entry durable before any transaction can return.
            parent = os.open(os.path.dirname(path) or ".", os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        except BaseException:
            self._log.close()
            raise

    def _recover(self):
        self._log.seek(0)
        end = os.fstat(self._log.fileno()).st_size
        complete = 0
        while end - complete >= _RECORD.size:
            size, checksum = _RECORD.unpack(self._log.read(_RECORD.size))
            if size > end - complete - _RECORD.size:
                break
            data = self._log.read(size)
            if len(data) != size or zlib.crc32(data) != checksum:
                break
            txid, operations = json.loads(data)
            self._install(self._changes(operations))
            self._revision += 1
            self._revisions[txid] = self._revision
            complete += _RECORD.size + size
        if end != complete:
            self._log.truncate(complete)
            os.fsync(self._log.fileno())

    @staticmethod
    def _changes(operations):
        changes = {}
        for operation in operations:
            kind, path, *fields = operation
            if kind == "put":
                value, links, watches = fields
                changes[path] = value, frozenset(links), frozenset(map(tuple, watches))
            else:
                changes[path] = None
        return changes

    @staticmethod
    def _parent(path):
        return path.rpartition("/")[0] or "/"

    def _watch_index(self, path, watches, adding):
        for directory, pattern in {(watch[0], watch[1]) for watch in watches}:
            patterns = self._watchers[directory]
            if adding:
                if pattern not in patterns:
                    matches = {child for child in self._children.get(directory, ())
                               if fnmatchcase(child.rpartition("/")[2], pattern)}
                    patterns[pattern] = set(), matches
                patterns[pattern][0].add(path)
            else:
                watchers, _ = patterns[pattern]
                watchers.remove(path)
                if not watchers:
                    del patterns[pattern]
                if not patterns:
                    del self._watchers[directory]

    def _split_links(self, path, links):
        if path in self._volatile_links:
            return frozenset(), links
        directory = self._parent(path)
        internal = frozenset(target for target in links if self._parent(target) == directory)
        return internal, links - internal

    def _outgoing(self, path, node):
        _, links, watches = node
        internal, bridges = self._split_links(path, links)
        if not watches:
            return internal, bridges
        targets = set(internal)
        for directory, pattern, kind, fallback in watches:
            _, matches = self._watchers[directory][pattern]
            if kind == "each":
                targets.update(matches)
            elif not matches:
                targets.add(fallback)
        return frozenset(targets), bridges

    def _install(self, changes):
        rebuild = set()
        structural = set()
        fragment_changes = set()
        bridge_changes = set()
        membership = []
        for path, node in changes.items():
            old = self._nodes.get(path)
            if old == node:
                continue
            index = self._index(path)
            if old is None or node is None or old[0] != node[0]:
                self._values.change(index, old[0] if old else None, node[0] if node else None)
            if old is None or node is None:
                structural.add(path)
                fragment_changes.add(path)
                parent, _, name = path.rpartition("/")
                directory = parent or "/"
                membership.append((directory, name, path, node is not None))
                if node is None:
                    self._children[directory].remove(path)
                    if not self._children[directory]:
                        del self._children[directory]
                else:
                    self._children[directory].add(path)

            old_watches = old[2] if old else ()
            new_watches = node[2] if node else ()
            if old_watches != new_watches:
                self._watch_index(path, old_watches, False)
                self._watch_index(path, new_watches, True)
            if node is None:
                del self._nodes[path]
                del self._edges[path]
                self._bridges.pop(path, None)
            else:
                self._nodes[path] = node
                if old is None or old[1:] != node[1:]:
                    rebuild.add(path)
                if old is not None and old[1] != node[1] and path not in self._volatile_links:
                    old_internal, _ = self._split_links(path, old[1])
                    new_internal, _ = self._split_links(path, node[1])
                    if old_internal != new_internal:
                        self._volatile_links.add(path)

        for directory, name, child, present in membership:
            for pattern, (watchers, matches) in self._watchers.get(directory, {}).items():
                if fnmatchcase(name, pattern):
                    # Indexes created mid-transaction can already include this change.
                    if present:
                        matches.add(child)
                    else:
                        matches.discard(child)
                    rebuild.update(watchers)
        for path in rebuild:
            edges, bridges = self._outgoing(path, self._nodes[path])
            previous = self._edges.get(path)
            if edges != previous:
                self._edges[path] = edges
                structural.add(path)
                fragment_changes.add(path)
                for target in edges if previous is None else edges - previous:
                    self._index(target)
            if bridges != self._bridges.get(path) and (bridges or path in self._bridges):
                if path not in self._bridges:
                    fragment_changes.add(path)
                self._bridges[path] = bridges
                bridge_changes.add(path)
                structural.add(path)
                for target in bridges:
                    self._index(target)

        # Include absent targets so creating a previously absent node invalidates
        # every traversal that could begin following its outgoing edges.
        self._invalidate(structural, fragment_changes, bridge_changes)

    def _index(self, path):
        return self._ids.setdefault(path, len(self._ids))

    def _mask(self, paths):
        if len(paths) == 1:
            return 1 << self._ids[next(iter(paths))]
        bits = bytearray((len(self._ids) + 7) // 8)
        for path in paths:
            _set_bit(bits, self._ids[path])
        return int.from_bytes(bits, "little")

    def _invalidate(self, structural, fragment_changes, bridge_changes):
        if structural and self._cache:
            changed = self._mask(structural)
            for root, paths in list(self._cache.items()):
                if paths & changed:
                    del self._cache[root]
        if (fragment_changes or bridge_changes) and self._fragments:
            changed = self._mask(fragment_changes) if fragment_changes else 0
            for root, (paths, boundary, exits) in list(self._fragments.items()):
                if paths & changed:
                    del self._fragments[root]
                elif exits is not None and not boundary.isdisjoint(bridge_changes):
                    self._fragments[root] = paths, boundary, None

    def apply(self, txid, operations):
        with self._lock:
            if self._failed:
                raise RuntimeError("store needs recovery")
            if txid in self._revisions:
                return self._revisions[txid]
            changes = self._changes(operations)
            data = json.dumps([txid, operations], separators=(",", ":")).encode()
            record = _RECORD.pack(len(data), zlib.crc32(data)) + data
            try:
                remaining = memoryview(record)
                while remaining:
                    remaining = remaining[self._log.write(remaining):]
                os.fsync(self._log.fileno())
                self._install(changes)
                self._revision += 1
                self._revisions[txid] = self._revision
            except BaseException:
                self._failed = True
                raise
            return self._revision

    @staticmethod
    def _remember(cache, key, summary, limit):
        cache[key] = summary
        while len(cache) > limit:
            cache.popitem(last=False)

    def _walk(self, root):
        seen = set()
        boundary = set()
        bits = bytearray((len(self._ids) + 7) // 8)
        pending = [root]
        ids = self._ids
        edges = self._edges
        bridges = self._bridges
        while pending:
            path = pending.pop()
            if path in seen:
                continue
            seen.add(path)
            _set_bit(bits, ids[path])
            targets = edges.get(path)
            if targets is not None:
                if path in bridges:
                    boundary.add(path)
                pending.extend(targets)
        return int.from_bytes(bits, "little"), boundary

    def _assemble(self, root):
        # Fragments follow stable local links and watch edges. Their exits
        # depend separately on the current outgoing bridge links.
        seen = 0
        pending = {root}
        processed = set()
        bytes_per_fragment = (len(self._ids) + 7) // 8
        singletons = bytearray(bytes_per_fragment)
        limit = min(_CACHE_FRAGMENTS, _FRAGMENT_CACHE_BYTES // bytes_per_fragment)
        while pending:
            start = pending.pop()
            if start in processed:
                continue
            processed.add(start)
            index = self._ids[start]
            if (seen >> index) & 1:
                continue
            complete = self._cache.get(start)
            if complete is not None:
                # An exact cached traversal already includes all of its exits.
                seen |= complete
                continue
            if not self._edges.get(start):
                _set_bit(singletons, index)
                pending.update(self._bridges.get(start, ()))
                continue
            fragment = self._fragments.get(start)
            if fragment is None:
                paths, boundary = self._walk(start)
                exits = None
                cacheable = paths.bit_count() > 8
            else:
                paths, boundary, exits = fragment
                self._fragments.move_to_end(start)
                cacheable = True
            if exits is None:
                exits = set()
                for path in boundary:
                    exits.update(self._bridges[path])
                if cacheable:
                    self._remember(self._fragments, start, (paths, boundary, exits), limit)

            seen |= paths
            pending.update(exits)
        return seen | int.from_bytes(singletons, "little")

    def _summarize(self, root, summaries):
        if root not in self._nodes:
            return [0, 0]
        cached = self._cache.get(root)
        if cached is None:
            cached = self._assemble(root)
            self._remember(self._cache, root, cached, _CACHE_ROOTS)
        else:
            self._cache.move_to_end(root)
        summary = summaries.get(cached)
        if summary is None:
            summary = summaries[cached] = self._values.summarize(cached)
        return summary.copy()

    def snapshot(self, roots):
        with self._lock:
            if self._failed:
                raise RuntimeError("store needs recovery")
            summaries = {}
            return [self._revision, [self._summarize(root, summaries) for root in roots]]

    def close(self):
        with self._lock:
            self._log.close()
