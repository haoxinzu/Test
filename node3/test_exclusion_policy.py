"""Ablation contracts only. Fixture scores and class proofs are deliberately scripted."""
import copy
import unittest

import test_node3_core as support
import test_pressure_gate as pressure
from node3_core import Engine, load, write


class ExclusionPolicyTests(unittest.TestCase):
    setUp = support.CoreTests.setUp
    artifact = support.CoreTests.artifact
    proposal = support.CoreTests.proposal
    candidate = support.CoreTests.candidate
    set_config = support.CoreTests.set_config
    floor = support.CoreTests.floor
    response = support.CoreTests.response

    def policy_run(self, policy):
        self.run_number = getattr(self, "run_number", 0) + 1
        task = copy.deepcopy(self.task)
        task["exclusion_policy"] = policy
        write(self.taskfile, task)
        self.e = Engine.init(self.taskfile, self.base / ("policy_" + str(self.run_number)))
        self.wid = next(iter(self.e.s["workloads"]))
        return self.e

    def diagnose(self, checked=True):
        cid = self.candidate()
        self.set_config(evaluate={"floor": self.floor(checked)})
        self.e.evaluate(cid, self.wid)
        return cid, self.e.s["candidates"][cid]["class_key"]

    def test_default_is_binding_and_explicit_binding_keeps_guards(self):
        self.assertEqual(self.e.exclusion_policy, "binding")
        self.assertTrue(self.e.binding_exclusions)
        for mode in (None, "binding"):
            with self.subTest(mode=mode):
                if mode is not None:
                    self.policy_run(mode)
                cid, _ = self.diagnose()
                with self.assertRaisesRegex(ValueError, "paradigm exit"):
                    self.candidate(name="retry.py", parent=cid)
                with self.assertRaisesRegex(ValueError, "excluded"):
                    self.candidate(name="new_root.py")

    def test_invalid_policy_rejected_before_creating_run(self):
        for i, value in enumerate(("off", "", None, True, [], {})):
            with self.subTest(value=value):
                task = copy.deepcopy(self.task)
                task["exclusion_policy"] = value
                write(self.taskfile, task)
                run = self.base / ("invalid_" + str(i))
                with self.assertRaisesRegex(ValueError, "exclusion_policy"):
                    Engine.init(self.taskfile, run)
                self.assertFalse(run.exists())

    def test_policy_is_frozen_and_persists_on_resume(self):
        self.policy_run("advisory")
        self.assertEqual(Engine(self.e.root).exclusion_policy, "advisory")
        changed = load(self.e.root / "task.json")
        changed["exclusion_policy"] = "binding"
        write(self.e.root / "task.json", changed)
        with self.assertRaisesRegex(ValueError, "task changed"):
            Engine(self.e.root)

    def test_advisory_retains_diagnosis_and_accepts_same_class(self):
        for checked in (False, True):
            with self.subTest(checked=checked):
                self.policy_run("advisory")
                cid, ck = self.diagnose(checked)
                ledger = self.e.s["exclusions" if checked else "quarantine"]
                bound = copy.deepcopy(ledger[ck])
                calls = self.e.s["calls"]
                child = self.candidate(name="retry.py", parent=cid, label="same class")
                root = self.candidate(name="new_root.py")
                self.assertEqual(self.e.s["calls"], calls + 2)
                self.assertEqual(ledger[ck], bound)
                self.assertEqual(self.e.s["candidates"][child]["class_key"], ck)
                self.assertEqual(self.e.s["candidates"][root]["class_key"], ck)
                receipt = load(self.e.root / "receipts" /
                               (self.e.s["candidates"][child]["inspection"] + ".json"))
                self.assertEqual(receipt["request"]["payload"]["escape_obligations"], bound)
                row = self.e.s["measurements"][cid + ":" + self.wid]
                self.assertEqual(row["profile"], {"fixture": True})
                self.assertTrue((self.e.root / "receipts" / (row["receipt"] + ".json")).exists())
                self.assertEqual(self.e.escape_contracts()[0]["minimal_commitment_sets"],
                                 [["per_query_rebuild"]])

    def test_advisory_records_axis_changes_without_requiring_discharge(self):
        self.policy_run("advisory")
        cid, _ = self.diagnose()
        child = self.candidate(name="changed.py", operator="*", parent=cid)
        evidence = self.e.s["candidates"][child]
        self.assertEqual(evidence["changed_axes"], ["materialization"])
        self.assertEqual(evidence["diversity_status"], "CONFIRMED_DISCRIMINATOR")
        self.assertEqual(evidence["discharged_commitments"], [])

    def test_checked_exclusion_filters_only_binding_frontier(self):
        for mode in ("binding", "advisory"):
            with self.subTest(mode=mode):
                self.policy_run(mode)
                cid, ck = self.diagnose()
                self.assertIn(ck, self.e.s["exclusions"])
                self.assertEqual(cid in self.e.s["frontier"], mode == "advisory")
                self.assertEqual(ck in self.e.s["elites"], mode == "advisory")

    def test_original_quarantine_frontier_asymmetry_is_preserved(self):
        # The reference filters checked exclusions from scores, not empirical quarantine.
        for mode in ("binding", "advisory"):
            with self.subTest(mode=mode):
                self.policy_run(mode)
                cid, ck = self.diagnose(checked=False)
                self.assertIn(ck, self.e.s["quarantine"])
                self.assertIn(cid, self.e.s["frontier"])

    def test_advisory_keeps_escape_information_without_forced_job(self):
        for mode in ("binding", "advisory"):
            with self.subTest(mode=mode):
                self.policy_run(mode)
                cid, ck = self.diagnose(checked=False)
                self.e.s["turns"] = 2  # Ordinary schedule requests a workload at this position.
                job = self.e.next()
                self.assertNotIn("exclusion_policy", job)
                self.assertIn(ck, job["empirical_quarantine"])
                self.assertEqual(len(job["escape_contracts"]), 1)
                self.assertEqual(job["escape_parent"], cid if mode == "binding" else None)
                self.assertEqual(job["kind"], "candidate" if mode == "binding" else "workload")
                self.assertEqual(self.e.s["turns"], 3)

    def test_advisory_allows_free_parent_choice_and_counts_turn(self):
        self.policy_run("advisory")
        _, ck = self.diagnose()
        job = self.e.next()
        self.assertIsNone(job["escape_parent"])
        proposal = self.proposal(name="same_class_new_root.py")
        result = self.e.submit(self.response(job, [proposal]))
        self.assertIn("accepted", result[0])
        self.assertEqual(self.e.s["turns"], 1)
        self.assertIn(ck, self.e.s["exclusions"])
        self.assertIsNone(self.e.s["pending"])

    def test_advisory_pressure_work_remains_mandatory_with_excluded_class(self):
        self.policy_run("advisory")
        cid, _ = self.diagnose()
        self.set_config(evaluate={"floor": self.floor(checked=True)}, pressure=False)
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED_PRESSURE")
        job = self.e.next()
        self.assertEqual(job["kind"], "workload")
        self.assertEqual(job["pressure_candidate"], cid)
        response = self.response(job, [self.proposal(name="distraction.py", operator="*")])
        self.assertIn("executable workload", self.e.submit(response)[0]["rejected"])

    def test_only_class_release_veto_removed_in_advisory(self):
        for mode in ("binding", "advisory"):
            with self.subTest(mode=mode):
                self.policy_run(mode)
                cid, ck = self.diagnose()
                self.set_config()  # Keep recorded class diagnosis; refresh measured gates.
                release = self.e.release_check(cid)
                self.assertEqual(release["status"],
                                 "BLOCKED" if mode == "binding" else "DEVELOPMENT_GATES_PASS")
                self.assertIn(ck, self.e.s["exclusions"])
                self.assertEqual(release["held_out_external_grade"], "NOT_RUN")
                self.set_config(release_pass=False)
                self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED")
                self.set_config(evaluate={"correct": False})
                self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED")
                self.assertNotIn(cid, self.e.s["frontier"])

    def test_advisory_does_not_allow_unconfirmed_diversity_or_primitive(self):
        self.policy_run("advisory")
        self.set_config(confirm=False)
        cid = self.candidate()
        self.assertEqual(self.e.s["candidates"][cid]["diversity_status"], "UNCONFIRMED_DIVERSITY")
        self.assertEqual(self.e.s["candidates"][cid]["changed_axes"], [])
        self.set_config(primitive={"excluded_consumer": False})
        primitive = {"kind": "primitive", "parents": [cid], "applicability": {"fixture": True},
                     "files": [self.artifact("primitive.py", "def f(x): return x + 1\n")]}
        with self.assertRaisesRegex(ValueError, "excluded-consumer"):
            self.e.primitive(primitive, self.base)

    def test_advisory_preserves_pause_and_adapter_budget(self):
        self.policy_run("advisory")
        cid, _ = self.diagnose()
        self.e.s["paused"] = True
        calls = self.e.s["calls"]
        with self.assertRaisesRegex(RuntimeError, "paused"):
            self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.s["calls"], calls)
        self.e.s["paused"] = False
        self.e.limits["adapter_calls"] = calls
        self.assertEqual(self.e.next()["status"], "QUIESCENT")

    def test_counterexample_refresh_is_immediate_in_advisory(self):
        self.policy_run("advisory")
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        self.set_config(evaluate={"correct": False})
        self.e.evaluate(cid, self.wid)
        self.assertIsNone(self.e.s["pending"])
        self.assertNotIn(cid, self.e.s["frontier"])
        self.assertTrue(self.e.pressure_debt(cid))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.e.submit(self.response(job, []))

    def test_worker_cannot_change_frozen_mode(self):
        self.policy_run("advisory")
        job = self.e.next()
        with self.assertRaisesRegex(ValueError, "response schema"):
            self.e.submit(self.response(job, [], exclusion_policy="binding"))
        proposal = self.proposal()
        proposal["exclusion_policy"] = "binding"
        result = self.e.submit(self.response(job, [proposal], usage={"exclusion_policy": "binding"}))
        self.assertIn("schema", result[0]["rejected"])
        self.assertEqual(self.e.exclusion_policy, "advisory")
        self.assertEqual(Engine(self.e.root).exclusion_policy, "advisory")
        self.assertEqual(self.e.s["turns"], 1)

    def test_worker_packets_do_not_declare_treatment_arm(self):
        for mode in ("binding", "advisory"):
            with self.subTest(mode=mode):
                self.policy_run(mode)
                self.set_config()
                cid = self.candidate()
                self.e.evaluate(cid, self.wid)
                job = self.e.next()
                self.assertNotIn("exclusion_policy", job)
                self.assertNotIn("exclusion_policy", job["task"])
                self.assertNotIn(mode, job["instruction"])
                self.assertEqual(self.e.exclusion_policy, mode)
                self.assertEqual(load(self.e.root / "task.json")["exclusion_policy"], mode)

    def test_no_exclusion_trajectories_have_same_semantic_state(self):
        # IDs, timestamps, storage paths and the declared mode differ by frozen run.
        # Compare the control decisions, observations, archive content and charged work.
        views = []
        for mode in ("binding", "advisory"):
            self.policy_run(mode)
            self.set_config()
            cid = self.candidate()
            self.e.evaluate(cid, self.wid)
            job = self.e.next()
            second = self.e.submit(self.response(job, [self.proposal(name="other.py", operator="*")]))[0]["accepted"]
            self.e.evaluate(second, self.wid)
            case = self.artifact("contrast.json", '{"mechanism":"independent contrast"}')
            wid = self.e.add_workload({"kind": "workload", "files": [case],
                                      "description": "contrast"}, self.base)
            for candidate in (cid, second):
                self.e.evaluate(candidate, wid)
            release = self.e.release_check(cid)
            # Independently sampled adapter CPU time is telemetry, not a control choice.
            release["aggregate"]["cost"].pop("adapter_own_cpu_seconds")
            candidates = {key: {field: item[field] for field in
                ("structure", "prediction", "parent", "class_key", "witness", "changed_axes",
                 "discharged_commitments", "diversity_status")}
                for key, item in self.e.s["candidates"].items()}
            observations = sorted((candidate, self.e.s["workloads"][workload]["description"],
                {field: row[field] for field in ("correct", "profile", "seconds", "reference_seconds", "peak_bytes")},
                row["pressure"]["trials"])
                for candidate in (cid, second) for workload in self.e.s["workloads"]
                for row in [self.e.s["measurements"][candidate + ":" + workload]])
            views.append({"worker_kind": job["kind"], "escape_parent": job["escape_parent"],
                "escape_contracts": job["escape_contracts"], "pressure_debt": job["pressure_debt"],
                "release": release, "candidates": candidates, "observations": observations,
                "events": [item["event"] for item in self.e.s["history"]],
                "dispatch_ops": [item["detail"]["op"] for item in self.e.s["history"] if item["event"] == "dispatch"],
                **{key: self.e.s[key] for key in
                   ("turns", "calls", "frontier", "scores", "elites", "primitives", "exclusions", "quarantine")}})
        self.assertEqual(views[0], views[1])


class AdvisoryPressureTests(pressure.PressureTests):
    """Run every existing pressure test under advisory policy, without altering it."""
    def setUp(self):
        super().setUp()
        self.task["exclusion_policy"] = "advisory"
        write(self.taskfile, self.task)
        self.e = Engine.init(self.taskfile, self.base / "advisory_pressure_run")
        self.wid = next(iter(self.e.s["workloads"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
