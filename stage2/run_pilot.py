"""Astropy Stage 2 host-side source handoff. Workers never own validation state."""

import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

from adapters.astropy_generic_adapter import checked_indices
from node3.node3_core import AXES, Engine, write


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree_hash(root):
    entries = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            entries.append([path.relative_to(root).as_posix(), "link", os.readlink(path)])
        elif path.is_file():
            entries.append([path.relative_to(root).as_posix(), path.stat().st_mode & 0o777, sha(path)])
    return hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()


def local_git(directory, source, starting):
    index = directory / "evaluator.git"

    def git(*args, input_bytes=None):
        argv = ["git", f"--git-dir={index}", f"--work-tree={source}",
                "-c", "core.hooksPath=/dev/null", "-c", "user.name=Stage 2",
                "-c", "user.email=stage2@localhost", *args]
        lock = index / "index.lock"
        staging = args == ("add", "-A") and not lock.exists()
        try:
            return subprocess.run(argv, cwd=source, input=input_bytes, timeout=20,
                                  check=True, stdout=subprocess.PIPE).stdout
        except (TimeoutError, subprocess.TimeoutExpired):
            # This private index has one writer. subprocess.run has reaped
            # the interrupted Git child, so its lock cannot block cleanup.
            if staging:
                lock.unlink(missing_ok=True)
            raise

    git("init", "--quiet")
    git("apply", "-R", "-", input_bytes=starting.read_bytes())
    git("add", "-A")
    git("commit", "--quiet", "-m", "Original frozen public tree")
    git("apply", "-", input_bytes=starting.read_bytes())
    git("add", "-A")
    if git("diff", "--cached", "--no-ext-diff", "--binary", "HEAD") != starting.read_bytes():
        raise RuntimeError("starting diff does not match the frozen checkpoint")
    return git


def pinned(path):
    return [{"path": path.name, "sha256": sha(path)}]


def candidate_proposal(path, parent, prediction):
    axis = prediction.get("witness", {}).get("axis")
    structure = {key: "Undeclared" for key in AXES}
    if axis in structure:
        structure[axis] = prediction.get("hypothesis", "")[:240] or "Undeclared"
    return {"kind": "candidate", "files": pinned(path), "structure": structure,
            "prediction": prediction, "parent": parent}


def visible(value):
    if isinstance(value, list):
        return [visible(item) for item in value]
    if isinstance(value, dict):
        return {key: visible(item) for key, item in value.items()
                if key not in {"path", "exclusion_policy"}}
    return value


def eligible(engine):
    blocked = set(engine.s["exclusions"]) | set(engine.s["quarantine"])
    return sorted(
        (candidate for candidate in engine.s["scores"]
         if not engine.pressure_debt(candidate)
         and (not engine.binding_exclusions
              or engine.s["candidates"][candidate]["class_key"] not in blocked)),
        key=lambda cid: -engine.s["scores"][cid]["worst_speedup"],
    )


def interval(values):
    mean = statistics.mean(values)
    half = 2.4469118487916806 * statistics.stdev(values) / (len(values) ** 0.5)
    return {"mean": mean, "median": statistics.median(values), "ci95": [mean - half, mean + half]}


# Leave enough of the same host allowance for inspection and a public suite.
VALIDATION_RESERVE = 45.0


class Deadline(TimeoutError):
    pass


def working_diff(git):
    git("add", "-A")
    return git("diff", "--cached", "--no-ext-diff", "--binary", "HEAD")


def submit(engine, directory, job, action, usage, case_count):
    """Close exactly one issued job. Source has already been durably captured."""
    proposals, feedback = [], []
    if job["kind"] == "workload":
        try:
            indices = checked_indices(action["contrast_indices"], case_count)
        except ValueError as error:
            feedback.append({"rejected": str(error), "kind": "workload"})
        else:
            if action["propose"]:
                artifact = directory / "workload.json"
                write(artifact, {"indices": indices})
                proposals.append({"kind": "workload", "description": "Worker-selected public contrasts",
                                  "files": pinned(artifact)})
    elif job["kind"] == "primitive":
        # The Astropy contract supports observations, no executable primitive format.
        feedback.append({"kind": "primitive", "observation": action["hypothesis"]})
        if action["propose"]:
            feedback.append({"rejected": "executable primitive unavailable", "kind": "primitive"})

    response = directory / (job["job_id"] + ".json")
    write(response, {"protocol": job["protocol"], "job_id": job["job_id"],
                     "proposals": proposals, "usage": usage})
    try:
        feedback.extend(engine.submit(response))
    except ValueError as error:
        # A pressure job with no valid bundle is rejected after consuming its turn.
        if not job.get("pressure_candidate") or proposals or engine.s["pending"] is not None:
            raise
        feedback.append({"rejected": str(error), "kind": "workload"})
    return feedback


class Handoff:
    """Only the selected batch member crosses the expensive adapter boundary."""

    def __init__(self, directory, starting, deadline, *, clock=time.monotonic):
        self.root = directory / "handoff"
        self.root.mkdir()
        self.deadline = deadline
        self.clock = clock
        self.start = hashlib.sha256(starting).hexdigest()
        self.selected = self.start
        self.records = {}
        self.pending = []

    def remaining(self):
        return self.deadline - self.clock()

    def synthesis_seconds(self):
        return max(0.0, self.remaining() - VALIDATION_RESERVE)

    def save(self):
        write(self.root / "state.json", {"selected": self.selected, "records": self.records,
                                         "deadline_monotonic": self.deadline})

    def path(self, key):
        return self.root / key / "candidate.diff"

    def capture(self, git, job, action, parent):
        patch = working_diff(git)
        key = hashlib.sha256(patch).hexdigest()
        if key == self.start or key in self.records:
            return key
        path = self.path(key)
        # The work alarm can interrupt a capture. A cleanup retry must be
        # able to finish the same immutable snapshot without a partial diff.
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(patch)
        tmp.replace(path)
        prediction = {"hypothesis": action.get("hypothesis", "")[:2500] or
                      "Check candidate correctness and public workload cost",
                      "witness": {k: action.get(k) for k in ("axis", "module", "attribute", "min_calls")}}
        self.records[key] = {"status": "PENDING_UNVERIFIED", "eligible": False,
                             "job": job.get("job_id"), "kind": job.get("kind", "vanilla"),
                             "propose": action.get("propose"), "prediction": prediction,
                             "parent": job.get("escape_parent") or parent}
        self.pending.append(key)
        self.save()
        return key

    def after_turn(self, git, job, action, parent, entry, engine, proposal, usage, case_count):
        entry["source_sha256"] = self.capture(git, job, action, parent)
        if engine:
            entry["controller_feedback"] = submit(engine, proposal, job, action, usage, case_count)

    def validate(self, validator, *, final=False):
        # Coalesce rapid edits. Keep superseded snapshots for audit, never replay
        # the same bytes, and leave a lone edit queued until the next batch/final.
        if not self.pending or (not final and self.synthesis_seconds() >= 2 and len(self.pending) < 2):
            return None
        if self.remaining() < 2:
            self.close()
            return "PENDING_BUDGET_LIMITED"
        key = self.pending.pop()
        for old in self.pending:
            self.records[old]["status"] = "PENDING_SUPERSEDED"
        self.pending.clear()
        row = self.records[key]
        try:
            path = self.path(key)
            if sha(path) != key:
                raise ValueError("captured diff changed")
            promote = validator(path, row)
            if self.remaining() <= 0:
                raise Deadline()
        except (TimeoutError, subprocess.TimeoutExpired) as error:
            row.update(status="VALIDATION_TIMEOUT", error=str(error))
        except (KeyError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
            row.update(status="VALIDATION_FAILED", error=str(error))
        else:
            row.update(status="VALIDATED", eligible=True)
            if promote:
                self.selected = key
        finally:
            self.save()
        return row["status"]

    def reconcile(self, engine):
        """Apply invalidations, including changed active coverage, even on failure."""
        ranked = eligible(engine)
        for row in self.records.values():
            row["eligible"] = row["status"] == "VALIDATED" and row.get("candidate_id") in ranked
        for cid in ranked:
            key = engine.s["candidates"][cid]["files"][0]["sha256"]
            # Never recover a late/failed row from the controller's score table.
            if key == self.start or self.records[key]["eligible"]:
                self.selected = key
                return cid
        self.selected = self.start
        return None

    def close(self, disposition="PENDING_BUDGET_LIMITED"):
        for key in self.pending:
            self.records[key]["status"] = disposition
        self.pending.clear()
        self.save()


def cover_active(engine, cid):
    """Fill only missing active rows, including a newly accepted workload."""
    for wid, workload in engine.s["workloads"].items():
        if not workload["active"]:
            continue
        item = engine.s["measurements"].get(cid + ":" + wid)
        if item is None:
            item = engine.evaluate(cid, wid)
        if not item["correct"]:
            return False
    return True


def validate_node(engine, path, row):
    """Admit one immutable artifact, respecting its original lineage and all active gates."""
    proposal = candidate_proposal(path, row["parent"], row["prediction"])
    try:
        cid = engine.candidate(proposal, path.parent)
        row["candidate_id"] = cid
        if not cover_active(engine, cid):
            raise ValueError("public validation failed")
    except RuntimeError as error:
        # Engine wraps subprocess timeouts in an ordinary adapter failure.
        if str(error).startswith("adapter failed; receipt "):
            rid = str(error).split()[-1]
            receipt = json.loads((engine.root / "receipts" / (rid + ".json")).read_bytes())
            if receipt.get("error") == "timeout" or "TimeoutError:" in receipt.get("stderr", ""):
                raise Deadline(str(error)) from error
        raise
    ranked = eligible(engine)
    if cid not in ranked:
        raise ValueError("incomplete coverage or controller veto")
    return ranked[0] == cid
