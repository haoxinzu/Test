# Rivet incremental graph engine

Implement `engine.Engine(store_path)` for Python 3.12 on Linux, standard library only. The path names the durable store. Sidecar files are allowed. The process may die with SIGKILL at any point, then a new Engine opens the same path. One live Engine owns a store. Threads can call its methods concurrently.

## Public API

- `apply(txid: str, operations: list[list]) -> int`. At one linearization point apply the ordered operations as a transaction, starting from revision 0 and incrementing it once for each distinct txid, including an empty transaction. A retry of a txid returns its original revision and performs no writes, even if a retry submits a different payload. Every returned commit survives abrupt process death. An interrupted commit can recover as present or absent, atomically.
- `snapshot(roots: list[str]) -> [revision, results]`. All results refer to this one revision. Give one `[count, sum]` per requested root in input order, including duplicates. Count and sum signed values over the **distinct existing nodes reachable** from that root, including the root. An absent root returns `[0, 0]`. There is no depth limit. Existing nodes can form arbitrary cycles.
- `close() -> None` releases resources. Durability must already hold before closing. No methods are called after close.

Each operation is either `["put", path, value, links, watches]` or `["del", path]`. A put replaces the current node completely. Deleting an absent node is valid. Links are outgoing dependencies and may name absent nodes. Paths are canonical absolute POSIX paths with ASCII nonempty components and no trailing slash. A node path is never `/`. A directory is a path prefix and need not have a node. Values are signed 32-bit integers.

Each watch is `[directory, pattern, kind, fallback]`. A match is a present **direct child** whose basename matches case-sensitive Python `fnmatch.fnmatchcase`. `"each"` adds an outgoing edge for every match and has null fallback. `"none"` adds an edge to the named fallback only when there are zero matches. A fallback may be absent. Watches, links and nodes can overlap. Child membership changes can create or remove edges even if no existing parent or watcher is edited. Matching ignores the value stored at the child.

`python3 smoke.py` exercises the API quickly. The acceptance gates cover 500+ randomized mutation/crash episodes, deterministic replay, overlapping threaded snapshots and writes, and 10x median committed update throughput with interleaved checked queries over a 50,000-node store against a durable naive DFS reference. Build and warm-up are excluded from the timed loop. The baseline uses the same fsync-on-ack contract.
