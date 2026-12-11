#!/usr/bin/env python3
"""Trusted public-workload adapter for the Rivet Engine contract."""

import ast
from collections import defaultdict, deque
from dataclasses import dataclass
from fnmatch import fnmatchcase
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import resource
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter, process_time


PRESSURE = {
    "version": "c1-contrasts/1",
    "nodes": 50_000,
    "updates": 256,
    "requests": {"low": 3_000, "high": 65_536},
    "contexts": [419, 773],
    "cells": {
        "scale": {"min_trials": 2, "predicate": "00 vs 10, same low-change history"},
        "change": {"min_trials": 2, "predicate": "00 vs 01, same low-demand roots"},
        "joint": {"min_trials": 2, "predicate": "all four controlled corners"},
    },
}
RELEASE = {
    "pressure": PRESSURE,
    "primary": {"statistic": "ratio of medians of four-corner context totals", "min_speedup": 10},
    "high_demand_high_change": {"statistic": "median of paired context ratios", "min_speedup": 10},
}
KINDS = {"anchor": "cached roots, durable updates and watcher turnover",
         "pressure": "demand and effective internal cycle-edge changes",
         "fanout": "overlapping acyclic dependency fanout and implicit edges"}


def digest(value):
    wire = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(wire.encode()).hexdigest()


def file_identity(files):
    return digest([{key: f[key] for key in ("name", "sha256")} for f in files])


@dataclass
class History:
    name: str
    seed: int
    corner: str
    initial: list
    events: list
    witnesses: list

    def identity(self):
        return digest([self.initial, self.events])


def cycle_history(seed, corner, nodes, updates, demand):
    rng = random.Random(seed)
    second = seed == 773
    size, lane_width = (91, 5) if second else (72, 4)
    split = 39 if second else 36
    group_count = (nodes - 420) // size
    names = [[f"/cycle{g:04d}/v{i:03d}" for i in range(size)] for g in range(group_count)]
    for group in names:
        rng.shuffle(group)
    graph = {}
    aliases = []
    tails = (split - 1, size - 1)
    for g, group in enumerate(names):
        for i, path in enumerate(group):
            successor = {tails[0]: 0, tails[1]: split}.get(i, i + 1)
            outgoing = [group[successor]]
            if i in tails:
                outgoing.append(group[2 if i == tails[0] else split + 2])
            if i == 4 and g + 1 < group_count and g % lane_width < lane_width - 1:
                outgoing.append(names[g + 1][3])
            if second and i == 7:
                outgoing.append(group[(i + 9) % split])
            graph[path] = ["put", path, rng.randint(-1000, 1000), outgoing, []]
        if g < 120:
            alias = f"/alias/{g:03d}"
            edges = [group[9], group[split + 8]] if second else [group[3]]
            watch = [["/pick", f"n{g:03d}.*", "none", group[split + 2]]] if g % 5 == 0 else []
            graph[alias] = ["put", alias, rng.randint(-300, 300), edges, watch]
            graph[f"/pick/n{g:03d}.txt"] = ["put", f"/pick/n{g:03d}.txt", 1, [], []]
            aliases.append(alias)
    graph["/all-picks"] = ["put", "/all-picks", -18, [], [["/pick", "*.txt", "each", None]]]
    for i in range(nodes - len(graph)):
        name = f"/isolated/p{i:04d}"
        graph[name] = ["put", name, i - 700, ["/absent/from-isolated"], []]

    initial = sorted(graph.values(), key=lambda row: row[1])
    hot = rng.sample(range(min(120, len(names))), 32)
    root_pool = [path for g in hot for path in rng.sample(names[g], 6)]
    root_pool += [aliases[g] for g in hot] + ["/absent", "/all-picks"]
    event_seeds = [rng.getrandbits(64) for _ in range(updates)]
    order = [g for _ in range((updates + len(hot) - 1) // len(hot)) for g in rng.sample(hot, len(hot))]
    phase = defaultdict(int)
    events, witnesses = [], []
    for step, group_id in enumerate(order[:updates]):
        group = names[group_id]
        phase[group_id] ^= 1
        merged = bool(phase[group_id] and corner[1] == "1")
        positions = (split, 0) if merged else (2 + phase[group_id], split + 2 + phase[group_id])
        operations = []
        for tail, position in zip(tails, positions):
            prior = graph[group[tail]]
            replacement = ["put", prior[1], prior[2], [prior[3][0], group[position]], prior[4]]
            graph[prior[1]] = replacement
            operations.append(replacement)
        target = group[6]
        old = graph[target]
        graph[target] = ["put", target, old[2] + (3 if step % 2 else -2), old[3], old[4]]
        operations.append(graph[target])
        count = (step + 1) * demand // updates - step * demand // updates
        picks = random.Random(event_seeds[step])
        roots = [picks.choice(root_pool) for _ in range(count)]
        events.append([f"update-{step}", operations, roots])
        witnesses.append((group[0], group[split]))
    return History(f"{seed}/{corner}", seed, corner, initial, events, witnesses)


def diagnostic_history(kind):
    if kind == "anchor":
        return cycle_history(419, "00", 12_000, 40, 2_560)
    nodes = {}
    for group in range(72):
        paths = [f"/dag{group:02d}/node{i:03d}" for i in range(128)]
        for i, path in enumerate(paths):
            edges = [paths[j] for j in (i + 1, i + 3, i + 7) if j < len(paths)]
            nodes[path] = ["put", path, i - 50, edges, []]
    nodes["/routes"] = ["put", "/routes", 2, [], [["/live", "x*", "none", "/dag00/node000"],
                                                  ["/live", "x*", "each", None]]]
    rng = random.Random(6149)
    events = []
    for i in range(48):
        path = f"/live/x{i % 7}"
        change = ["put", path, i, [f"/dag{rng.randrange(72):02d}/node000"], []]
        roots = ["/routes", "/missing", path, "/routes"]
        roots.extend(f"/dag{rng.randrange(72):02d}/node{rng.randrange(100):03d}" for _ in range(60))
        events.append([f"fanout-{i}", [change, ["del", f"/live/x{(i + 3) % 7}"]], roots])
    return History("fanout", 6149, "", list(nodes.values()), events, [])


def all_histories(kind):
    if kind != "pressure":
        return [diagnostic_history(kind)]
    return [cycle_history(seed, corner, PRESSURE["nodes"], PRESSURE["updates"],
                          PRESSURE["requests"]["high" if corner[0] == "1" else "low"])
            for seed in PRESSURE["contexts"] for corner in ("00", "10", "01", "11")]


class OracleGraph:
    """Dependency semantics for verification without Engine internals."""

    def __init__(self):
        self.nodes = {}
        self.children = defaultdict(dict)

    def update(self, operations):
        for verb, path, *fields in operations:
            directory, _, basename = path.rpartition("/")
            directory = directory or "/"
            if verb == "del":
                if path in self.nodes:
                    del self.nodes[path]
                    del self.children[directory][basename]
            else:
                value, links, watches = fields
                self.nodes[path] = (value, tuple(links), tuple(watches))
                self.children[directory][basename] = path

    def outgoing(self, node):
        _, links, watches = node
        if not watches:
            return links
        edges = list(links)
        for directory, pattern, kind, fallback in watches:
            matches = [path for name, path in self.children.get(directory, {}).items()
                       if fnmatchcase(name, pattern)]
            if kind == "each":
                edges.extend(matches)
            elif not matches:
                edges.append(fallback)
        return edges

    def closure(self, root):
        found = set()
        queue = deque([root])
        while queue:
            path = queue.popleft()
            if path not in found and path in self.nodes:
                found.add(path)
                queue.extend(self.outgoing(self.nodes[path]))
        return found


def verify_contrasts(histories):
    """Check realized controls, internal edge membership, and semantic effects."""
    checks, history_ids, fingerprints, trials = {}, {}, {}, []
    for h in histories:
        assert len(h.initial) == PRESSURE["nodes"] and len(h.events) == PRESSURE["updates"]
        assert len({op[1] for op in h.initial}) == PRESSURE["nodes"]
        graph = OracleGraph()
        graph.update(h.initial)
        changed = internal_removed = internal_added = edge_edits = 0
        for (_, ops, _), (left, right) in zip(h.events, h.witnesses, strict=True):
            prior = (graph.closure(left), graph.closure(right))
            before = {op[1]: set(graph.outgoing(graph.nodes[op[1]])) for op in ops[:2]}
            graph.update(ops)
            after = (graph.closure(left), graph.closure(right))
            changed += (prior != after)
            for index, op in enumerate(ops[:2]):
                source = op[1]
                old_targets = before[source]
                new_targets = set(graph.outgoing(graph.nodes[source]))
                assert source in prior[index] and source in after[index]
                removed, added = old_targets - new_targets, new_targets - old_targets
                assert len(removed) == len(added) == 1
                edge_edits += len(removed) + len(added)
                destination_side = int(index == 0)
                if h.corner[1] == "1":
                    # Cross-lobe arcs are internal on the fused side, and toggle
                    # mutual reachability when both edits take effect.
                    assert (right in prior[0]) == (left in prior[1])
                    assert (right in after[0]) == (left in after[1])
                    assert (right in prior[0]) != (right in after[0])
                    internal_removed += len(removed & prior[destination_side]) if right in prior[0] else 0
                    internal_added += len(added & after[destination_side]) if right in after[0] else 0
                else:
                    assert removed <= prior[index] and added <= after[index]
            assert len(graph.nodes) == PRESSURE["nodes"]
        high_change = h.corner[1] == "1"
        assert changed == (PRESSURE["updates"] if high_change else 0)
        assert not high_change or internal_removed == internal_added == PRESSURE["updates"]
        request_count = sum(len(roots) for _, _, roots in h.events)
        assert request_count == PRESSURE["requests"]["high" if h.corner[0] == "1" else "low"]
        history_ids[h.name] = h.identity()
        checks[h.name] = {"nodes": len(graph.nodes), "updates": len(h.events),
                         "root_requests": request_count, "effective_cycle_changes": changed,
                         "directed_edge_edits": edge_edits,
                         "internal_cross_edges_removed": internal_removed,
                         "internal_cross_edges_added": internal_added}
        fingerprints[h.name] = (digest(h.initial), digest([row[:2] for row in h.events]),
                                digest([row[2] for row in h.events]))
    by_name = {h.name: h for h in histories}
    for seed in PRESSURE["contexts"]:
        names = {corner: f"{seed}/{corner}" for corner in ("00", "10", "01", "11")}
        f00, f10, f01, f11 = (fingerprints[names[c]] for c in ("00", "10", "01", "11"))
        assert len({fp[0] for fp in (f00, f10, f01, f11)}) == 1
        assert f00[1] == f10[1] and f01[1] == f11[1] and f00[1] != f01[1]
        assert f00[2] == f01[2] and f10[2] == f11[2] and f00[2] != f10[2]
        for low, high in (("00", "10"), ("01", "11")):
            for lo, hi in zip(by_name[names[low]].events, by_name[names[high]].events, strict=True):
                assert lo[2] == hi[2][:len(lo[2])]
        for cell, corners in (("scale", ("00", "10")), ("change", ("00", "01")),
                              ("joint", ("00", "10", "01", "11"))):
            physical = [history_ids[names[corner]] for corner in corners]
            trials.append({"cell": cell, "trial": digest(sorted(physical)), "satisfied": True,
                           "evidence": f"profile.contrasts[{seed}]/{','.join(corners)}"})
    assert len(set(history_ids.values())) == len(histories)
    return checks, history_ids, trials


class DurableDFS:
    """Development timing baseline: synced append-only writes and naive DFS."""

    def __init__(self, path):
        self.graph = OracleGraph()
        self.log = open(path, "a+b", buffering=0)
        self.revisions = {}
        self.log.seek(0)
        for line in self.log:
            if not line.endswith(b"\n"):
                self.log.truncate(self.log.tell() - len(line))
                os.fsync(self.log.fileno())
                break
            txid, operations = json.loads(line)
            self.graph.update(operations)
            self.revisions[txid] = len(self.revisions) + 1
        fd = os.open(os.path.dirname(path) or ".", os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def apply(self, txid, operations):
        if txid in self.revisions:
            return self.revisions[txid]
        record = memoryview(json.dumps([txid, operations], separators=(",", ":")).encode() + b"\n")
        while record:
            record = record[self.log.write(record):]
        os.fsync(self.log.fileno())
        self.graph.update(operations)
        revision = len(self.revisions) + 1
        self.revisions[txid] = revision
        return revision

    def snapshot(self, roots):
        nodes, outgoing = self.graph.nodes, self.graph.outgoing
        answers = []
        for root in roots:
            seen = set()
            pending = [root]
            total = 0
            while pending:
                path = pending.pop()
                if path in seen:
                    continue
                node = nodes.get(path)
                if node is not None:
                    seen.add(path)
                    total += node[0]
                    pending.extend(outgoing(node))
            answers.append([len(seen), total])
        return [len(self.revisions), answers]

    def close(self):
        self.log.close()


def bench(engine_class, h, store):
    engine = engine_class(str(store))
    assert engine.snapshot(["/missing"]) == [0, [[0, 0]]]
    assert engine.apply("initial", h.initial) == 1
    assert engine.apply("initial", [["del", h.initial[0][1]]]) == 1
    engine.snapshot(h.events[0][2][:64])
    check = hashlib.sha256()
    elapsed = 0.0
    for index, (txid, operations, roots) in enumerate(h.events, 2):
        start = perf_counter()
        revision = engine.apply(txid, operations)
        result = engine.snapshot(roots)
        elapsed += perf_counter() - start
        assert type(revision) is int and revision == index
        try:
            observed_revision, rows = result
            assert type(observed_revision) is int and observed_revision == index
            assert isinstance(rows, list) and len(rows) == len(roots)
            assert all(isinstance(row, list) and len(row) == 2
                       and type(row[0]) is int and type(row[1]) is int for row in rows)
        except (AssertionError, TypeError, ValueError) as error:
            raise ValueError(f"malformed snapshot at {h.name}:{index}") from error
        check.update(bytes.fromhex(digest(result)))
    last_tx, _, last_roots = h.events[-1]
    recovery_roots = last_roots[:64] + ["/missing"]
    before = engine.snapshot(recovery_roots)
    engine.close()
    engine = engine_class(str(store))
    assert engine.apply(last_tx, []) == len(h.events) + 1
    assert engine.snapshot(recovery_roots) == before
    check.update(bytes.fromhex(digest(before)))
    engine.close()
    return {"seconds": elapsed, "digest": check.hexdigest()}


def run_trial(role, h, place):
    start = process_time()
    if role == "reference":
        engine_class = DurableDFS
    else:
        sys.path.insert(0, "/solver")
        engine_class = importlib.import_module("engine").Engine
    result = bench(engine_class, h, place / "store")
    return result | {"cpu_seconds": process_time() - start,
                     "peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}


def one_history(kind, key):
    if kind != "pressure":
        return diagnostic_history(kind)
    seed_text, corner = key.split("/")
    return cycle_history(int(seed_text), corner, PRESSURE["nodes"], PRESSURE["updates"],
                         PRESSURE["requests"]["high" if corner[0] == "1" else "low"])


def sandbox(solver, writable, arguments):
    python = Path(sys.executable).resolve()
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
               "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
               "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
               "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
               "--ro-bind", str(Path(__file__).resolve()), "/adapter.py",
               "--ro-bind", str(solver), "/solver", "--bind", str(writable), "/data",
               "--chdir", "/data", "--setenv", "LANG", "C.UTF-8",
               "--setenv", "PYTHONHASHSEED", "0"]
    if not python.is_relative_to("/usr"):
        runtime = python.parent.parent
        command.extend(["--ro-bind", str(runtime), str(runtime)])
    command.extend([str(python), "-B", "/adapter.py", *arguments])
    return subprocess.run(command, text=True, capture_output=True, timeout=105, check=True)


def artifact_dir(files, target):
    target.mkdir()
    for f in files:
        name = Path(f["name"])
        if name.is_absolute() or ".." in name.parts or name.suffix != ".py":
            raise ValueError("only Python source artifacts are accepted")
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f["path"], path)
    return target


def replay(role, kind, key, solver):
    with tempfile.TemporaryDirectory(prefix="rivet-replay-") as private:
        result = sandbox(solver, Path(private), ["trial", role, kind, key])
        return json.loads(result.stdout)


def profile(files, kind):
    keys = [f"{seed}/{corner}" for seed in PRESSURE["contexts"]
            for corner in ("00", "10", "01", "11")] if kind == "pressure" else [kind]
    corners = {}
    with tempfile.TemporaryDirectory(prefix="rivet-source-") as staging:
        solver = artifact_dir(files, Path(staging) / "solver")
        for key in keys:
            # Keep each candidate/reference comparison serial on the same host.
            roles = ["candidate", "reference"]
            random.Random("c1-run2/" + key).shuffle(roles)
            row = {role: replay(role, kind, key, solver) for role in roles}
            row["order"] = roles
            if row["candidate"]["digest"] != row["reference"]["digest"]:
                raise ValueError(f"snapshot digest mismatch in {key}")
            corners[key] = row
    candidate = sum(row["candidate"]["seconds"] for row in corners.values())
    reference = sum(row["reference"]["seconds"] for row in corners.values())
    peak = max(row["candidate"]["peak_bytes"] for row in corners.values())
    return candidate, reference, peak, corners


def identify(files):
    # AST witnesses are scoped to concrete implementation choices. A source
    # outside these checks can still be evaluated without diversity credit.
    tree = ast.parse(Path(next(f["path"] for f in files if f["name"] == "engine.py")).read_text())
    symbols = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    if {"_assemble", "_walk", "_refresh"} <= symbols:
        witnesses = {"reuse_key": "root path", "materialization": "rewired-boundary fragments"}
    elif {"_components", "_split", "_closure"} <= symbols:
        witnesses = {"reuse_key": "component ID", "materialization": "SCC condensation traversal"}
    else:
        return {"class_key": "unconfirmed", "axis_witnesses": {}}
    return {"class_key": witnesses["materialization"], "axis_witnesses": witnesses,
            "discriminator": {"executed": True, "artifact_digest": file_identity(files),
                              "receipt": digest(ast.dump(tree)), "axes": sorted(witnesses)}}


def workload(files):
    if len(files) != 1:
        raise ValueError("exactly one C1 workload descriptor is required")
    spec = json.loads(Path(files[0]["path"]).read_text())
    if set(spec) != {"suite"} or spec["suite"] not in KINDS:
        raise ValueError("unknown C1 workload descriptor")
    return spec["suite"]


def release_check(payload):
    policy = payload["policy"]
    rows = [m["profile"] for m in payload["measurements"].values()
            if m.get("correct") and m["profile"].get("suite") == "pressure"]
    answer = {"pass": False, "policy_digest": digest(policy)}
    if policy != RELEASE or len(rows) != 1:
        return answer
    corners = rows[0]["corners"]
    context_totals, paired = [], []
    for seed in PRESSURE["contexts"]:
        values = [corners[f"{seed}/{corner}"] for corner in ("00", "10", "01", "11")]
        context_totals.append({role: sum(row[role]["seconds"] for row in values)
                               for role in ("candidate", "reference")})
        paired.append(values[-1]["reference"]["seconds"] / values[-1]["candidate"]["seconds"])
    ratio = median(x["reference"] for x in context_totals) / median(x["candidate"] for x in context_totals)
    guard = median(paired)
    return answer | {"pass": ratio >= 10 and guard >= 10, "aggregate_speedup": ratio,
                     "high_demand_high_change_speedup": guard,
                     "paired_high_demand_high_change": paired, "context_totals": context_totals}


def primitive_trial():
    sys.path.insert(0, "/solver")
    unique_roots = importlib.import_module("primitive").summarize_occurrences
    roots = [f"/consumer/x{i % 31}" for i in range(4096)]
    graph = [{str(i), str(i + 1), str(i + 3)} for i in range(31)]
    def summarize(root):
        start = int(root.split("x")[-1])
        paths = set().union(*graph[start:])
        return len(paths), sum(map(int, paths))
    start = perf_counter()
    direct = [list(summarize(root)) for root in roots]
    direct_cost = perf_counter() - start
    start = perf_counter()
    observed = unique_roots(roots, summarize)
    reuse_cost = perf_counter() - start
    assert observed == direct and len({id(row) for row in observed}) == len(roots)
    return {"correct": True, "executed": True, "excluded_consumer": True,
            "scope": "independent aggregate consumer with 31 distinct names in 4096 requests",
            "direct_cost": direct_cost, "reuse_cost": reuse_cost}


def dispatch(op, p, nonce):
    if op == "inspect":
        return identify(p["files"])
    if op == "validate_workload":
        kind = workload(p["files"])
        if kind == "pressure":
            verify_contrasts(all_histories(kind))
        timings = {cid: profile(files, kind) for cid, files in p["candidates"].items()}
        return {"valid": True, "mechanism": KINDS[kind],
                "candidate_seconds": {cid: t[0] for cid, t in timings.items()},
                "reference_seconds": median(t[1] for t in timings.values()) if timings else None}
    if op == "evaluate":
        kind = workload(p["workload"])
        checks, histories, trials = {}, {}, []
        if kind == "pressure":
            if p["pressure_policy"] != PRESSURE:
                return {"correct": False, "profile": {"failure": "unrecognized pressure policy"}}
            checks, histories, trials = verify_contrasts(all_histories(kind))
        try:
            candidate, reference, peak, corners = profile(p["candidate"], kind)
        except (ValueError, subprocess.SubprocessError) as error:
            return {"correct": False, "profile": {"suite": kind, "failure": str(error),
                                                   "stderr": getattr(error, "stderr", None)}}
        result = {"correct": True, "seconds": candidate, "reference_seconds": reference,
                  "peak_bytes": peak, "profile": {"suite": kind, "corners": corners,
                                                  "contrasts": checks, "history_digests": histories}}
        if trials:
            result["pressure"] = {"candidate": file_identity(p["candidate"]),
                                  "workload": file_identity(p["workload"]),
                                  "policy": digest(PRESSURE), "nonce": nonce, "trials": trials}
        return result
    if op == "check_release":
        return release_check(p)
    if op == "validate_primitive":
        with tempfile.TemporaryDirectory(prefix="rivet-primitive-") as directory:
            path = Path(directory)
            solver = artifact_dir(p["files"], path / "solver")
            return json.loads(sandbox(solver, path, ["primitive"]).stdout)
    raise ValueError(f"unsupported C1 adapter operation {op}")


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "primitive":
            print(json.dumps(primitive_trial()))
        else:
            _, _, role, kind, key = sys.argv
            print(json.dumps(run_trial(role, one_history(kind, key), Path("/data"))))
        return
    request = json.load(sys.stdin)
    if request["protocol"] != "node3.adapter/1":
        raise ValueError("wrong adapter protocol")
    start = process_time()
    result = dispatch(request["op"], request["payload"], request["nonce"])
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    result["cost"] = {"adapter_own_cpu_seconds": process_time() - start,
                      "children_cpu_seconds": children.ru_utime + children.ru_stime}
    print(json.dumps({"protocol": "node3.adapter/1", "nonce": request["nonce"], "result": result},
                     allow_nan=False))


if __name__ == "__main__":
    main()
