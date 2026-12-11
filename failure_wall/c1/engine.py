import errno
import json
import os
import struct
import threading
import zlib
from collections import defaultdict
from fnmatch import fnmatchcase


_RECORD = struct.Struct("!II")
_RESERVE = 64 * 1024


class Component:
    __slots__ = ("members", "total", "outgoing", "incoming", "summary", "certificate", "rank")

    def __init__(self, members, total, rank):
        self.members = members
        self.total = total
        self.outgoing = None
        self.incoming = None
        self.summary = None
        self.certificate = None
        self.rank = rank


class Engine:
    def __init__(self, store_path):
        self._lock = threading.Lock()
        self._nodes = {}
        self._children = defaultdict(set)
        self._watchers = defaultdict(lambda: defaultdict(set))
        self._edges = {}
        self._incoming = defaultdict(set)
        self._groups = {}
        self._dirty = set()
        self._ranked = True
        self._revisions = {}
        self._revision = 0
        self._failed = False
        path = os.fspath(store_path)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_DSYNC, 0o666)
        self._log = os.fdopen(fd, "r+b", buffering=0)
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
            if size == 0 or size > end - complete - _RECORD.size:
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
        self._log.seek(complete)
        self._end = self._capacity = complete

    def _reserve(self, needed):
        if needed <= self._capacity:
            return
        capacity = (needed + _RESERVE - 1) // _RESERVE * _RESERVE
        fd = self._log.fileno()
        try:
            os.posix_fallocate(fd, self._capacity, capacity - self._capacity)
        except OSError as error:
            if error.errno not in (errno.EINVAL, errno.EOPNOTSUPP, errno.ENOSYS):
                raise
            os.ftruncate(fd, capacity)
        self._capacity = capacity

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
        delta = {}
        births, deaths = set(), set()
        membership = []
        previous_edges = {}
        for path, node in changes.items():
            old = self._nodes.get(path)
            if old == node:
                continue
            if old is None or node is None:
                directory = self._parent(path)
                membership.append((directory, path.rsplit("/", 1)[1]))
                if node is None:
                    deaths.add(path)
                    self._children[directory].remove(path)
                    if not self._children[directory]:
                        del self._children[directory]
                else:
                    births.add(path)
                    self._children[directory].add(path)
            elif old[0] != node[0]:
                delta[path] = node[0] - old[0]

            old_watches = old[2] if old else ()
            new_watches = node[2] if node else ()
            if old_watches != new_watches:
                self._watch_index(path, old_watches, False)
                self._watch_index(path, new_watches, True)
            if node is None:
                del self._nodes[path]
                previous_edges[path] = self._edges.pop(path)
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
            old = self._edges.get(path, frozenset())
            self._edges[path] = edges
            if old != edges:
                previous_edges[path] = old

        for path, old in previous_edges.items():
            current = self._edges.get(path, frozenset())
            for target in old - current:
                sources = self._incoming[target]
                sources.remove(path)
                if not sources:
                    del self._incoming[target]
            for target in current - old:
                self._incoming[target].add(path)

        if not self._groups or len(previous_edges) + len(births) + len(deaths) > 2048:
            self._groups.clear()
            ordered = [self._replace(members, rank) for rank, members in
                       enumerate(self._components(set(self._nodes)))]
            for group in ordered:
                self._out(group)
                self._in(group)
            # Linear suffixes need no set materialization and can share their
            # already computed tail until an actual ancestor is edited.
            for group in reversed(ordered):
                edges = group.outgoing
                if not edges:
                    group.summary = len(group.members), group.total
                elif len(edges) == 1:
                    tail = next(iter(edges)).summary
                    if tail is not None:
                        group.summary = len(group.members) + tail[0], group.total + tail[1]
            self._ranked = True
            self._dirty.clear()
            return

        groups = self._groups
        self._dirty.clear()
        for path, difference in delta.items():
            group = groups[path]
            group.total += difference
            self._dirty.add(group)

        # Removing edges or vertices can split only the old components that
        # contained them. Adding edges can subsequently join components.
        suspect = {}
        deleted_vertices = set()
        inserted = set()
        for source, old in previous_edges.items():
            current = self._edges.get(source, frozenset())
            group = groups.get(source)
            removed, added = old - current, current - old
            if group is not None:
                for target in removed:
                    target_group = groups.get(target)
                    if target_group is group:
                        certificate = group.certificate
                        if certificate is None or (source, target) in certificate:
                            suspect.setdefault(group, []).append((source, target))
                    elif target_group is not None:
                        group.outgoing = target_group.incoming = None
                        self._dirty.add(group)
                for target in added:
                    target_group = groups.get(target)
                    if target_group is not None and target_group is not group:
                        group.outgoing = target_group.incoming = None
                        self._dirty.add(group)
            else:
                for target in added:
                    target_group = groups.get(target)
                    if target_group is not None:
                        target_group.incoming = None
            inserted.update((source, target) for target in added if target in self._nodes)
        for path in deaths:
            group = groups.pop(path)
            group.members.remove(path)
            group.outgoing = group.incoming = None
            suspect.setdefault(group, [])
            deleted_vertices.add(group)
            self._dirty.add(group)
            for source in self._incoming.get(path, ()):
                source_group = groups.get(source)
                if source_group is not None:
                    source_group.outgoing = None
                    self._dirty.add(source_group)
        for path in births:
            self._replace({path}, -1)
            self._ranked = False
            inserted.update((source, path) for source in self._incoming.get(path, ()))
        for group, removed in suspect.items():
            if group in deleted_vertices:
                self._split(group, True)
            elif not self._repair_certificate(group, removed):
                self._split(group, False)
        if self._ranked:
            descending = {(source, target) for source, target in inserted
                          if groups[source].rank >= groups[target].rank}
            if any(groups[source].rank > groups[target].rank for source, target in descending):
                self._ranked = False
            inserted = descending
        for source, target in inserted:
            first, last = groups[source], groups[target]
            local_rank = first.rank if self._ranked else None
            self._merge_if_cycle(first, last, local_rank)
        self._invalidate_summaries()

    def _components(self, subset):
        """Iterative Kosaraju within a set of existing vertices."""
        if len(subset) <= 1:
            if subset:
                yield subset
            return
        edges = self._edges
        incoming = self._incoming
        visited = set()
        order = []
        for start in subset:
            if start in visited:
                continue
            visited.add(start)
            pending = [(start, iter(edges[start]))]
            while pending:
                path, targets = pending[-1]
                for target in targets:
                    if target in subset and target not in visited:
                        visited.add(target)
                        pending.append((target, iter(edges[target])))
                        break
                else:
                    order.append(path)
                    pending.pop()
        for start in reversed(order):
            if start not in visited:
                continue
            visited.remove(start)
            members = {start}
            pending = [start]
            while pending:
                for source in incoming.get(pending.pop(), ()):
                    if source in visited:
                        visited.remove(source)
                        members.add(source)
                        pending.append(source)
            yield members

    def _replace(self, members, rank):
        groups, nodes = self._groups, self._nodes
        group = Component(members, sum(nodes[path][0] for path in members), rank)
        for path in members:
            groups[path] = group
        self._dirty.add(group)
        for path in members:
            for source in self._incoming.get(path, ()):
                parent = groups.get(source)
                if parent is not None:
                    parent.outgoing = None
                    self._dirty.add(parent)
            for target in self._edges[path]:
                child = groups.get(target)
                if child is not None:
                    child.incoming = None
        return group

    def _certificate(self, members):
        """Edges in forward and reverse spanning trees certify strong connectivity."""
        if len(members) <= 1:
            return frozenset()
        result = set()
        start = next(iter(members))
        for reverse, lookup in ((False, self._edges.get), (True, self._incoming.get)):
            visited = {start}
            pending = [start]
            while pending:
                node = pending.pop()
                for other in lookup(node, ()):
                    if other in members and other not in visited:
                        visited.add(other)
                        pending.append(other)
                        result.add((other, node) if reverse else (node, other))
        return result

    def _repair_certificate(self, group, removed):
        certificate = group.certificate
        members = group.members
        if not certificate or len(members) <= 350:
            return False
        replacements = set()
        for source, target in removed:
            parents = {source: None}
            pending = [source]
            while pending and target not in parents and len(parents) <= 128:
                path = pending.pop()
                for other in self._edges[path]:
                    if other in members and other not in parents:
                        parents[other] = path
                        pending.append(other)
            if target not in parents:
                return False
            while target != source:
                parent = parents[target]
                replacements.add((parent, target))
                target = parent
        certificate.difference_update(removed)
        certificate.update(replacements)
        if len(certificate) > 3 * len(members):
            group.certificate = self._certificate(members)
        return True

    def _split(self, group, lost_vertex):
        pieces = list(self._components(group.members))
        if len(pieces) == 1:
            if lost_vertex:
                group.total = sum(self._nodes[path][0] for path in group.members)
            group.certificate = self._certificate(group.members)
        else:
            for members in pieces:
                self._replace(members, group.rank)

    def _out(self, group):
        outgoing = group.outgoing
        if outgoing is None:
            lookup = self._groups.get
            edges = self._edges
            outgoing = {lookup(target) for path in group.members for target in edges[path]}
            outgoing.discard(group)
            outgoing.discard(None)
            group.outgoing = outgoing
        return outgoing

    def _in(self, group):
        incoming = group.incoming
        if incoming is None:
            groups = self._groups
            incoming = {groups[source] for path in group.members
                        for source in self._incoming.get(path, ())}
            incoming.discard(group)
            group.incoming = incoming
        return incoming

    def _invalidate_summaries(self):
        seen = self._dirty
        pending = list(seen)
        while pending:
            group = pending.pop()
            # Replaced components are unreachable from current paths.
            if not group.members or self._groups[next(iter(group.members))] is not group:
                continue
            group.summary = None
            for predecessor in self._in(group):
                if predecessor not in seen:
                    seen.add(predecessor)
                    pending.append(predecessor)
        seen.clear()

    def _closure(self, group, rank=None):
        visited = {group}
        pending = [group]
        while pending:
            for other in self._out(pending.pop()):
                if other not in visited and (rank is None or other.rank == rank):
                    visited.add(other)
                    pending.append(other)
        return visited

    def _merge_if_cycle(self, source, target, rank):
        if source is target:
            return
        forward = self._closure(target, rank)
        if source not in forward:
            return
        strong = {source}
        pending = [source]
        groups = self._groups
        while pending:
            for path in pending.pop().members:
                for predecessor in self._incoming.get(path, ()):
                    group = groups[predecessor]
                    if group in forward and group not in strong:
                        strong.add(group)
                        pending.append(group)
        self._replace(set().union(*(group.members for group in strong)), source.rank)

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
                end = self._end + len(record)
                self._reserve(end)
                remaining = memoryview(record)
                # The descriptor is opened O_DSYNC. An acknowledged record is
                # durable as soon as the last blocking write returns.
                while remaining:
                    remaining = remaining[self._log.write(remaining):]
                self._end = end
                self._install(changes)
                self._revision += 1
                self._revisions[txid] = self._revision
            except BaseException:
                self._failed = True
                raise
            return self._revision

    def _summarize(self, group):
        chain = []
        while group.summary is None:
            outgoing = self._out(group)
            if not outgoing:
                group.summary = len(group.members), group.total
            elif len(outgoing) == 1:
                chain.append(group)
                group = next(iter(outgoing))
            else:
                reachable = self._closure(group)
                group.summary = (sum(len(other.members) for other in reachable),
                                 sum(other.total for other in reachable))
        count, total = group.summary
        for parent in reversed(chain):
            count += len(parent.members)
            total += parent.total
            parent.summary = count, total
        return count, total

    def snapshot(self, roots):
        with self._lock:
            if self._failed:
                raise RuntimeError("store needs recovery")
            lookup = self._groups.get
            answers = []
            for root in roots:
                group = lookup(root)
                if group is None:
                    answers.append([0, 0])
                else:
                    answers.append(list(group.summary or self._summarize(group)))
            return [self._revision, answers]

    def close(self):
        with self._lock:
            self._log.close()
