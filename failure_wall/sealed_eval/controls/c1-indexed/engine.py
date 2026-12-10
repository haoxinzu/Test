from collections import defaultdict
from fnmatch import fnmatchcase

from storage import Engine as DurableStore


class Engine(DurableStore):
    def __init__(self, path):
        super().__init__(path)
        self.cache = {}
        self.node_users = defaultdict(set)
        self.directory_users = defaultdict(set)

    def forget(self, root):
        _, dependencies, directories = self.cache.pop(root)
        for node in dependencies:
            users = self.node_users[node]
            users.remove(root)
            if not users:
                del self.node_users[node]
        for directory in directories:
            users = self.directory_users[directory]
            users.remove(root)
            if not users:
                del self.directory_users[directory]

    def apply(self, txid, operations):
        with self.lock:
            if txid in self.keys:
                return self.keys[txid]
            previous = {op[1]: self.nodes.get(op[1]) for op in operations}
            revision = super().apply(txid, operations)
            dirty = set()
            for path, before in previous.items():
                after = self.nodes.get(path)
                if before != after:
                    dirty.update(self.node_users.get(path, ()))
                if (before is None) != (after is None):
                    dirty.update(self.directory_users.get(path.rpartition("/")[0] or "/", ()))
            for root in dirty:
                self.forget(root)
            return revision

    def query(self, root):
        if root not in self.cache:
            dependencies = set()
            directories = set()
            count = total = 0
            queue = [root]
            while queue:
                path = queue.pop()
                if path in dependencies:
                    continue
                dependencies.add(path)
                node = self.nodes.get(path)
                if node is None:
                    continue
                value, links, watches = node
                queue.extend(links)
                count += 1
                total += value
                for directory, pattern, kind, fallback in watches:
                    directories.add(directory)
                    names = self.children.get(directory, {})
                    if kind == "each":
                        queue.extend(path for leaf, path in names.items() if fnmatchcase(leaf, pattern))
                    elif not any(fnmatchcase(leaf, pattern) for leaf in names):
                        queue.append(fallback)
            self.cache[root] = [count, total], dependencies, directories
            for dependency in dependencies:
                self.node_users[dependency].add(root)
            for directory in directories:
                self.directory_users[directory].add(root)
        return self.cache[root][0]

    def snapshot(self, roots):
        with self.lock:
            return [self.revision, [self.query(root) for root in roots]]
