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


def validate_workload(payload):
    indices = contrast_indices(payload["files"])
    result = {"valid": True, "reference_seconds": CFG["target_seconds"],
              "mechanism": digest(indices), "candidate_seconds": {}}
    rows = read("state.json")["measurements"]
    for cid in payload["candidate_ids"]:
        timings = next((r["profile"].get("contrast_seconds") for key, r in rows.items()
                        if key.startswith(cid + ":") and r["correct"]), None)
        if timings is None:
            return {"valid": False}
        result["candidate_seconds"][cid] = max(timings[i] for i in indices)
    return result


def equals(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equals(x, y) for x, y in zip(a, b))
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def evaluate(payload, nonce):
    indices = contrast_indices(payload["workload"])
    files = payload["candidate"]
    oracle = read(STAGE / "control/public_oracle.json")
    with execute(files) as live:
        tests = probe(live, "test", max_s=25)
        if tests != {"passed": 153, "required": 153, "exit_code": 0}:
            return {"correct": False, "profile": {"public_tests": tests}}
        rows = probe(live, "suite --samples 8")
        if len(rows) != len(oracle) or any(a["case"] != b["case"] or not equals(a["values"], b["values"])
                                          for a, b in zip(rows, oracle)):
            return {"correct": False, "profile": {"public_tests": tests, "contrasts_unchanged": False}}
        timing = probe(live, "bench --samples 48 --score-last 32")
        telemetry = probe(live, "profile")
        memory = live.command("cat /sys/fs/cgroup/memory.peak", min(2, time_left(2))).stdout
    timings = [r["mean"] for r in rows]
    artifact_id = artifact(files)
    result = {"correct": True, "seconds": timing["mean"] if indices == list(range(len(CASES)))
              else max(timings[i] for i in indices), "reference_seconds": CFG["target_seconds"],
              "peak_bytes": int(memory), "profile": {"public_tests": tests, "public_timing": timing,
                                                     "contrast_seconds": timings, "calls": telemetry["profile"][:12]},
              "pressure": {"candidate": artifact_id, "workload": artifact(payload["workload"]),
                           "policy": digest(payload["pressure_policy"]), "nonce": nonce,
                           "trials": [{"cell": CASES[i]["cell"], "trial": digest(CASES[i]), "satisfied": True,
                                       "evidence": digest([rows[i], oracle[i]])} for i in indices]}}
    spec = witness_spec(payload["prediction"])
    if spec and payload["class_key"].startswith("executed:"):
        trace_file = Path("traces") / (digest([artifact_id, spec]) + ".json")
        if trace_file.is_file():
            # A discounted call cost is empirical, and only applies in the full public scope.
            lower = min(min(row["witness"]["seconds"] for row in read(trace_file)) * 0.5, timing["mean"] * 0.8)
            if lower > CFG["target_seconds"] and indices == list(range(len(CASES))):
                result["floor"] = {"kind": "empirical", "lower_seconds": lower,
                                   "reference_upper_seconds": CFG["target_seconds"],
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
        result = {"pass": all(r["correct"] and r["seconds"] <= CFG["target_seconds"] for r in payload["measurements"].values()),
                  "policy_digest": digest(payload["policy"])}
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
    from runtime import (POLICY, PUBLIC, STAGE, checkout, container, native_build, read,
                         rebuild_required, restore_tests, write)
    CFG = read(POLICY)
    OPERATOR = read("task.json")
    CASES = read(PUBLIC / "pressure_cases.json")
    main()
