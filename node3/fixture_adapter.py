#!/usr/bin/env python3
"""TEST DOUBLE ONLY. Scripted scores/floors test contracts, not AI capability.

The structural fixture actually parses supplied source. Its tiny AST classifier
is deliberately not a general paradigm detector or a causal proof checker.
All performance, primitive-benefit and discharge receipts are controlled fixtures.
"""
import ast
import hashlib
import json
from pathlib import Path
import sys
import time


def digest(x):
    raw = x if isinstance(x, bytes) else json.dumps(x, sort_keys=True,
        separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def main():
    start = time.process_time()
    config = json.loads(Path(sys.argv[1]).read_text())
    request = json.load(sys.stdin)
    p, op = request["payload"], request["op"]
    if op == "inspect":
        tree = ast.parse(Path(p["files"][0]["path"]).read_text())
        family = "+".join(sorted({type(n).__name__ for n in ast.walk(tree)
                                 if isinstance(n, (ast.operator, ast.comprehension))}))
        observed = {"materialization": family}
        result = {"class_key": "fixture_ast:" + family, "axis_witnesses": observed}
        if config.get("confirm", True):
            files = [{k: f[k] for k in ("name", "sha256")} for f in p["files"]]
            result["discriminator"] = {"executed": True, "artifact_digest": digest(files),
                "receipt": digest(ast.dump(tree)), "axes": list(observed),
                "discharges": [{"commitment": k, "scope": p["escape_obligations"].get("scope"),
                    "checker_receipt": "CONTROLLED_FIXTURE_NOT_PROOF", "satisfied": True}
                    for k in config.get("discharges", [])]}
    elif op == "validate_workload":
        w = json.loads(Path(p["files"][0]["path"]).read_text())
        result = {"valid": w.get("valid", True), "mechanism": w["mechanism"],
                  "candidate_seconds": {k: w.get("seconds", 1) for k in p["candidate_ids"]},
                  "reference_seconds": w.get("reference_seconds", 1)}
    elif op == "evaluate":
        if config.get("adapter_fail"): raise RuntimeError("controlled failed retry")
        result = {"correct": True, "seconds": .01, "reference_seconds": 1,
                  "peak_bytes": 4096, "profile": {"fixture": True}}
        result.update(config.get("evaluate", {}))
        workload = json.loads(Path(p["workload"][0]["path"]).read_text())
        result.update(workload.get("evaluation", {}))
        if config.get("pressure", True) is not False:
            plan = p["pressure_policy"]
            manifest = lambda files: [{k: f[k] for k in ("name", "sha256")} for f in files]
            result["pressure"] = {"candidate": digest(manifest(p["candidate"])),
                "workload": digest(manifest(p["workload"])), "policy": digest(plan),
                "nonce": request["nonce"], "trials": [{"cell": cell,
                    "trial": digest([workload.get("trial_basis", workload["mechanism"]), cell]),
                    "satisfied": workload.get("pressure_satisfied", True),
                    "evidence": "CONTROLLED_PRESSURE_FIXTURE_NOT_CAUSAL_PROOF"}
                    for cell in workload.get("pressure_cells", list(plan.get("cells", {})))]}
            if isinstance(config.get("pressure"), dict):
                result["pressure"].update(config["pressure"])
    elif op == "validate_primitive":
        result = {"correct": True, "executed": True, "excluded_consumer": True,
                  "scope": "controlled protocol fixture", "direct_cost": 10, "reuse_cost": 1}
        result.update(config.get("primitive", {}))
    elif op == "reuse":
        result = {"used_primitive": p["primitive_id"], "applicable": True,
                  "fixture_output": p["input"]}
    elif op == "reassess_quarantine":
        result = {"revoke": True, "checker_receipt": "controlled reassessment fixture",
                  "reason": "test reopens a provisional empirical policy"}
    elif op == "check_release":
        result = {"pass": config.get("release_pass", True),
                  "policy_digest": digest(p["policy"]), "scope": "development only"}
    else:
        raise ValueError("unsupported fixture operation: " + op)
    result["cost"] = {"adapter_own_cpu_seconds": time.process_time() - start,
                       "measurement_kind": "CONTROLLED_PROTOCOL_FIXTURE"}
    print(json.dumps({"protocol": "node3.adapter/1", "nonce": request["nonce"], "result": result}))


if __name__ == "__main__":
    main()
