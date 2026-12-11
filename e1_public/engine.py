"""A segmented durable journal and an index of snapshot-visible intervals."""
from array import array
from bisect import bisect_left, bisect_right
from collections import OrderedDict
import os
from pathlib import Path
import shutil
from struct import Struct
import zlib


_MAGIC = b"E1JOURNAL\x01"
_FRAME = Struct("<QBI")
_U64 = Struct("<Q")
_BATCH = Struct("<QI")
_PUT = Struct("<qQ")
_ROW = Struct("<qQQQ")
_KEY = Struct("<q")
_NAME = Struct("<QI")
_END = 0x9ABF52D9043E7C61
_COMMIT, _PIN, _UNPIN, _STATE, _ROWS, _PACKED_ROWS, _PUNCHED = range(7)
_MIN_KEY = -(1 << 63)
_MAX_KEY = (1 << 63) - 1
_COPY_CHUNK = 2 * 1024 * 1024
_SEGMENT_BYTES = 128 << 20
_SEGMENT_SHIFT = 30
_SEGMENT_MASK = (1 << _SEGMENT_SHIFT) - 1
_INDEX_SLAB = 4096
_REPLAY_PREFIX = 4096


def _hole_puncher():
    """Use Linux hole punching when supported by the underlying filesystem."""
    from ctypes import CDLL, c_int, c_int64
    punch = getattr(CDLL(None, use_errno=True), "fallocate", None)
    if punch is not None:
        punch.argtypes = (c_int, c_int, c_int64, c_int64)
        punch.restype = c_int
    return punch


class _VersionTable:
    """Fixed-width columns keep a large version index within the memory cap."""

    def __init__(self):
        self.begin = array("Q")
        self.end = array("Q")
        self.offset = array("Q")
        self.size = array("I")
        self.key = array("q")
        self.free = array("I")
        self.next_slot = 0

    def add(self, key, begin, end, offset, size):
        if self.free:
            index = self.free.pop()
        else:
            index = self.next_slot
            if index == len(self.begin):
                zeros = array("Q", [0]) * _INDEX_SLAB
                self.begin.extend(zeros)
                self.end.extend(zeros)
                self.offset.extend(zeros)
                self.size.extend(array("I", [0]) * _INDEX_SLAB)
                self.key.extend(array("q", [0]) * _INDEX_SLAB)
            self.next_slot += 1
        self.begin[index] = begin
        self.end[index] = end
        self.offset[index] = offset
        self.size[index] = size
        self.key[index] = key
        return index


def _writev(fd, offset, buffers):
    """Write all vectors, handling both short writes and IOV_MAX."""
    for start in range(0, len(buffers), 1024):
        pending = buffers[start:start + 1024]
        while pending:
            total = sum(map(len, pending))
            written = os.pwritev(fd, pending, offset)
            if not written:
                raise OSError("short journal write")
            offset += written
            if written == total:
                break
            while pending and written >= len(pending[0]):
                written -= len(pending.pop(0))
            if written:
                pending[0] = memoryview(pending[0])[written:]


def _read(fd, size, offset):
    if not size:
        return b""
    value = os.pread(fd, size, offset)
    if len(value) != size:
        raise OSError("truncated journal")
    return value


def _encode_name(name, revision):
    text = name.encode("utf-8", "surrogatepass")
    return _NAME.pack(revision, len(text)) + text


def _decode_name(data, start=0):
    revision, size = _NAME.unpack_from(data, start)
    start += _NAME.size
    return data[start:start + size].decode("utf-8", "surrogatepass"), revision, start + size


def _valid_key(key):
    return isinstance(key, int) and _MIN_KEY <= key <= _MAX_KEY


def _put_uint(output, value):
    while value >= 128:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)


def _get_uint(data, index):
    value, shift = 0, 0
    byte = data[index]
    while byte & 128:
        value |= (byte & 127) << shift
        shift += 7
        index += 1
        byte = data[index]
    return value | (byte << shift), index + 1


def _pack_rows(metadata, views):
    """Encode positions among retained views and share the key across rows."""
    output = bytearray()
    previous_key, previous_end = None, 0
    for key, begin, end, size in _ROW.iter_unpack(metadata):
        first = bisect_left(views, begin)
        stop = bisect_left(views, end) if end else len(views)
        span = stop - first
        new_key = key != previous_key
        if new_key:
            previous_end = 0
        code = ((first - previous_end) << 2) | (int(span > 1) << 1) | new_key
        _put_uint(output, code)
        if new_key:
            output.extend(_KEY.pack(key))
        if span > 1:
            _put_uint(output, span - 2)
        _put_uint(output, size)
        previous_key, previous_end = key, stop
    return zlib.compress(output, 1)


def _unpack_rows(metadata, views):
    data = zlib.decompress(metadata)
    index, key, previous_end = 0, 0, 0
    while index < len(data):
        code, index = _get_uint(data, index)
        if code & 1:
            key = _KEY.unpack_from(data, index)[0]
            index += _KEY.size
            previous_end = 0
        first = previous_end + (code >> 2)
        span = 1
        if code & 2:
            span, index = _get_uint(data, index)
            span += 2
        size, index = _get_uint(data, index)
        stop = first + span
        yield key, views[first], views[stop] if stop < len(views) else 0, size
        previous_end = stop


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class _Journal:
    """Frames stay within one segment. Addresses encode segment and offset."""

    def __init__(self, directory, *, staged=False):
        self.directory = directory
        self.staged = staged
        self.directory.mkdir(exist_ok=not staged)
        self.count = sum(1 for _ in directory.glob("part-*.log"))
        self.fds = OrderedDict()
        if not self.count:
            self._roll()
        self.offset = os.fstat(self.fd(self.count - 1)).st_size

    def path(self, number):
        return self.directory / f"part-{number:08d}.log"

    def _cache(self, number, fd):
        if len(self.fds) == 24:
            _, old = self.fds.popitem(last=False)
            os.close(old)
        self.fds[number] = fd
        return fd

    def fd(self, number):
        fd = self.fds.get(number)
        if fd is not None:
            self.fds.move_to_end(number)
            return fd
        return self._cache(number, os.open(self.path(number), os.O_RDWR))

    def _roll(self):
        if self.staged and self.count:
            self.sync()
        path = self.path(self.count)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            _writev(fd, 0, [_MAGIC])
            if not self.staged:
                os.fdatasync(fd)
                _sync_directory(self.directory)
        except BaseException:
            os.close(fd)
            path.unlink(missing_ok=True)
            raise
        self._cache(self.count, fd)
        self.count += 1
        self.offset = len(_MAGIC)

    def frames(self):
        for number in range(self.count):
            fd = self.fd(number)
            limit = os.fstat(fd).st_size
            last = number == self.count - 1
            if last and limit < len(_MAGIC):
                # A kill during segment creation may leave only a header prefix.
                _writev(fd, 0, [_MAGIC])
                os.fdatasync(fd)
                limit = len(_MAGIC)
            if _read(fd, len(_MAGIC), 0) != _MAGIC:
                raise ValueError("unknown journal format")
            offset = len(_MAGIC)
            while offset + _FRAME.size + _U64.size <= limit:
                prefix = _read(fd, min(_REPLAY_PREFIX, limit - offset), offset)
                size, kind, meta_size = _FRAME.unpack_from(prefix)
                if not _FRAME.size + meta_size + _U64.size <= size <= limit - offset:
                    break
                footer = size - _U64.size
                if size <= len(prefix):
                    marker = _U64.unpack_from(prefix, footer)[0]
                else:
                    marker = _U64.unpack(_read(fd, _U64.size, offset + footer))[0]
                if marker != size ^ _END:
                    break
                meta_end = _FRAME.size + meta_size
                if meta_end <= len(prefix):
                    metadata = prefix[_FRAME.size:meta_end]
                else:
                    metadata = _read(fd, meta_size, offset + _FRAME.size)
                yield kind, metadata, (number << _SEGMENT_SHIFT) + offset + meta_end
                offset += size
            if offset != limit:
                if not last:
                    raise ValueError("incomplete sealed segment")
                os.ftruncate(fd, offset)
                os.fdatasync(fd)
            if last:
                self.offset = offset

    def append(self, kind, metadata, values=(), *, durable=False):
        size = _FRAME.size + len(metadata) + sum(map(len, values)) + _U64.size
        if self.offset + size > _SEGMENT_BYTES and self.offset > len(_MAGIC):
            self._roll()
        start = self.offset
        number = self.count - 1
        fd = self.fd(number)
        vectors = [_FRAME.pack(size, kind, len(metadata)), metadata, *values,
                   _U64.pack(size ^ _END)]
        try:
            _writev(fd, start, vectors)
            if durable:
                os.fdatasync(fd)
        except BaseException:
            self.rollback(start)
            raise
        self.offset = start + size
        return start, (number << _SEGMENT_SHIFT) + start + _FRAME.size + len(metadata)

    def rollback(self, offset):
        os.ftruncate(self.fd(self.count - 1), offset)
        self.offset = offset
        self.sync()

    def sync(self):
        os.fdatasync(self.fd(self.count - 1))

    def read(self, address, size):
        if not size:
            return b""
        return _read(self.fd(address >> _SEGMENT_SHIFT), size, address & _SEGMENT_MASK)

    def blocks(self):
        total = self.directory.stat().st_blocks
        for number in range(self.count):
            if number in self.fds:
                total += os.fstat(self.fds[number]).st_blocks
            else:
                total += self.path(number).stat().st_blocks
        return total

    def close(self):
        for fd in self.fds.values():
            os.close(fd)
        self.fds.clear()


class Engine:
    def __init__(self, root, hook=None, *, storage_budget=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.hook = hook
        budget = storage_budget or {"settled_factor": 1.6, "settled_slack_bytes": 8 << 20}
        self.factor = budget["settled_factor"]
        self.slack = budget["settled_slack_bytes"]
        if self.factor < 1 or self.slack < 0:
            raise ValueError("invalid settled storage budget")
        self.selector = self.root / "e1.current"
        self.selector_temp = self.root / "e1.current.tmp"
        self.selected = self.selector.exists()
        self.generation = int(self.selector.read_bytes()) if self.selected else 0
        if self.generation not in (0, 1):
            raise ValueError("unknown journal generation")
        self.journal = _Journal(self._generation_path(self.generation))
        try:
            self._load()
            if not self.selected:
                _sync_directory(self.root)
            self.selector_temp.unlink(missing_ok=True)
            self._remove_generation(1 - self.generation)
        except BaseException:
            self.close()
            raise

    def _generation_path(self, generation):
        return self.root / f"e1.gen-{generation}"

    def _remove_generation(self, generation):
        path = self._generation_path(generation)
        if path.exists():
            shutil.rmtree(path)

    def _select(self, generation):
        with self.selector_temp.open("wb") as stream:
            stream.write(str(generation).encode())
            stream.flush()
            os.fdatasync(stream.fileno())
        os.replace(self.selector_temp, self.selector)

    def _event(self, label):
        if self.hook is not None:
            self.hook(label)

    def _load(self):
        self.revision = 0
        self.pins = {}
        self.pin_counts = {}
        self.pin_revisions = []
        self.kept_by = {}
        self.versions = {}
        self.records = _VersionTable()
        self.keys = []
        self.keys_dirty = False
        self.live_bytes = 0
        self.retired = []
        for kind, metadata, payload in self.journal.frames():
            if kind == _COMMIT:
                revision, deleted = _BATCH.unpack_from(metadata)
                split = _BATCH.size + deleted * _KEY.size
                removals = _KEY.iter_unpack(memoryview(metadata)[_BATCH.size:split])
                rows = _PUT.iter_unpack(memoryview(metadata)[split:])
                self._apply_commit(revision, removals, rows, payload)
            elif kind == _PIN:
                name, revision, _ = _decode_name(metadata)
                self._apply_pin(name, revision)
            elif kind == _UNPIN:
                name, _, _ = _decode_name(metadata)
                self._apply_unpin(name)
            elif kind == _STATE:
                self.revision = _U64.unpack_from(metadata)[0]
                position = _U64.size
                while position < len(metadata):
                    name, revision, position = _decode_name(metadata, position)
                    self._apply_pin(name, revision)
            elif kind in (_ROWS, _PACKED_ROWS):
                rows = (_unpack_rows(metadata, self._views()) if kind == _PACKED_ROWS
                        else _ROW.iter_unpack(metadata))
                for key, begin, stop, length in rows:
                    row = self._add(key, begin, stop, payload, length)
                    if stop:
                        keeper = self.pin_revisions[bisect_left(self.pin_revisions, stop) - 1]
                        self.kept_by[keeper].append(row)
                    payload += length
            elif kind == _PUNCHED:
                self.retired.clear()
            else:
                raise ValueError("unknown journal frame")

    def _append(self, kind, metadata, values=()):
        if self.hook is None:
            return self.journal.append(kind, metadata, values, durable=True)[1]
        start, payload = self.journal.append(kind, metadata, values)
        try:
            self._event("transaction.written")
            self.journal.sync()
        except BaseException:
            self.journal.rollback(start)
            raise
        return payload

    def _sorted_keys(self):
        if self.keys_dirty:
            self.keys = sorted(self.versions)
            self.keys_dirty = False
        return self.keys

    def _add(self, key, begin, end, offset, size):
        row = self.records.add(key, begin, end, offset, size)
        rows = self.versions.get(key)
        if rows is None:
            self.versions[key] = array("I", [row])
            self.keys_dirty = True
        else:
            rows.append(row)
        self.live_bytes += size
        return row

    def _end(self, key, rows, revision):
        old = rows[-1]
        if not self.records.end[old]:
            self.records.end[old] = revision
            if self.pin_revisions and self.pin_revisions[-1] >= self.records.begin[old]:
                self.kept_by[self.pin_revisions[-1]].append(old)
            else:
                rows.pop()
                self._retire(old)
                if not rows:
                    del self.versions[key]
                    self.keys_dirty = True

    def _retire(self, row):
        records = self.records
        size = records.size[row]
        self.live_bytes -= size
        records.free.append(row)
        if size and len(self.retired) < 131072:
            # Coalesce adjacent extents as they retire. This list is a hint
            # for punching, so it can be bounded independently of history.
            start = records.offset[row]
            stop = start + size
            if self.retired:
                left, right = self.retired[-1]
                if right == start:
                    self.retired[-1] = (left, stop)
                    return
                if stop == left:
                    self.retired[-1] = (start, right)
                    return
            self.retired.append((start, stop))

    def _apply_commit(self, revision, removals, puts, payload):
        for (key,) in removals:
            self._end(key, self.versions[key], revision)
        for key, size in puts:
            if key in self.versions:
                self._end(key, self.versions[key], revision)
            self._add(key, revision, 0, payload, size)
            payload += size
        self.revision = revision

    def _apply_pin(self, name, revision):
        self.pins[name] = revision
        count = self.pin_counts.get(revision, 0)
        self.pin_counts[revision] = count + 1
        if not count:
            self.pin_revisions.insert(bisect_left(self.pin_revisions, revision), revision)
            self.kept_by[revision] = array("I")

    def _apply_unpin(self, name):
        revision = self.pins.pop(name)
        count = self.pin_counts[revision]
        if count > 1:
            self.pin_counts[revision] = count - 1
            return
        del self.pin_counts[revision]
        index = bisect_left(self.pin_revisions, revision)
        self.pin_revisions.pop(index)
        previous = self.pin_revisions[index - 1] if index else -1
        # A closed version belongs to its newest observing revision. When
        # that pin retires, only an earlier revision can still observe it.
        records = self.records
        for row in self.kept_by.pop(revision):
            if previous >= records.begin[row]:
                self.kept_by[previous].append(row)
            else:
                key = records.key[row]
                rows = self.versions[key]
                rows.remove(row)
                self._retire(row)
                if not rows:
                    del self.versions[key]
                    self.keys_dirty = True

    def _deletions(self, ranges, puts):
        if not ranges:
            return []
        keys = self._sorted_keys()
        removals = []
        previous_end = _MIN_KEY
        for lo, hi in sorted(ranges):
            if hi <= previous_end:
                continue
            start = bisect_left(keys, max(lo, previous_end))
            stop = bisect_left(keys, hi)
            for key in keys[start:stop]:
                if key not in puts and not self.records.end[self.versions[key][-1]]:
                    removals.append((key,))
            previous_end = hi
        return removals

    def commit(self, puts, deletes=()):
        items = dict(puts)
        ranges = []
        for key, value in items.items():
            if not _valid_key(key):
                raise ValueError("keys are signed 64-bit integers")
            if not isinstance(value, bytes):
                raise TypeError("values must be bytes")
        for lo, hi in deletes:
            if not _valid_key(lo) or not _valid_key(hi) or lo > hi:
                raise ValueError("invalid half-open deletion range")
            if lo != hi:
                ranges.append((lo, hi))
        revision = self.revision + 1
        rows = [(key, len(value)) for key, value in items.items()]
        removals = self._deletions(ranges, items)
        metadata = b"".join([_BATCH.pack(revision, len(removals)),
                             *(_KEY.pack(key) for (key,) in removals),
                             *(_PUT.pack(*r) for r in rows)])
        payload = self._append(_COMMIT, metadata, [value for value in items.values() if value])
        self._apply_commit(revision, removals, rows, payload)
        self._event("transaction.synced")
        return revision

    def pin(self, name):
        if not isinstance(name, str) or not name or name in self.pins:
            raise ValueError("pin name must be a new nonempty string")
        self._append(_PIN, _encode_name(name, self.revision))
        self._apply_pin(name, self.revision)
        self._event("transaction.synced")
        return self.revision

    def unpin(self, name):
        if name not in self.pins:
            raise KeyError(name)
        self._append(_UNPIN, _encode_name(name, 0))
        self._apply_unpin(name)
        self._event("transaction.synced")

    def _sequence(self, snapshot):
        return self.revision if snapshot is None else self.pins[snapshot]

    def _views(self):
        if self.pin_revisions and self.pin_revisions[-1] == self.revision:
            return self.pin_revisions
        return [*self.pin_revisions, self.revision]

    def _visible(self, rows, revision):
        records = self.records
        if rows and records.begin[rows[-1]] <= revision:
            row = rows[-1]
        else:
            index = bisect_right(rows, revision, key=records.begin.__getitem__) - 1
            row = rows[index] if index >= 0 else None
        if row is not None:
            end = records.end[row]
            if not end or revision < end:
                return row
        return None

    def get(self, key, snapshot=None):
        revision = self._sequence(snapshot)
        row = self._visible(self.versions.get(key, ()), revision)
        return None if row is None else self.journal.read(self.records.offset[row], self.records.size[row])

    def scan(self, lo, hi, snapshot=None):
        revision = self._sequence(snapshot)
        keys = self._sorted_keys()
        start, end = bisect_left(keys, lo), bisect_left(keys, hi)
        return self._scan(keys, start, end, revision)

    def _scan(self, keys, start, end, revision):
        for index in range(start, end):
            key = keys[index]
            row = self._visible(self.versions[key], revision)
            if row is not None:
                yield key, self.journal.read(self.records.offset[row], self.records.size[row])

    @staticmethod
    def _write_rows(journal, metadata, values, size, lengths, positions, views):
        kind = _ROWS
        if size < 8 * len(metadata):
            compressed = _pack_rows(metadata, views)
            if len(compressed) < len(metadata):
                kind, metadata = _PACKED_ROWS, compressed
        _, address = journal.append(kind, metadata, values)
        for length in lengths:
            positions.append(address)
            address += length

    def _allocated(self):
        selector_blocks = self.selector.stat().st_blocks if self.selected else 0
        return (self.journal.blocks() + self.root.stat().st_blocks + selector_blocks) * 512

    def _reclaim_blocks(self, needed, cap):
        if not self.retired:
            return False
        page = os.statvfs(self.journal.directory).f_frsize
        holes = []
        start, end = 0, 0
        for left, right in sorted(self.retired):
            if left <= end:
                end = max(end, right)
            else:
                aligned = (start + page - 1) // page * page
                size = end // page * page - aligned
                if size > 0:
                    holes.append((aligned, size))
                start, end = left, right
        aligned = (start + page - 1) // page * page
        size = end // page * page - aligned
        if size > 0:
            holes.append((aligned, size))
        if sum(size for _, size in holes) < needed:
            return False
        punch = _hole_puncher()
        if punch is None:
            return False
        touched = set()
        for index, (start, size) in enumerate(holes):
            number = start >> _SEGMENT_SHIFT
            if punch(self.journal.fd(number), 0x03, start & _SEGMENT_MASK, size):
                return False
            touched.add(number)
            if index == 0:
                self._event("compact.punching")
        # These extents only belonged to versions whose retirement was
        # durable before this call. Replay never needs their payload bytes.
        if self._allocated() > cap:
            return False
        for number in touched:
            os.fdatasync(self.journal.fd(number))
        self._append(_PUNCHED, b"")
        self.retired.clear()
        self._event("compact.punched")
        return self._allocated() <= cap

    def compact(self):
        allocated = self._allocated()
        cap = self.factor * self.live_bytes + self.slack
        if allocated <= cap or self._reclaim_blocks(allocated - cap, cap):
            return

        next_generation = 1 - self.generation
        self._remove_generation(next_generation)
        staged = _Journal(self._generation_path(next_generation), staged=True)
        try:
            positions = self._stage_rewrite(staged)
            staged.sync()
            _sync_directory(staged.directory)
            _sync_directory(self.root)
            self._event("compact.synced")
            self._select(next_generation)
        except BaseException:
            staged.close()
            self._remove_generation(next_generation)
            self.selector_temp.unlink(missing_ok=True)
            raise
        previous = self.generation
        self.generation = next_generation
        self.selected = True
        self.journal.close()
        self.journal = staged
        staged.staged = False
        addresses = iter(positions)
        for rows in self.versions.values():
            for row in rows:
                self.records.offset[row] = next(addresses)
        self.retired.clear()
        self._event("compact.replaced")
        _sync_directory(self.root)
        self._remove_generation(previous)
        _sync_directory(self.root)
        self._event("compact.directory.synced")

    def _stage_rewrite(self, journal):
        state = _U64.pack(self.revision) + b"".join(
            _encode_name(name, revision) for name, revision in self.pins.items())
        journal.append(_STATE, state)
        positions = array("Q")
        metadata = bytearray()
        values = []
        lengths = []
        size = 0
        records = self.records
        views = self._views()
        for key, rows in self.versions.items():
            for row in rows:
                length = records.size[row]
                metadata.extend(_ROW.pack(key, records.begin[row], records.end[row], length))
                if length:
                    values.append(self.journal.read(records.offset[row], length))
                lengths.append(length)
                size += length + _ROW.size
                if size >= _COPY_CHUNK:
                    self._write_rows(journal, metadata, values, size, lengths, positions, views)
                    metadata.clear()
                    values.clear()
                    lengths.clear()
                    size = 0
        if metadata:
            self._write_rows(journal, metadata, values, size, lengths, positions, views)
        return positions

    def close(self):
        self.journal.close()
        self.records = None
        self.versions = {}
        self.kept_by = {}
        self.keys = []
        self.retired = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
