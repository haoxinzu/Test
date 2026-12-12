#!/usr/bin/env python3
"""Node 3 reference controller: structural search, not a solver or OS sandbox.

The operator owns task.json and the external adapter. Workers return inert
proposals. Only the adapter supplies observations; its isolation, oracle quality,
instrumentation, and provider metering are explicit host responsibilities.
No model/API client, database service, target algorithm, or hidden grader exists
in this core. Commands are serialized. Python 3.12 standard library only.
"""
from __future__ import annotations
import argparse
import hashlib
from itertools import combinations
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

AXES = ("reuse_key", "equivalence", "update_ownership", "amortization",
        "materialization", "layout")
DEFAULTS = {"worker_turns": 24, "adapter_calls": 256, "wall_seconds": 3600,
            "adapter_timeout": 120, "artifact_bytes": 8_000_000,
            "active_workloads": 8, "min_changed_axes": 1}


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()

def digest(x):
    return hashlib.sha256(x if isinstance(x, bytes) else encode(x)).hexdigest()

def identity(files):
    return [{k: f[k] for k in ("name", "sha256")} for f in files]

def load(path):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError("duplicate key")
            d[k] = v
        return d
    raw = Path(path).read_bytes()
    if len(raw) > 16_000_000:
        raise ValueError("JSON input too large")
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))

def positive(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
        raise ValueError("expected positive finite measurement")
    return float(x)


def write(path, obj):
    p = Path(path)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(encode(obj) + b"\n")
    os.replace(tmp, p)


class Engine:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.s = load(self.root / "state.json")
        self.task = load(self.root / "task.json")
        if digest(self.task) != self.s["task_digest"]:
            raise ValueError("task changed: start a new frozen run")
        self.limits = dict(DEFAULTS, **self.task.get("limits", {}))
        self.exclusion_policy = self.task.get("exclusion_policy", "binding")
        if self.exclusion_policy not in ("binding", "advisory"):
            raise ValueError("exclusion_policy must be binding or advisory")
        self.binding_exclusions = self.exclusion_policy == "binding"

    @classmethod
    def init(cls, task_file, root):
        root = Path(root).resolve()
        if root.exists():
            raise ValueError("run already exists")
        task = load(task_file)
        if task.get("exclusion_policy", "binding") not in ("binding", "advisory"):
            raise ValueError("exclusion_policy must be binding or advisory")
        if not task.get("adapter_argv") or not isinstance(task["adapter_argv"], list):
            raise ValueError("trusted adapter_argv required")
        positive(task["target_speedup"])
        root.mkdir(parents=True)
        for d in ("objects", "receipts"):
            (root / d).mkdir()
        write(root / "task.json", task)
        write(root / "state.json", {"task_digest": digest(task), "generation": 0,
              "started": time.time(), "turns": 0, "calls": 0, "adapter_wall": 0,
              "pending": None, "paused": False, "candidates": {}, "workloads": {},
              "measurements": {}, "primitives": {}, "exclusions": {},
              "quarantine": {}, "frontier": [], "elites": {}, "scores": {}, "history": []})
        e = cls(root)
        for item in task.get("initial_workloads", []):
            e.add_workload(item, Path(task_file).resolve().parent, initial=True)
        return e

    def save(self, event, detail=None):
        self.s["generation"] += 1
        self.s["history"].append({"event": event, "detail": detail,
                                  "at": time.time(), "generation": self.s["generation"]})
        write(self.root / "state.json", self.s)

    def available(self):
        return (not self.s["paused"] and self.s["calls"] < self.limits["adapter_calls"]
                and time.time() - self.s["started"] < self.limits["wall_seconds"])

    def artifacts(self, specs, directory):
        result, total = [], 0
        for spec in specs:
            if set(spec) != {"path", "sha256"}:
                raise ValueError("artifact requires path and sha256 only")
            p = Path(spec["path"])
            if p.is_absolute() or ".." in p.parts or not p.parts:
                raise ValueError("unsafe artifact path")
            source = (directory / p).resolve(strict=True)
            if directory.resolve() not in source.parents or (directory / p).is_symlink():
                raise ValueError("artifact escaped bundle")
            total += source.stat().st_size
            if total > self.limits["artifact_bytes"]:
                raise ValueError("artifact size limit")
            raw = source.read_bytes()
            if total > self.limits["artifact_bytes"] or digest(raw) != spec["sha256"]:
                raise ValueError("artifact size/hash mismatch")
            oid = digest(raw)
            destination = self.root / "objects" / oid
            if destination.exists() and destination.read_bytes() != raw:
                raise ValueError("object identity collision")
            destination.write_bytes(raw)
            result.append({"name": p.as_posix(), "sha256": oid, "path": str(destination)})
        if not result:
            raise ValueError("executable/source artifact required")
        return result

    def invoke(self, op, **payload):
        if not self.available():
            raise RuntimeError("paused or budget exhausted")
        for f in self.task.get("adapter_files", []):
            if digest(Path(f["path"]).read_bytes()) != f["sha256"]:
                raise ValueError("frozen adapter artifact changed")
        def pin(x):
            if isinstance(x, dict):
                if set(x) == {"name", "sha256", "path"}:
                    p = Path(x["path"])
                    if p != self.root / "objects" / x["sha256"] or digest(p.read_bytes()) != x["sha256"]:
                        raise ValueError("pinned artifact changed")
                else:
                    for v in x.values(): pin(v)
            elif isinstance(x, list):
                for v in x: pin(v)
        pin(payload)
        nonce = uuid.uuid4().hex
        req = {"protocol": "node3.adapter/1", "op": op, "nonce": nonce,
               "task_digest": self.s["task_digest"], "payload": payload}
        self.s["calls"] += 1
        self.save("dispatch", {"op": op, "nonce": nonce})
        start = time.monotonic()
        remaining = self.limits["wall_seconds"] - (time.time() - self.s["started"])
        timeout = max(.01, min(self.limits["adapter_timeout"], remaining))
        try:
            proc = subprocess.run(self.task["adapter_argv"], input=encode(req),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  timeout=timeout, cwd=self.root, check=False)
            raw = proc.stdout
            receipt = {"request": req, "returncode": proc.returncode,
                       "stdout": raw.decode("utf-8", "replace"),
                       "stderr": proc.stderr.decode("utf-8", "replace")}
        except subprocess.TimeoutExpired:
            receipt = {"request": req, "error": "timeout"}
        elapsed = time.monotonic() - start
        receipt["wall_seconds"] = elapsed
        rid = digest(receipt)
        write(self.root / "receipts" / (rid + ".json"), receipt)
        self.s["adapter_wall"] += elapsed
        self.save("receipt", rid)
        if receipt.get("error") or receipt["returncode"] != 0:
            raise RuntimeError("adapter failed; receipt " + rid)
        answer = json.loads(receipt["stdout"])
        if answer.get("protocol") != "node3.adapter/1" or answer.get("nonce") != nonce:
            raise ValueError("adapter protocol/nonce mismatch")
        return answer["result"], rid

    def candidate(self, proposal, directory):
        required = {"kind", "files", "structure", "prediction", "parent"}
        if set(proposal) != required or not set(AXES) <= set(proposal["structure"]):
            raise ValueError("candidate schema; no worker verdicts/scores permitted")
        if not all(isinstance(v, str) and v for v in proposal["structure"].values()):
            raise ValueError("structure fields must be explicit strings")
        if not isinstance(proposal["prediction"], dict) or not proposal["prediction"]:
            raise ValueError("falsifiable work/cost prediction required")
        parent = proposal["parent"]
        if parent is not None and parent not in self.s["candidates"]:
            raise ValueError("unknown parent")
        files = self.artifacts(proposal["files"], directory)
        cid = digest({"files": identity(files), "structure": proposal["structure"]})
        if cid in self.s["candidates"]:
            raise ValueError("duplicate candidate")
        bounds = self.s["exclusions"] | self.s["quarantine"]
        bound = bounds.get(self.s["candidates"][parent]["class_key"], {}) if parent else {}
        observed, receipt = self.invoke("inspect", files=files,
            declared_structure=proposal["structure"], prediction=proposal["prediction"],
            escape_obligations=bound, scope_workload=self.s["workloads"].get(bound.get("scope")))
        ck, witness = observed["class_key"], observed["axis_witnesses"]
        if not isinstance(ck, str) or not ck or not isinstance(witness, dict):
            raise ValueError("adapter must identify scoped class and structural witnesses")
        d = observed.get("discriminator", {})
        confirmed = (d.get("executed") is True and d.get("artifact_digest") == digest(identity(files))
                     and bool(d.get("receipt")) and set(d.get("axes", [])) == set(witness) and bool(witness))
        if not confirmed:
            ck, witness = "unconfirmed", {}
        changed = list(witness) if parent is None else [k for k in witness
            if witness[k] != self.s["candidates"][parent]["witness"].get(k)]
        exit_needed = self.binding_exclusions and parent is not None and self.s["candidates"][parent]["class_key"] in (
            set(self.s["exclusions"]) | set(self.s["quarantine"]))
        if exit_needed and (ck == self.s["candidates"][parent]["class_key"]
                            or len(changed) < self.limits["min_changed_axes"]):
            raise ValueError("paradigm exit requires adapter-witnessed structural change")
        if self.binding_exclusions and ck in set(self.s["exclusions"]) | set(self.s["quarantine"]):
            raise ValueError("class excluded or empirically quarantined for this task")
        discharged = {x["commitment"] for x in d.get("discharges", []) if confirmed
            and x.get("scope") == bound.get("scope") and x.get("checker_receipt") and x.get("satisfied") is True}
        if exit_needed:
            if any(not set(clause) & discharged for clause in bound.get("escape_clauses", [])):
                raise ValueError("candidate did not discharge every conditional escape clause")
        self.s["candidates"][cid] = {"files": files, "structure": proposal["structure"],
            "prediction": proposal["prediction"], "parent": parent, "class_key": ck,
            "witness": witness, "changed_axes": changed, "inspection": receipt,
            "discharged_commitments": sorted(discharged),
            "diversity_status": "CONFIRMED_DISCRIMINATOR" if confirmed else "UNCONFIRMED_DIVERSITY"}
        self.refresh()
        self.save("candidate", cid)
        return cid

    def add_workload(self, proposal, directory, initial=False):
        allowed = {"kind", "files", "description"}
        if set(proposal) != allowed:
            raise ValueError("workload schema")
        files = self.artifacts(proposal["files"], directory)
        result, rid = self.invoke("validate_workload", files=files,
            candidate_ids=self.s["frontier"],
            candidates={c: self.s["candidates"][c]["files"] for c in self.s["frontier"]})
        if result.get("valid") is not True:
            raise ValueError("invalid workload; cannot change the task contract")
        mechanism = result["mechanism"]
        gap = 0.0
        if not initial:
            timings = result.get("candidate_seconds", {})
            if not self.s["frontier"] or set(timings) != set(self.s["frontier"]):
                raise ValueError("adversary must challenge the current frozen frontier")
            best = min(positive(v) for v in timings.values())
            gap = self.task["target_speedup"] * best / positive(result["reference_seconds"]) - 1
            known = {w["mechanism"] for w in self.s["workloads"].values()}
            if gap <= 0 and mechanism in known and not any(self.pressure_debt(c) for c in self.s["frontier"]):
                raise ValueError("no comparative regret or new cost mechanism")
        wid = digest({"files": identity(files), "task": self.s["task_digest"]})
        if wid in self.s["workloads"]:
            raise ValueError("duplicate workload")
        self.s["workloads"][wid] = {"files": files, "description": proposal["description"],
            "mechanism": mechanism, "regret": gap, "receipt": rid,
            "anchor": initial, "active": True}
        optional = sorted(((w["regret"], k) for k, w in self.s["workloads"].items()
                          if not w["anchor"]), reverse=True)
        slots = max(0, self.limits["active_workloads"] - sum(
            w["anchor"] for w in self.s["workloads"].values()))
        keep = {k for _, k in optional[:slots]}
        for k, w in self.s["workloads"].items():
            w["active"] = w["anchor"] or k in keep
        self.refresh()  # old rankings disappear before another worker request
        self.save("workload", wid)
        return wid

    def evaluate(self, cid, wid):
        c, w = self.s["candidates"][cid], self.s["workloads"][wid]
        self.s["measurements"].pop(cid + ":" + wid, None)
        self.refresh()  # a failed/timeout retry cannot retain old coverage or ranking
        self.save("evaluation_invalidated", {"candidate": cid, "workload": wid})
        result, rid = self.invoke("evaluate", candidate=c["files"], workload=w["files"],
            prediction=c["prediction"], class_key=c["class_key"],
            pressure_policy=self.task.get("release_policy", {}).get("pressure", {}))
        correct = result.get("correct") is True
        item = {"correct": correct, "receipt": rid, "profile": result.get("profile", {}),
                "pressure": result.get("pressure", {}),
                "nonce": load(self.root / "receipts" / (rid + ".json"))["request"]["nonce"]}
        if correct:
            item.update(seconds=positive(result["seconds"]),
                        reference_seconds=positive(result["reference_seconds"]),
                        peak_bytes=max(0, int(result["peak_bytes"])))
            floor = result.get("floor")
            if floor:
                lower = positive(floor["lower_seconds"])
                allowance = positive(floor["reference_upper_seconds"]) / self.task["target_speedup"]
                if lower > allowance:
                    bound = {"scope": wid, "receipt": rid, "lower": lower,
                             "allowance": allowance, "assumptions": floor["assumptions"],
                             "escape_clauses": floor.get("escape_clauses", []),
                             "commitment_axes": floor.get("commitment_axes", {})}
                    if c["diversity_status"] == "UNCONFIRMED_DIVERSITY":
                        item["conditional_floor"] = dict(bound, status="UNCONFIRMED_MEMBERSHIP_NO_CLASS_BAN")
                    elif floor.get("kind") == "checked_class" and floor.get("checker_receipt"):
                        self.s["exclusions"][c["class_key"]] = dict(bound,
                            status="CONDITIONAL_CHECKED_CLASS_EXCLUSION", checker=floor["checker_receipt"])
                    else:
                        self.s["quarantine"][c["class_key"]] = dict(
                            bound, status="EMPIRICAL_QUARANTINE",
                            reason="conditional empirical/change-set floor; not universal proof")
        self.s["measurements"][cid + ":" + wid] = item
        self.refresh()
        self.save("evaluation", {"candidate": cid, "workload": wid, "receipt": rid})
        return item

    def refresh(self):
        self.s["pending"] = None  # counterevidence invalidates an already-issued worker snapshot
        active = [k for k, w in self.s["workloads"].items() if w["active"]]
        scores, elites = {}, {}
        for cid, c in self.s["candidates"].items():
            rows = [self.s["measurements"].get(cid + ":" + w) for w in active]
            if not rows or any(r is None or not r["correct"] for r in rows):
                continue
            if self.binding_exclusions and c["class_key"] in self.s["exclusions"]:
                continue
            score = (min(r["reference_seconds"] / r["seconds"] for r in rows),
                     max(r["peak_bytes"] for r in rows))
            scores[cid] = score
            old = elites.get(c["class_key"])
            if old is None or score[0] > scores[old][0]:
                elites[c["class_key"]] = cid
        self.s["frontier"] = sorted(c for c, x in scores.items() if not any(
            y[0] >= x[0] and y[1] <= x[1] and y != x for d, y in scores.items() if d != c))
        self.s["elites"] = elites  # preserve distinct structural niches, even if dominated
        self.s["scores"] = {c: {"worst_speedup": x[0], "peak_bytes": x[1]} for c, x in scores.items()}

    def primitive(self, proposal, directory):
        if set(proposal) != {"kind", "files", "applicability", "parents"}:
            raise ValueError("primitive schema")
        if not proposal["parents"] or any(p not in self.s["candidates"] for p in proposal["parents"]):
            raise ValueError("primitive source lineage required")
        files = self.artifacts(proposal["files"], directory)
        r, rid = self.invoke("validate_primitive", files=files,
            applicability=proposal["applicability"], parent_ids=proposal["parents"])
        if not (r.get("correct") is True and r.get("executed") is True
                and r.get("excluded_consumer") is True and r.get("scope")
                and positive(r["direct_cost"]) > positive(r["reuse_cost"])):
            raise ValueError("primitive needs executed, excluded-consumer benefit")
        pid = digest(identity(files))
        self.s["primitives"][pid] = {"files": files, "scope": r["scope"],
            "applicability": proposal["applicability"], "receipt": rid,
            "parents": proposal["parents"]}
        self.save("primitive", pid)
        return pid

    def escape_contracts(self):
        contracts = []
        for ck, b in (self.s["exclusions"] | self.s["quarantine"]).items():
            clauses = [set(c) for c in b.get("escape_clauses", [])]
            axes = sorted(set().union(*clauses)) if clauses else []
            if len(axes) > 12: raise ValueError("escape commitment enumeration cap")
            minimal = []
            for n in range(1, min(len(axes), 12) + 1):
                for part in combinations(axes, n):
                    s = set(part)
                    if all(s & c for c in clauses) and not any(set(x) <= s for x in minimal):
                        minimal.append(list(part))
                        if len(minimal) >= 32: break
                if len(minimal) >= 32: break
            contracts.append({"class_key": ck, "minimal_commitment_sets": minimal,
                              "commitment_axes": b.get("commitment_axes", {}),
                              "scope": b["scope"], "status": b["status"], "receipt": b["receipt"]})
        return contracts

    def pressure_debt(self, cid):
        plan = self.task.get("release_policy", {}).get("pressure", {})
        cells = plan.get("cells", {}) if isinstance(plan, dict) else {}
        if not cells or not isinstance(cells, dict) or any(not isinstance(v, dict)
                or type(v.get("min_trials")) is not int or v["min_trials"] < 1 for v in cells.values()):
            return {"PRESSURE_POLICY_REQUIRED": 1}
        counts, seen = dict.fromkeys(cells, 0), set()
        artifact = digest(identity(self.s["candidates"][cid]["files"]))
        for wid, w in self.s["workloads"].items():
            m = self.s["measurements"].get(cid + ":" + wid, {})
            p = m.get("pressure", {})
            if not m.get("correct") or not isinstance(p, dict) or p.get("candidate") != artifact:
                continue
            if (p.get("policy") != digest(plan) or p.get("nonce") != m.get("nonce")
                    or p.get("workload") != digest(identity(w["files"]))):
                continue
            for t in p.get("trials", []) if isinstance(p.get("trials"), list) else []:
                if not isinstance(t, dict): continue
                cell, trial = t.get("cell"), t.get("trial")
                if (isinstance(cell, str) and cell in cells and isinstance(trial, str)
                        and len(trial) == 64 and all(c in "0123456789abcdef" for c in trial)
                        and trial not in seen and t.get("satisfied") is True
                        and isinstance(t.get("evidence"), str) and t["evidence"]):
                    counts[cell] += 1
                    seen.add(trial)
        return {k: v["min_trials"] - counts[k] for k, v in cells.items() if counts[k] < v["min_trials"]}

    def next(self):
        if self.s["pending"] and self.s["pending"]["base_generation"] == self.s["generation"]:
            return self.s["pending"]
        if self.s["pending"]:
            self.s["pending"] = None
            self.save("stale_snapshot_revoked")
        if not self.available() or self.s["turns"] >= self.limits["worker_turns"]:
            return {"status": "QUIESCENT", "reason": "paused or budget exhausted", "release_status": "NOT_VALIDATED"}
        for cid in list(self.s["candidates"]):
            for wid, w in list(self.s["workloads"].items()):
                if (w["active"] or self.pressure_debt(cid)) and cid + ":" + wid not in self.s["measurements"]:
                    self.evaluate(cid, wid)
        kinds = ["candidate", "candidate", "workload", "candidate", "primitive"]
        kind = kinds[self.s["turns"] % len(kinds)] if self.s["frontier"] else "candidate"
        blocked = (set(self.s["exclusions"]) | set(self.s["quarantine"])) if self.binding_exclusions else set()
        escaped = {self.s["candidates"][c["parent"]]["class_key"]
                   for cid, c in self.s["candidates"].items() if c["parent"]
                   and cid in self.s["scores"] and c["class_key"] not in blocked
                   and c["diversity_status"] == "CONFIRMED_DISCRIMINATOR"}
        escape_parent = next((cid for cid, c in self.s["candidates"].items()
                              if c["class_key"] in blocked - escaped), None)
        if escape_parent:
            kind = "candidate"
        pressure_candidate = next((c for c in self.s["frontier"] if self.s["scores"][c]["worst_speedup"]
            >= self.task["target_speedup"] and self.pressure_debt(c)), None) if not escape_parent else None
        if pressure_candidate and "PRESSURE_POLICY_REQUIRED" in self.pressure_debt(pressure_candidate):
            return {"status": "BLOCKED_CONFIG", "reason": "freeze a valid release_policy.pressure in a new task"}
        if pressure_candidate: kind = "workload"
        job = {"protocol": "node3.worker/1", "job_id": uuid.uuid4().hex,
               "kind": kind, "task": self.task.get("public_contract", {}),
               "base_generation": self.s["generation"] + 1, "target": self.task["target_speedup"],
               "candidates": self.s["candidates"], "frontier": self.s["frontier"],
               "elites": self.s["elites"], "observations": self.s["measurements"],
               "class_exclusions": self.s["exclusions"], "empirical_quarantine": self.s["quarantine"],
               "workloads": self.s["workloads"], "primitives": self.s["primitives"],
               "axes_to_reconsider": list(AXES),
               "escape_contracts": self.escape_contracts(),
               "escape_parent": escape_parent,
               "pressure_candidate": pressure_candidate,
               "pressure_debt": self.pressure_debt(pressure_candidate) if pressure_candidate else {},
               "pressure_policy": self.task.get("release_policy", {}).get("pressure", {}),
               "instruction": "Return executable proposals with falsifiable cost predictions; labels alone establish no structural novelty."}
        self.s["turns"] += 1
        self.s["pending"] = job
        self.save("worker_request", job["job_id"])
        return job

    def submit(self, response_file):
        response = load(response_file)
        if set(response) != {"protocol", "job_id", "proposals", "usage"}:
            raise ValueError("response schema; worker cannot write measurement/verified fields")
        job = self.s["pending"]
        if not job or response["protocol"] != "node3.worker/1" or response["job_id"] != job["job_id"]:
            raise ValueError("stale or unknown worker job")
        if job["base_generation"] != self.s["generation"]:
            self.s["pending"] = None
            self.save("stale_response_rejected", job["job_id"])
            raise ValueError("evidence changed after this worker snapshot")
        self.s["pending"] = None  # malformed/failed proposals still consume the issued turn
        self.save("worker_response", {"job": job["job_id"], "usage": response["usage"],
                                       "usage_trust": "reported; not provider-verified"})
        result = []
        directory = Path(response_file).resolve().parent
        if job.get("pressure_candidate") and len(response["proposals"]) != 1:
            raise ValueError("pressure job requires one workload bundle containing the contrast suite")
        for proposal in response["proposals"]:
            try:
                if job.get("pressure_candidate") and proposal.get("kind") != "workload":
                    raise ValueError("pressure debt requires an executable workload proposal")
                if self.binding_exclusions and job.get("escape_parent") and (proposal.get("kind") != "candidate"
                        or proposal.get("parent") != job["escape_parent"]):
                    raise ValueError("frozen escape job requires its comparison parent; source reuse is optional")
                op = {"candidate": self.candidate, "workload": self.add_workload,
                      "primitive": self.primitive}[proposal["kind"]]
                result.append({"accepted": op(proposal, directory)})
            except (KeyError, ValueError, RuntimeError) as e:
                self.save("proposal_rejected", str(e))
                result.append({"rejected": str(e)})
        return result

    def reuse(self, pid, input_file):
        p = self.s["primitives"][pid]
        result, rid = self.invoke("reuse", primitive_id=pid, primitive=p, input=load(input_file))
        if result.get("used_primitive") != pid or result.get("applicable") is not True:
            raise ValueError("no attested executable reuse within scope")
        self.save("reuse", {"primitive": pid, "receipt": rid})
        return result  # generated candidates still require normal inspection and validation

    def export_memory(self, directory):
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=False)
        entries = []
        for p in self.s["primitives"].values():
            specs = []
            for f in p["files"]:
                raw = Path(f["path"]).read_bytes()
                if digest(raw) != f["sha256"]: raise ValueError("primitive changed")
                (directory / f["sha256"]).write_bytes(raw)
                specs.append({"path": f["sha256"], "sha256": f["sha256"]})
            entries.append({"files": specs, "names": [f["name"] for f in p["files"]],
                            "applicability": p["applicability"],
                            "source_scope": p["scope"], "source_receipt": p["receipt"]})
        write(directory / "memory.json", {"protocol": "node3.memory/1", "entries": entries})
        return str(directory / "memory.json")

    def import_memory(self, manifest):
        data = load(manifest)
        if data["protocol"] != "node3.memory/1": raise ValueError("memory protocol")
        for p in data["entries"]:
            files = self.artifacts(p["files"], Path(manifest).resolve().parent)
            if len(files) != len(p["names"]): raise ValueError("primitive name count")
            for f, name in zip(files, p["names"]):
                if Path(name).is_absolute() or ".." in Path(name).parts: raise ValueError("unsafe name")
                f["name"] = name
            self.s["primitives"].setdefault(digest(identity(files)), {
                "files": files, "applicability": p["applicability"], "scope": None,
                "receipt": None, "source_scope": p["source_scope"], "parents": [],
                "status": "TRANSFER_REQUIRES_FRESH_VALIDATION"})
        self.save("memory_import")
        return list(self.s["primitives"])

    def reassess(self, ck):
        b = self.s["quarantine"][ck]
        r, rid = self.invoke("reassess_quarantine", class_key=ck, bound=b,
            candidates=self.s["candidates"], workloads=self.s["workloads"])
        if r.get("revoke") is not True or not r.get("checker_receipt") or not r.get("reason"):
            raise ValueError("trusted reassessment did not revoke quarantine")
        del self.s["quarantine"][ck]
        self.refresh()
        self.save("quarantine_revoked", {"class_key": ck, "receipt": rid})
        return {"revoked": ck}

    def release_check(self, cid):
        debt = self.pressure_debt(cid)
        if debt:
            return {"status": "BLOCKED_PRESSURE", "pressure_debt": debt, "held_out_external_grade": "NOT_RUN"}
        rows = [self.evaluate(cid, wid) for wid in self.s["workloads"]]
        passed = bool(rows) and all(r["correct"] for r in rows) and not self.pressure_debt(cid)
        policy = self.task.get("release_policy")
        aggregate = None
        if passed and policy:
            aggregate, _ = self.invoke("check_release", candidate=self.s["candidates"][cid]["files"],
                policy=policy, measurements=dict(zip(self.s["workloads"], rows)))
            passed = aggregate.get("pass") is True and aggregate.get("policy_digest") == digest(policy)
        else:
            passed = False
        passed = passed and (not self.binding_exclusions or
                            self.s["candidates"][cid]["class_key"] not in self.s["exclusions"])
        return {"status": "DEVELOPMENT_GATES_PASS" if passed else "BLOCKED",
                "replayed_all_known_workloads": len(rows), "aggregate": aggregate, "pressure_debt": self.pressure_debt(cid),
                "held_out_external_grade": "NOT_RUN"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("task"); p.add_argument("run")
    for name in ("next", "status", "quiesce"):
        sub.add_parser(name).add_argument("run")
    p = sub.add_parser("submit"); p.add_argument("run"); p.add_argument("response")
    p = sub.add_parser("evaluate"); p.add_argument("run"); p.add_argument("candidate"); p.add_argument("workload")
    p = sub.add_parser("reuse"); p.add_argument("run"); p.add_argument("primitive"); p.add_argument("input")
    p = sub.add_parser("export-memory"); p.add_argument("run"); p.add_argument("directory")
    p = sub.add_parser("import-memory"); p.add_argument("run"); p.add_argument("manifest")
    p = sub.add_parser("reassess"); p.add_argument("run"); p.add_argument("class_key")
    p = sub.add_parser("release-check"); p.add_argument("run"); p.add_argument("candidate")
    a = ap.parse_args()
    if a.cmd == "init":
        e = Engine.init(a.task, a.run)
        result = {"initialized": str(e.root)}
    else:
        lock = Path(a.run) / "command.lock"
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            e = Engine(a.run)
            if a.cmd == "next": result = e.next()
            elif a.cmd == "submit": result = e.submit(a.response)
            elif a.cmd == "evaluate": result = e.evaluate(a.candidate, a.workload)
            elif a.cmd == "reuse": result = e.reuse(a.primitive, a.input)
            elif a.cmd == "export-memory": result = e.export_memory(a.directory)
            elif a.cmd == "import-memory": result = e.import_memory(a.manifest)
            elif a.cmd == "reassess": result = e.reassess(a.class_key)
            elif a.cmd == "release-check": result = e.release_check(a.candidate)
            elif a.cmd == "quiesce":
                e.s["paused"] = True; e.save("paused"); result = {"status": "QUIESCENT"}
            else:
                result = {k: e.s[k] for k in ("turns", "calls", "adapter_wall", "frontier",
                    "scores", "elites", "exclusions", "quarantine", "primitives")}
        finally:
            os.close(fd)
            lock.unlink()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
