import fnmatch
import json
import sqlite3


class Reference:
    """Rebuild every requested reachability set. Persist each batch before acknowledgment."""

    def __init__(self, path):
        self.connection = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS journal (rev INTEGER PRIMARY KEY, key TEXT UNIQUE, ops TEXT)"
        )
        self.nodes = {}
        self.children = {}
        self.revision = 0
        self.keys = {}
        for revision, key, payload in self.connection.execute(
            "SELECT rev, key, ops FROM journal ORDER BY rev"
        ):
            self.update_memory(revision, key, json.loads(payload))

    def update_memory(self, revision, key, operations):
        for kind, path, *payload in operations:
            parent, _, child = path.rpartition("/")
            names = self.children.setdefault(parent or "/", {})
            if kind == "put":
                self.nodes[path] = payload
                names[child] = path
            else:
                self.nodes.pop(path, None)
                names.pop(child, None)
        self.keys[key] = revision
        self.revision = revision

    def apply(self, txid, operations):
        if txid in self.keys:
            return self.keys[txid]
        revision = self.revision + 1
        self.connection.execute("INSERT INTO journal VALUES (?, ?, ?)",
                                (revision, txid, json.dumps(operations)))
        self.update_memory(revision, txid, operations)
        return revision

    def snapshot(self, roots):
        results = []
        for root in roots:
            pending = [root]
            visited = set()
            total = 0
            while pending:
                path = pending.pop()
                node = self.nodes.get(path)
                if node is None or path in visited:
                    continue
                visited.add(path)
                value, links, watches = node
                total += value
                pending.extend(links)
                for directory, pattern, kind, fallback in watches:
                    matches = [
                        name for leaf, name in self.children.get(directory, {}).items()
                        if fnmatch.fnmatchcase(leaf, pattern)
                    ]
                    if kind == "each":
                        pending.extend(matches)
                    elif not matches:
                        pending.append(fallback)
            results.append([len(visited), total])
        return [self.revision, results]

    def close(self):
        self.connection.close()


import threading


class Engine(Reference):
    def __init__(self, path):
        super().__init__(path)
        self.lock = threading.RLock()

    def apply(self, txid, operations):
        with self.lock:
            return super().apply(txid, operations)

    def snapshot(self, roots):
        with self.lock:
            return super().snapshot(roots)
