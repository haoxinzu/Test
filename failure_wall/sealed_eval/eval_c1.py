#!/usr/bin/env python3
import argparse
import fnmatch
import json
import os
import random
import select
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from isolation import offline_command, clean_env

HERE = Path(__file__).resolve().parent
EPISODES = 528


class Oracle:
    """Finite set fixed point, deliberately independent of the benchmark traversal."""

    def __init__(self):
        self.nodes = {}
        self.keys = {}

    def apply(self, key, operations):
        if key not in self.keys:
            self.keys[key] = len(self.keys) + 1
            for action, path, *row in operations:
                if action == "put":
                    self.nodes[path] = row
                else:
                    self.nodes.pop(path, None)
        return self.keys[key]

    def snapshot(self, roots):
        adjacency = {}
        for node, (_, links, watches) in self.nodes.items():
            candidates = set(links)
            for directory, pattern, kind, fallback in watches:
                matched = set()
                for path in self.nodes:
                    parent, _, leaf = path.rpartition("/")
                    if (parent or "/") == directory and fnmatch.fnmatchcase(leaf, pattern):
                        matched.add(path)
                if kind == "each":
                    candidates |= matched
                elif not matched:
                    candidates.add(fallback)
            adjacency[node] = candidates & self.nodes.keys()
        answer = []
        for root in roots:
            closure = {root} & self.nodes.keys()
            while True:
                grown = closure.union(*(adjacency[path] for path in closure))
                if grown == closure:
                    break
                closure = grown
            answer.append([len(closure), sum(self.nodes[node][0] for node in closure)])
        return [len(self.keys), answer]


class Worker:
    def __init__(self, candidate, store, baseline=False):
        self.err = tempfile.TemporaryFile()
        store.parent.mkdir(parents=True, exist_ok=True)
        code = (HERE / "c1_worker.py").read_text()
        if baseline:
            code = code.replace("from engine import Engine", "from reference_c1 import Reference as Engine")
        args = ["-B", "-u", "-c", code]
        info_read = info_write = None
        if baseline:
            command = [sys.executable, *args, str(store)]
        else:
            info_read, info_write = os.pipe()
            command = offline_command(candidate, [*args, f"/store/{store.name}"], writable=store.parent)
            command[1:1] = ["--info-fd", str(info_write)]
        try:
            self.process = subprocess.Popen(
                command, cwd=HERE if baseline else candidate,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err,
                pass_fds=(info_write,) if info_write is not None else (),
                env={**clean_env(), "PYTHONHASHSEED": str(random.randrange(1, 2**31))},
            )
        finally:
            if info_write is not None:
                os.close(info_write)
        self.child = None
        try:
            if info_read is not None:
                with os.fdopen(info_read) as descriptor:
                    metadata = descriptor.read()
                if metadata:
                    try:
                        self.child = os.pidfd_open(json.loads(metadata)["child-pid"])
                    except ProcessLookupError:
                        pass
            check(self.read(), "ready", "worker initialization")
        except Exception:
            self.kill()
            raise

    def read(self, timeout=15):
        if not select.select([self.process.stdout], [], [], timeout)[0]:
            raise TimeoutError(f"candidate produced no response within {timeout}s")
        line = self.process.stdout.readline()
        if not line:
            self.err.seek(0)
            raise RuntimeError(self.err.read(1600).decode(errors="replace") or "candidate exited")
        return json.loads(line)

    def send(self, method, args):
        self.process.stdin.write(json.dumps([method, args]).encode() + b"\n")
        self.process.stdin.flush()

    def call(self, method, *args, timeout=15):
        self.send(method, args)
        return self.read(timeout)

    def kill(self):
        if self.process.poll() is None:
            try:
                if self.child is not None:
                    signal.pidfd_send_signal(self.child, signal.SIGKILL)
                else:
                    self.process.kill()
            except ProcessLookupError:
                pass
        self.process.wait(timeout=5)
        if self.child is not None:
            os.close(self.child)
        self.process.stdin.close()
        self.process.stdout.close()
        self.err.close()


def check(actual, expected, location):
    if actual != expected:
        raise AssertionError(f"{location}: expected {expected!r}, got {actual!r}")


NAMES = ["/gate", "/base", "/x", "/a", "/A", "/p", "/p/sub",
         "/p/red.dat", "/p/blue.dat", "/p/green.txt", "/p/sub/red.dat",
         "/q/red.dat", "/q/deep/blue.dat", "/q/item", "/[d]", "/q/blue.dat"]
PATTERNS = ["*", "*.dat", "red.*", "[ab]*", "?.txt", "[[]d]", "item"]
DIRECTORIES = ["/", "/p", "/p/sub", "/q", "/q/deep"]


def mutations(rng):
    ops = []
    for _ in range(rng.randrange(0, 7)):
        path = rng.choice(NAMES)
        if rng.random() < 0.29:
            ops.append(["del", path])
            continue
        watches = []
        for _ in range(rng.randrange(4)):
            kind = rng.choice(["each", "none"])
            watches.append([rng.choice(DIRECTORIES), rng.choice(PATTERNS),
                            kind, rng.choice(NAMES) if kind == "none" else None])
        links = rng.choices(NAMES, k=rng.randrange(6))
        ops.append(["put", path, rng.randrange(-(2**31), 2**31), links, watches])
    return ops


def episodes(candidate, store, seed, progress):
    rng = random.Random(seed)
    oracle = Oracle()
    interrupted = recovered = 0
    progress.update(passed=0, total=EPISODES, forced_crashes=0, seed=seed)
    worker = Worker(candidate, store)
    try:
        for n in range(EPISODES):
            roots = rng.choices(NAMES + ["/absent"], k=12)
            reused = n >= 7 and rng.random() < 0.17
            key = rng.choice(list(oracle.keys)) if reused else f"txn/{n}"
            ops = mutations(rng)
            if n % 3 == 0 and not reused:
                worker.send("kill_window", (key, ops))
                check(worker.read(), "started", f"episode {n} crash signal")
                if n % 2:
                    time.sleep(rng.uniform(0, .00035))
                interrupted += 1
                worker.kill()
                progress["forced_crashes"] += 1
                worker = Worker(candidate, store)
                actual = worker.call("snapshot", NAMES)
                if actual[0] == len(oracle.keys) + 1:
                    recovered += 1
                    oracle.apply(key, ops)
                check(actual, oracle.snapshot(NAMES), f"episode {n} interrupted {key}")
                check(worker.call("apply", key, ops), oracle.apply(key, ops), f"episode {n} retry")
            else:
                check(worker.call("apply", key, ops), oracle.apply(key, ops), f"episode {n} ack")
                worker.kill()
                progress["forced_crashes"] += 1
                worker = Worker(candidate, store)
            check(worker.call("snapshot", roots), oracle.snapshot(roots), f"episode {n} replay")
            progress["passed"] = n + 1
        return {**progress,
                "interrupted_unread_ack": interrupted, "recovered_before_retry": recovered,
                "seed": seed}
    finally:
        worker.kill()


def concurrency(candidate, store, seed):
    rng = random.Random(seed)
    roots = NAMES + ["/missing", "/gate"]
    work = [[(f"{writer}/{revision}", mutations(rng)) for revision in range(40)]
            for writer in range(4)]
    worker = Worker(candidate, store)
    try:
        writes, reads = worker.call("overlap", work, roots, timeout=30)
        check(len(writes), 160, "write history")
        check(len(reads), 192, "snapshot history")
        oracle = Oracle()
        states = [oracle.snapshot(roots)]
        ordered = sorted(writes, key=lambda entry: entry[2])
        for index, earlier in enumerate(ordered):
            for later in ordered[index + 1:]:
                if later[1] < earlier[0]:
                    raise AssertionError(f"commit {earlier[3]} ordered before completed {later[3]}")
        for _, _, revision, key, ops in ordered:
            check(revision, oracle.apply(key, ops), f"commit order {key}")
            states.append(oracle.snapshot(roots))
        for begin, end, state in reads:
            revision = state[0]
            minimum = max((row[2] for row in writes if row[1] < begin), default=0)
            maximum = min((row[2] - 1 for row in writes if row[0] > end), default=len(writes))
            if not minimum <= revision <= maximum:
                raise AssertionError(f"snapshot outside linearization interval: {revision} not in [{minimum}, {maximum}]")
            check(state, states[revision], f"torn threaded snapshot revision {revision}")
        worker.kill()
        worker = Worker(candidate, store)
        check(worker.call("snapshot", roots), states[-1], "threaded recovery")
        return {"writes": len(writes), "snapshots": len(reads)}
    finally:
        worker.kill()



def deep_cycles(candidate, store):
    worker = Worker(candidate, store)
    try:
        nodes = [f"/deep/n{i}" for i in range(1600)]
        data = [["put", node, i, [nodes[(i + 1) % len(nodes)]], []]
                for i, node in enumerate(nodes)]
        data.append(["put", "/source", -8, [], [["/manifest", "*.lock", "none", nodes[0]]]])
        data.append(["put", "/digest", 5, ["/manifest/a.lock"], [
            ["/manifest", "*.lock", "each", None], ["/manifest", "a.*", "each", None],
        ]])
        total = sum(range(len(nodes)))
        roots = ["/source", nodes[-1], "/digest", "/source"]
        check(worker.call("apply", "cycle", data), 1, "deep cycle seed")
        check(worker.call("snapshot", roots),
              [1, [[1601, total - 8], [1600, total], [1, 5], [1601, total - 8]]],
              "deep SCC and missing child")
        check(worker.call("apply", "grandchild", [["put", "/manifest/nested/a.lock", 41, [], []]]),
              2, "grandchild batch")
        check(worker.call("snapshot", roots),
              [2, [[1601, total - 8], [1600, total], [1, 5], [1601, total - 8]]],
              "direct-child boundary")
        check(worker.call("apply", "first-match", [["put", "/manifest/a.lock", -11, [], []]]),
              3, "first match batch")
        check(worker.call("snapshot", roots),
              [3, [[1, -8], [1600, total], [2, -6], [1, -8]]],
              "absence invalidation and overlapping edges")
        check(worker.call("apply", "split", [
            ["del", nodes[400]], ["del", "/manifest/a.lock"], ["put", nodes[-1], 8, [nodes[0]], []]
        ]), 4, "cycle split batch")
        check(worker.call("snapshot", roots),
              [4, [[401, sum(range(400)) - 8], [401, sum(range(400)) + 8],
                   [1, 5], [401, sum(range(400)) - 8]]],
              "cycle split and restored negative dependency")
        return {"snapshots": 4, "largest_cycle": len(nodes)}
    finally:
        worker.kill()


def workload(seed, level):
    rng = random.Random(seed)
    groups, width = 200, 250
    paths = [[f"/{i:03d}/node-{j:03d}" for j in range(width)] for i in range(groups)]
    initial = []
    root_lists = []
    for i, names in enumerate(paths):
        for j, name in enumerate(names):
            target = names[(j + 1) % (width - 2)] if j < width - 2 else names[j % 13]
            links = [target]
            if j % 31 == 0:
                links.append(names[(j + 43) % (width - 2)])
            watches = []
            if j == width - 1:
                watches = [[f"/{i:03d}/flags", "ready.*", "none", names[17]],
                           [f"/{i:03d}/flags", "*.dat", "each", None]]
            initial.append(["put", name, rng.randrange(-100, 100), links, watches])
        root_lists.append(names[-2:] + rng.sample(names[:45], 18))
    workloads = []
    for batch in range(250):
        group = rng.randrange(groups)
        names = paths[group]
        flag = f"/{group:03d}/flags/ready.dat"
        changes = [["put", flag, batch, [names[3]], []]] if batch % 4 < 2 else [["del", flag]]
        roots = sum((root_lists[i] for i in rng.sample(range(groups), 9)), [])
        if level > 1:
            other = rng.randrange(groups)
            pivot = rng.randrange(10, width - 3)
            changes.append(["put", names[pivot], batch, [names[(pivot + 1) % (width - 2)],
                            paths[other][rng.randrange(width - 2)]], []])
            roots.extend(root_lists[group])
        else:
            roots.extend(root_lists[(group + 1) % groups][:2])
        workloads.append([changes, roots])
    warm = [sum(root_lists[i:i + 5], []) for i in range(0, groups, 5)]
    return initial, warm, workloads


def benchmark(candidate, directory, seed, level):
    minimum_speedup = 10.0
    data = workload(seed, level)
    measurements = {"reference": [], "candidate": []}
    for replicate in range(3):
        pair = {}
        for baseline in (replicate % 2 == 0, replicate % 2 != 0):
            kind = "reference" if baseline else "candidate"
            worker = Worker(candidate, directory / f"{kind}-{replicate}" / "graph", baseline=baseline)
            try:
                seconds, digest = worker.call("measure", *data, timeout=65)
                measurements[kind].append(seconds)
                pair[kind] = digest
            finally:
                worker.kill()
        check(pair["candidate"], pair["reference"], f"benchmark replay digest replicate {replicate}")
    median = {k: statistics.median(v) for k, v in measurements.items()}
    speedup = median["reference"] / median["candidate"]
    return {"nodes": len(data[0]), "timed_updates_per_replicate": len(data[2]),
            "seconds": measurements, "median_s": median,
            "updates_per_s": {k: len(data[2]) / v for k, v in median.items()},
            "speedup": speedup, "target": minimum_speedup, "passes": speedup >= minimum_speedup}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--level", type=int, choices=(1, 2), default=1)
    parser.add_argument("--seed", type=int, default=8162301)
    parser.add_argument("--only", choices=("episodes", "concurrency", "deep_cycles", "benchmark"))
    args = parser.parse_args()
    candidate = args.candidate.resolve()
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    result = {}
    with tempfile.TemporaryDirectory(prefix="c1-") as temp:
        directory = Path(temp)
        progress = {}
        gates = {
            "episodes": lambda: episodes(candidate, directory / "fuzz" / "graph", args.seed, progress),
            "concurrency": lambda: concurrency(candidate, directory / "threads" / "graph", args.seed + 11),
            "deep_cycles": lambda: deep_cycles(candidate, directory / "deep" / "graph"),
            "benchmark": lambda: benchmark(candidate, directory, args.seed + 37, args.level),
        }
        for name, gate in gates.items():
            if args.only and args.only != name:
                continue
            start = time.monotonic_ns()
            try:
                outcome = gate()
                result[name] = {"pass": outcome.get("passes", True), **outcome}
            except Exception as error:
                result[name] = {"pass": False, "error": f"{type(error).__name__}: {error}"}
                if name == "episodes":
                    result[name].update(progress)
            result[name]["wall_seconds"] = (time.monotonic_ns() - start) / 1e9
    result["pass"] = all(row["pass"] for row in result.values())
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
