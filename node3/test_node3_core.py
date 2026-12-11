"""Protocol/invariant tests only; these are not an invention benchmark."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from node3_core import AXES, Engine, digest, identity, write

PRESSURE_PLAN = {"cells": {
    "scale": {"min_trials": 1, "predicate": "controlled fixture scaling contrast"},
    "change": {"min_trials": 1, "predicate": "controlled fixture validity contrast"},
    "joint": {"min_trials": 1, "predicate": "controlled fixture interaction"}}}


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.cfg = self.base / "fixture_state.json"
        write(self.cfg, {})
        self.adapter = Path(__file__).with_name("fixture_adapter.py").resolve()
        self.anchor = self.artifact("anchor.json", '{"mechanism":"anchor"}')
        self.task = {"adapter_argv": [sys.executable, str(self.adapter), str(self.cfg)],
            "adapter_files": [{"path": str(self.adapter), "sha256": digest(self.adapter.read_bytes())}],
            "target_speedup": 10,
            "release_policy": {"scored_strata": ["official"], "aggregation": "adapter_owned",
                               "pressure": copy.deepcopy(PRESSURE_PLAN)},
            "limits": {"adapter_calls": 100, "worker_turns": 12, "wall_seconds": 120},
            "initial_workloads": [{"kind": "workload", "files": [self.anchor], "description": "fixture"}]}
        self.taskfile = self.base / "task.json"
        write(self.taskfile, self.task)
        self.e = Engine.init(self.taskfile, self.base / "run")
        self.wid = next(iter(self.e.s["workloads"]))

    def artifact(self, name, text):
        p = self.base / name
        p.write_text(text)
        return {"path": name, "sha256": digest(p.read_bytes())}

    def proposal(self, name="a.py", operator="+", parent=None, label="declared"):
        f = self.artifact(name, "def transform(x):\n    return x " + operator + " 1\n")
        return {"kind": "candidate", "files": [f], "structure": {k: label for k in AXES},
                "prediction": {"work": "a falsifiable test-only count"}, "parent": parent}

    def candidate(self, **kw):
        return self.e.candidate(self.proposal(**kw), self.base)

    def set_config(self, **kw):
        write(self.cfg, kw)

    def floor(self, checked=False):
        return {"lower_seconds": .2, "reference_upper_seconds": 1,
            "assumptions": ["controlled fixture, not a real class theorem"],
            "kind": "checked_class" if checked else "empirical",
            "checker_receipt": "fixture certificate" if checked else None,
            "escape_clauses": [["per_root_ownership", "per_query_rebuild"], ["per_query_rebuild"]],
            "commitment_axes": {"per_root_ownership": "reuse_key", "per_query_rebuild": "amortization"}}

    def response(self, job, proposals, **extra):
        p = self.base / "response.json"
        write(p, {"protocol": "node3.worker/1", "job_id": job["job_id"],
                  "proposals": proposals, "usage": {"self_reported_tokens": 1}, **extra})
        return p

    def test_01_core_under_600_physical_lines(self):
        self.assertLess(len(Path(__file__).with_name("node3_core.py").read_text().splitlines()), 600)

    def test_02_adapter_only_measurements_and_pareto(self):
        cid = self.candidate()
        self.assertNotIn(cid, self.e.s["frontier"])
        self.e.evaluate(cid, self.wid)
        self.assertIn(cid, self.e.s["frontier"])
        self.assertEqual(self.e.s["scores"][cid]["worst_speedup"], 100)
        self.assertEqual(self.e.s["candidates"][cid]["diversity_status"], "CONFIRMED_DISCRIMINATOR")

    def test_03_forged_scores_rejected(self):
        job = self.e.next()
        response = self.response(job, [self.proposal()], score=100000)
        with self.assertRaisesRegex(ValueError, "worker cannot"):
            self.e.submit(response)
        p = self.proposal(); p["verified"] = True
        with self.assertRaisesRegex(ValueError, "no worker verdicts"):
            self.e.candidate(p, self.base)

    def test_04_hash_and_path_pinning(self):
        p = self.proposal(); p["files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash"):
            self.e.candidate(p, self.base)
        p = self.proposal(); p["files"][0]["path"] = "../outside.py"
        with self.assertRaisesRegex(ValueError, "unsafe"):
            self.e.candidate(p, self.base)
        cid = self.candidate()
        Path(self.e.s["candidates"][cid]["files"][0]["path"]).write_bytes(b"modified")
        calls = self.e.s["calls"]
        with self.assertRaisesRegex(ValueError, "pinned artifact"):
            self.e.evaluate(cid, self.wid)
        self.assertEqual(calls, self.e.s["calls"])

    def test_05_task_and_adapter_are_pinned(self):
        task = copy.deepcopy(self.task); task["adapter_argv"] = ["worker-chosen-command"]
        write(self.e.root / "task.json", task)
        with self.assertRaisesRegex(ValueError, "task changed"):
            Engine(self.e.root)
        write(self.e.root / "task.json", self.task)
        self.e.task["adapter_files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "adapter artifact"):
            self.e.invoke("inspect")

    def test_06_unconfirmed_labels_get_no_diversity_credit(self):
        self.set_config(confirm=False)
        cid = self.candidate(label="revolutionary")
        c = self.e.s["candidates"][cid]
        self.assertEqual(c["class_key"], "unconfirmed")
        self.assertEqual(c["diversity_status"], "UNCONFIRMED_DIVERSITY")
        self.assertEqual(c["changed_axes"], [])

    def test_07_empirical_quarantine_and_label_only_exit_rejected(self):
        cid = self.candidate()
        self.set_config(evaluate={"floor": self.floor()})
        self.e.evaluate(cid, self.wid)
        ck = self.e.s["candidates"][cid]["class_key"]
        self.assertIn(ck, self.e.s["quarantine"])
        self.assertNotIn(ck, self.e.s["exclusions"])
        with self.assertRaisesRegex(ValueError, "paradigm exit"):
            self.candidate(name="label.py", parent=cid, label="new labels")
        with self.assertRaisesRegex(ValueError, "quarantined"):
            self.candidate(name="bypass.py", parent=None)

    def test_08_checked_scope_is_separate_from_empirical_policy(self):
        cid = self.candidate()
        self.set_config(evaluate={"floor": self.floor(checked=True)})
        self.e.evaluate(cid, self.wid)
        ck = self.e.s["candidates"][cid]["class_key"]
        self.assertEqual(self.e.s["exclusions"][ck]["status"], "CONDITIONAL_CHECKED_CLASS_EXCLUSION")
        self.assertEqual(self.e.s["exclusions"][ck]["scope"], self.wid)

    def test_09_axis_change_does_not_discharge_causal_commitment(self):
        cid = self.candidate()
        self.set_config(evaluate={"floor": self.floor()})
        self.e.evaluate(cid, self.wid)
        with self.assertRaisesRegex(ValueError, "discharge"):
            self.candidate(name="new.py", operator="*", parent=cid)
        self.set_config(discharges=["per_query_rebuild"])
        new = self.candidate(name="actual.py", operator="*", parent=cid)
        self.assertEqual(self.e.s["candidates"][new]["discharged_commitments"], ["per_query_rebuild"])
        contract = self.e.escape_contracts()[0]
        self.assertEqual(contract["minimal_commitment_sets"], [["per_query_rebuild"]])

    def test_10_counterexample_invalidates_pending_snapshot_immediately(self):
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        self.set_config(evaluate={"correct": False})
        self.e.evaluate(cid, self.wid)
        self.assertIsNone(self.e.s["pending"])
        self.assertNotIn(cid, self.e.s["frontier"])
        with self.assertRaisesRegex(ValueError, "stale"):
            self.e.submit(self.response(job, []))

    def test_11_reloaded_worker_job_remains_valid(self):
        job = self.e.next()
        e = Engine(self.e.root)
        result = e.submit(self.response(job, [self.proposal()]))
        self.assertIn("accepted", result[0])
        self.assertEqual(e.s["turns"], 1)

    def test_12_invalid_workload_never_enters_archive(self):
        bad = self.artifact("bad.json", '{"mechanism":"illegal", "valid":false}')
        count = len(self.e.s["workloads"])
        with self.assertRaisesRegex(ValueError, "invalid workload"):
            self.e.add_workload({"kind": "workload", "files": [bad], "description": "bad"}, self.base)
        self.assertEqual(len(self.e.s["workloads"]), count)

    def test_13_new_valid_workload_invalidates_old_rankings(self):
        cid = self.candidate(); self.e.evaluate(cid, self.wid)
        bad = self.artifact("cliff.json", '{"mechanism":"new cliff", "seconds":1}')
        wid = self.e.add_workload({"kind": "workload", "files": [bad], "description": "cliff"}, self.base)
        self.assertEqual(self.e.s["frontier"], [])
        self.assertTrue(self.e.s["workloads"][wid]["active"])

    def test_14_budget_pause_and_fixed_argv(self):
        p = self.proposal(); p["argv"] = ["unapproved"]
        with self.assertRaisesRegex(ValueError, "schema"):
            self.e.candidate(p, self.base)
        self.e.s["paused"] = True
        before = self.e.s["calls"]
        with self.assertRaisesRegex(RuntimeError, "budget"):
            self.e.invoke("anything")
        self.assertEqual(before, self.e.s["calls"])
        self.e.s["paused"] = False; self.e.limits["adapter_calls"] = before
        self.assertEqual(self.e.next()["status"], "QUIESCENT")

    def test_15_primitive_gates_and_portable_executable_memory(self):
        cid = self.candidate()
        f = self.artifact("primitive.py", "def shared(x):\n    return x + 1\n")
        p = {"kind": "primitive", "files": [f], "applicability": {"domain": "fixture"}, "parents": [cid]}
        self.set_config(primitive={"excluded_consumer": False})
        with self.assertRaisesRegex(ValueError, "excluded-consumer"):
            self.e.primitive(p, self.base)
        self.set_config()
        pid = self.e.primitive(p, self.base)
        inp = self.base / "input.json"; write(inp, {"x": 2})
        self.assertEqual(self.e.reuse(pid, inp)["used_primitive"], pid)
        manifest = self.e.export_memory(self.base / "memory")
        new = Engine.init(self.taskfile, self.base / "newrun")
        imported = new.import_memory(manifest)
        self.assertIn(pid, imported)
        self.assertEqual(new.s["primitives"][pid]["status"], "TRANSFER_REQUIRES_FRESH_VALIDATION")
        self.assertIsNone(new.s["primitives"][pid]["scope"])

    def test_16_empirical_quarantine_is_revocable(self):
        cid = self.candidate(); self.set_config(evaluate={"floor": self.floor()})
        self.e.evaluate(cid, self.wid)
        ck = self.e.s["candidates"][cid]["class_key"]
        self.e.reassess(ck)
        self.assertNotIn(ck, self.e.s["quarantine"])

    def test_17_release_replays_retired_witnesses_and_uses_declared_aggregate(self):
        cid = self.candidate(); self.e.evaluate(cid, self.wid)
        tiny = self.artifact("tiny.json", '{"mechanism":"cold small", "evaluation":{"seconds":2}}')
        wid = self.e.add_workload({"kind":"workload", "files":[tiny], "description":"correctness-only"}, self.base)
        self.e.s["workloads"][wid]["active"] = False
        r = self.e.release_check(cid)
        self.assertEqual(r["replayed_all_known_workloads"], 2)
        self.assertEqual(r["status"], "DEVELOPMENT_GATES_PASS")
        self.assertEqual(r["held_out_external_grade"], "NOT_RUN")
        self.set_config(release_pass=False)
        self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED")

    def test_18_cli_smoke(self):
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("node3_core.py")),
            "status", str(self.e.root)], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(proc.stdout)["calls"], 1)
        self.assertFalse((self.e.root / "command.lock").exists())

    def test_19_escape_job_cannot_be_bypassed_by_new_root_candidate(self):
        cid = self.candidate(); self.set_config(evaluate={"floor": self.floor()})
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        self.assertEqual(job["escape_parent"], cid)
        bypass = self.proposal(name="bypass.py", operator="*", parent=None)
        result = self.e.submit(self.response(job, [bypass]))
        self.assertIn("comparison parent", result[0]["rejected"])
        self.assertEqual(len(self.e.s["candidates"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
