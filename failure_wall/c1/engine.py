import json
import os
import struct
import threading
import zlib
from collections import OrderedDict, defaultdict
from fnmatch import fnmatchcase


_RECORD = struct.Struct("!II")
_CACHE_ROOTS = 128


class Engine:
    def __init__(self, store_path):
        self._lock = threading.Lock()
        self._nodes = {}
        self._children = defaultdict(set)
        self._watchers = defaultdict(lambda: defaultdict(set))
        self._edges = {}
        self._cache = OrderedDict()
        self._fragments = OrderedDict()
        self._rewired = set()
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
            if adding:
                self._watchers[directory][pattern].add(path)
            else:
                patterns = self._watchers[directory]
                paths = patterns[pattern]
                paths.remove(path)
                if not paths:
                    del patterns[pattern]
                if not patterns:
                    del self._watchers[directory]

    def _outgoing(self, node):
        _, links, watches = node
        if not watches:
            return links
        targets = set(links)
        for directory, pattern, kind, fallback in watches:
            children = self._children.get(directory, ())
            if kind == "each":
                targets.update(child for child in children if fnmatchcase(child.rsplit("/", 1)[1], pattern))
            elif not any(fnmatchcase(child.rsplit("/", 1)[1], pattern) for child in children):
                targets.add(fallback)
        return frozenset(targets)

    def _install(self, changes):
        rebuild = set()
        structural = set()
        fragment_changes = set()
        delta = {}
        membership = []
        for path, node in changes.items():
            old = self._nodes.get(path)
            if old == node:
                continue
            if old is None or node is None:
                structural.add(path)
                fragment_changes.add(path)
                directory = self._parent(path)
                membership.append((directory, path.rsplit("/", 1)[1]))
                if node is None:
                    self._children[directory].remove(path)
                    if not self._children[directory]:
                        del self._children[directory]
                else:
                    self._children[directory].add(path)
            else:
                difference = node[0] - old[0]
                if difference:
                    delta[path] = difference

            old_watches = old[2] if old else ()
            new_watches = node[2] if node else ()
            if old_watches != new_watches:
                self._watch_index(path, old_watches, False)
                self._watch_index(path, new_watches, True)
            if node is None:
                del self._nodes[path]
                del self._edges[path]
            else:
                self._nodes[path] = node
                if old is None or old[1:] != node[1:]:
                    rebuild.add(path)

        for directory, name in membership:
            for pattern, paths in self._watchers.get(directory, {}).items():
                if fnmatchcase(name, pattern):
                    rebuild.update(paths)
        for path in rebuild:
            edges = self._outgoing(self._nodes[path])
            previous = self._edges.get(path)
            if edges != previous:
                self._edges[path] = edges
                structural.add(path)
                if previous is not None and path not in self._rewired:
                    self._rewired.add(path)
                    fragment_changes.add(path)

        # A cached traversal depends on all encountered paths, even absent ones.
        # Changed outgoing edges invalidate only traversals through their source.
        self._refresh(self._cache, structural, delta)
        self._refresh(self._fragments, fragment_changes, delta)

    @staticmethod
    def _refresh(cache, structural, delta):
        if not structural and not delta:
            return
        for root, (seen, count, total, boundary) in list(cache.items()):
            if not seen.isdisjoint(structural):
                del cache[root]
            elif delta:
                cache[root] = seen, count, total + sum(
                    amount for path, amount in delta.items() if path in seen
                ), boundary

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
    def _remember(cache, key, summary):
        cache[key] = summary
        if len(cache) > _CACHE_ROOTS:
            cache.popitem(last=False)

    def _walk(self, root, stop_at_rewiring):
        seen = set()
        boundary = []
        pending = [root]
        count = total = 0
        nodes = self._nodes
        edges = self._edges
        while pending:
            path = pending.pop()
            if path in seen:
                continue
            seen.add(path)
            node = nodes.get(path)
            if node is not None:
                count += 1
                total += node[0]
                if stop_at_rewiring and path in self._rewired:
                    boundary.append(path)
                else:
                    pending.extend(edges[path])
        return seen, count, total, boundary

    def _assemble(self, root):
        # Cache traversals that omit outgoing edges at historically rewired
        # nodes. Follow those edges from the current revision when assembling.
        seen = set()
        pending = [root]
        count = total = 0
        while pending:
            start = pending.pop()
            if start in seen:
                continue
            fragment = self._fragments.get(start)
            if fragment is None:
                fragment = self._walk(start, True)
                self._remember(self._fragments, start, fragment)
            else:
                self._fragments.move_to_end(start)

            paths, size, value, boundary = fragment
            count += size
            total += value
            for duplicate in seen.intersection(paths):
                node = self._nodes.get(duplicate)
                if node is not None:
                    count -= 1
                    total -= node[0]
            for path in boundary:
                if path not in seen:
                    pending.extend(self._edges[path])
            seen.update(paths)
        return seen, count, total, ()

    def _summarize(self, root):
        cached = self._cache.get(root)
        if cached is not None:
            self._cache.move_to_end(root)
            return [cached[1], cached[2]]
        if self._rewired:
            summary = self._assemble(root)
        else:
            summary = self._walk(root, False)
        self._remember(self._cache, root, summary)
        return [summary[1], summary[2]]

    def snapshot(self, roots):
        with self._lock:
            if self._failed:
                raise RuntimeError("store needs recovery")
            return [self._revision, [self._summarize(root) for root in roots]]

    def close(self):
        with self._lock:
            self._log.close()
