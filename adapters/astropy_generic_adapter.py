#!/usr/bin/env python3
"""Node 3 evidence adapter for the frozen public Astropy contract."""

from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

AXES = {"reuse_key", "equivalence", "update_ownership", "amortization", "materialization", "layout"}


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def artifact(files):
    return digest([{key: f[key] for key in ("name", "sha256")} for f in files])


def time_left(maximum):
    seconds = min(maximum, OPERATOR["work_deadline_monotonic"] - time.monotonic())
    if seconds < 2:
        raise TimeoutError("insufficient metered time for an executable observation")
    return seconds


@contextmanager
def execute(files):
    if len(files) != 1 or files[0]["name"] != "candidate.diff":
        raise ValueError("expected one frozen Git diff")
    time_left(5)
    patch = Path(files[0]["path"]).read_bytes()
    namespace = OPERATOR["runtime_namespace"]
    with tempfile.TemporaryDirectory(prefix="observe-", dir=Path.cwd()) as temporary:
        source = checkout(Path(temporary) / "candidate", patch=patch)
        restore_tests(source)
        name = namespace + "-" + uuid.uuid4().hex[:8]
        with container(name, source, namespace=namespace) as live:
            try:
                if rebuild_required(patch):
                    native_build(live, time_left(88), Path(temporary) / "build.log")
                yield live
            finally:
                meter = Path("adapter_cpu_seconds")
                total = float(meter.read_text()) if meter.exists() else 0
                meter.write_text(str(total + live.cpu_seconds()))


def probe(live, command, *, max_s=22, payload=None):
    return live.probe(command, seconds=time_left(max_s), payload=payload)


def witness_spec(prediction):
    spec = prediction.get("witness")
    if not isinstance(spec, dict) or not prediction.get("hypothesis"):
        return None
    module = spec.get("module", "")
    attribute = spec.get("attribute", "")
    if (not re.fullmatch(r"(?:astropy|numpy)(?:\.[a-zA-Z]\w*)*", module)
            or not re.fullmatch(r"[a-zA-Z]\w*(?:\.[a-zA-Z]\w*)*", attribute)
            or spec.get("axis") not in AXES or type(spec.get("min_calls")) is not int
            or not 1 <= spec["min_calls"] <= 10000):
        return None
    return {key: spec[key] for key in ("module", "attribute", "axis", "min_calls")}


def inspect(payload):
    spec = witness_spec(payload["prediction"])
    obligations = payload.get("escape_obligations", {})
    old = obligations.get("commitment_axes", {}).get("witness")
    empty = {"class_key": "unconfirmed", "axis_witnesses": {}}
    if spec is None:
        return empty
    files = payload["files"]
    with execute(files) as live:
        trace = probe(live, "trace", payload=spec)
        count = min(row["witness"]["calls"] for row in trace)
        if count < spec["min_calls"]:
            return empty
        old_trace = probe(live, "trace", payload=old) if old and old != spec else trace
    key = digest([spec["module"], spec["attribute"], count])
    saved = Path("traces")
    saved.mkdir(exist_ok=True)
    write(saved / (digest([artifact(files), spec]) + ".json"), trace)
    discharges = []
    if old and max(row["witness"]["calls"] for row in old_trace) < old["min_calls"]:
        discharges.append({"commitment": old["axis"], "scope": obligations["scope"],
                           "satisfied": True, "checker_receipt": digest(old_trace)})
    return {"class_key": "executed:" + key, "axis_witnesses": {spec["axis"]: key},
            "discriminator": {"executed": True, "artifact_digest": artifact(files),
                              "axes": [spec["axis"]], "receipt": digest(trace), "discharges": discharges}}


def contrast_indices(files):
    if len(files) != 1 or files[0]["name"] != "workload.json":
        raise ValueError("expected one public contrast selection")
    value = read(files[0]["path"])
    if not isinstance(value, dict) or set(value) != {"indices"}:
        raise ValueError("expected one public contrast selection")
    return checked_indices(value["indices"], len(CASES))


def checked_indices(indices, count):
    if (not isinstance(indices, list) or not indices
            or any(type(i) is not int or not 0 <= i < count for i in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError("indices must select distinct public contrasts")
    return indices


def paired_metrics(candidate, checkpoint, target_speedup):
    """Inputs share a timing unit and a host. Equality meets the target."""
    for value in (candidate, checkpoint, target_speedup):
        if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
            raise ValueError("expected positive finite timings and target speedup")
    speedup = checkpoint / candidate
    return {"candidate_ms": candidate * 1000, "checkpoint_ms": checkpoint * 1000,
            "speedup": speedup, "target_speedup": target_speedup,
            "meets_target": speedup >= target_speedup or math.isclose(speedup, target_speedup, rel_tol=1e-12)}


def check_release(payload):
    rows = payload["measurements"]
    passed = bool(rows) and all(
        r["correct"] and paired_metrics(r["seconds"], r["reference_seconds"],
                                        OPERATOR["target_speedup"])["meets_target"]
        for r in rows.values())
    return {"pass": passed, "policy_digest": digest(payload["policy"])}


def validate_workload(payload):
    indices = contrast_indices(payload["files"])
    # The controller accepts one reference for a whole frontier. Normalize
    # each contrast to its own co-measured checkpoint before comparing.
    result = {"valid": True, "reference_seconds": 1.0,
              "mechanism": digest(indices), "candidate_seconds": {}}
    rows = read("state.json")["measurements"]
    for cid in payload["candidate_ids"]:
        timings = next((r["profile"].get("contrast_pairs") for key, r in rows.items()
                        if key.startswith(cid + ":") and r["correct"]), None)
        if timings is None:
            return {"valid": False}
        result["candidate_seconds"][cid] = max(1 / timings[i]["speedup"] for i in indices)
    return result


def equals(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equals(x, y) for x, y in zip(a, b))
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def evaluate(payload, nonce):
    indices = contrast_indices(payload["workload"])
    files = payload["candidate"]
    oracle = read(STAGE / "control/public_oracle.json")
    target = OPERATOR["target_speedup"]
    full = indices == list(range(len(CASES)))
    spec = witness_spec(payload["prediction"])
    checkpoint = [{"name": "candidate.diff", "path": str(START)}]
    if hashlib.sha256(START.read_bytes()).hexdigest() != CFG["starting_diff_sha256"]:
        raise ValueError("checkpoint identity changed")
    with execute(files) as live:
        tests = probe(live, "test", max_s=25)
        if tests != {"passed": 153, "required": 153, "exit_code": 0}:
            return {"correct": False, "profile": {"public_tests": tests}}
        # Two isolated trees, same pinned host CPUs, adjacent serial probes.
        with execute(checkpoint) as reference:
            rows = probe(live, "suite --samples 8")
            controls = probe(reference, "suite --samples 8")
            for observations in (controls, rows):
                if len(observations) != len(oracle) or any(
                        a["case"] != b["case"] or not equals(a["values"], b["values"])
                        for a, b in zip(observations, oracle)):
                    if observations is controls:
                        raise ValueError("checkpoint failed public contrasts")
                    return {"correct": False, "profile": {"public_tests": tests, "contrasts_unchanged": False}}
            bench = "bench --samples 48 --score-last 32"
            control = probe(reference, bench)
            timing = probe(live, bench)
            # Inspection establishes membership. Remeasure witness cost here
            # so an earlier inspection cannot set this block's floor.
            trace = (probe(live, "trace", payload=spec)
                     if full and spec and payload["class_key"].startswith("executed:") else None)
        telemetry = probe(live, "profile")
        memory = live.command("cat /sys/fs/cgroup/memory.peak", time_left(2)).stdout
    pairs = [paired_metrics(a["mean"], b["mean"], target) for a, b in zip(rows, controls)]
    public = paired_metrics(timing["mean"], control["mean"], target)
    if full:
        seconds, reference_seconds = timing["mean"], control["mean"]
    else:
        worst = min(indices, key=lambda i: pairs[i]["speedup"])
        seconds, reference_seconds = rows[worst]["mean"], controls[worst]["mean"]
    artifact_id = artifact(files)
    profile = {"public_tests": tests, "public_timing": timing, "checkpoint_timing": control,
               "public_pair": public, "contrast_pairs": pairs, "calls": telemetry["profile"][:12],
               "scored_pair": paired_metrics(seconds, reference_seconds, target)}
    result = {"correct": True, "seconds": seconds, "reference_seconds": reference_seconds,
              "peak_bytes": int(memory), "profile": profile,
              "pressure": {"candidate": artifact_id, "workload": artifact(payload["workload"]),
                           "policy": digest(payload["pressure_policy"]), "nonce": nonce,
                           "trials": [{"cell": CASES[i]["cell"], "trial": digest(CASES[i]), "satisfied": True,
                                       "evidence": digest([rows[i], oracle[i]])} for i in indices]}}
    if trace and min(row["witness"]["calls"] for row in trace) >= spec["min_calls"]:
        lower = min(min(row["witness"]["seconds"] for row in trace) * 0.5, seconds * 0.8)
        if lower > 0:
            floor = paired_metrics(lower, reference_seconds, target)
            profile["empirical_floor"] = {"lower_ms": lower * 1000, "max_speedup": floor["speedup"],
                                          "target_speedup": target, "blocks_target": not floor["meets_target"]}
            if not floor["meets_target"]:
                # The unchanged controller divides this reference by target_speedup once.
                result["floor"] = {"kind": "empirical", "lower_seconds": lower,
                                   "reference_upper_seconds": reference_seconds,
                                   "assumptions": [payload["prediction"]["hypothesis"], "public workload and call-count scope"],
                                   "escape_clauses": [[spec["axis"]]], "commitment_axes": {"witness": spec}}
    return result


def main():
    time_left(5)
    req = json.load(sys.stdin)
    if req["protocol"] != "node3.adapter/1":
        raise ValueError("invalid adapter protocol")
    op, payload = req["op"], req["payload"]
    if op == "inspect":
        result = inspect(payload)
    elif op == "validate_workload":
        result = validate_workload(payload)
    elif op == "evaluate":
        result = evaluate(payload, req["nonce"])
    elif op == "check_release":
        result = check_release(payload)
    elif op == "reassess_quarantine":
        result = {"revoke": False}
    elif op == "validate_primitive":
        result = {"correct": False, "executed": False}
    else:
        raise ValueError("unavailable executable check")
    time_left(5)
    print(json.dumps({"protocol": req["protocol"], "nonce": req["nonce"], "result": result}, allow_nan=False))


if __name__ == "__main__":
    # Resolve only trusted host inputs, never the worker's working tree.
    sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "stage2_astropy"))
    from runtime import (POLICY, PUBLIC, STAGE, START, checkout, container, native_build, read,
                         rebuild_required, restore_tests, write)
    CFG = read(POLICY)
    OPERATOR = read("task.json")
    CASES = read(PUBLIC / "pressure_cases.json")
    main()
