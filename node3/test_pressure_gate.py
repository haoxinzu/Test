"""Release coverage regressions. Controlled adapter fixtures, not a performance benchmark."""
import copy
import json
from pathlib import Path
import unittest

import test_node3_core as support
from node3_core import Engine, digest, write


class PressureTests(unittest.TestCase):
    setUp = support.CoreTests.setUp
    artifact = support.CoreTests.artifact
    proposal = support.CoreTests.proposal
    candidate = support.CoreTests.candidate
    set_config = support.CoreTests.set_config
    response = support.CoreTests.response

    def new_run(self, plan, active=8):
        task = copy.deepcopy(self.task)
        if plan is None:
            task["release_policy"].pop("pressure", None)
        else:
            task["release_policy"]["pressure"] = plan
        task["limits"]["active_workloads"] = active
        write(self.taskfile, task)
        self.run_number = getattr(self, "run_number", 0) + 1
        self.e = Engine.init(self.taskfile, self.base / ("pressure_run_" + str(self.run_number)))
        self.wid = next(iter(self.e.s["workloads"]))

    def trial(self, cell, canonical="physical contrast", **kw):
        return dict(cell=cell, trial=digest(canonical), satisfied=True,
                    evidence="CONTROLLED_FIXTURE", **kw)

    def add_case(self, name, **fields):
        fields.setdefault("mechanism", name)
        f = self.artifact(name + ".json", json.dumps(fields))
        return self.e.add_workload(
            {"kind": "workload", "files": [f], "description": name}, self.base)

    def test_20_fast_anchor_without_pressure_cannot_release(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.s["scores"][cid]["worst_speedup"], 100)
        before = self.e.s["calls"]
        r = self.e.release_check(cid)
        self.assertEqual(r["status"], "BLOCKED_PRESSURE")
        self.assertEqual(r["pressure_debt"], {"scale": 1, "change": 1, "joint": 1})
        self.assertEqual(self.e.s["calls"], before)

    def test_21_complete_coverage_allows_early_release(self):
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.e.s["turns"] = 3
        self.assertEqual(self.e.pressure_debt(cid), {})
        self.assertEqual(self.e.release_check(cid)["status"], "DEVELOPMENT_GATES_PASS")
        self.assertEqual(self.e.s["turns"], 3)

    def test_22_many_scale_trials_cannot_cover_other_axes(self):
        self.set_config(pressure={"trials": [self.trial("scale", str(i)) for i in range(20)]})
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.pressure_debt(cid), {"change": 1, "joint": 1})

    def test_23_joint_case_does_not_substitute_for_independent_contrasts(self):
        self.set_config(pressure={"trials": [self.trial("joint")]})
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.pressure_debt(cid), {"scale": 1, "change": 1})

    def test_24_semantically_ineffective_pressure_does_not_count(self):
        t = self.trial("change")
        t["satisfied"] = False
        self.set_config(pressure={"trials": [t]})
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.pressure_debt(cid)["change"], 1)

    def test_25_renamed_bundles_do_not_supply_distinct_trials(self):
        plan = copy.deepcopy(support.PRESSURE_PLAN)
        for cell in plan["cells"].values():
            cell["min_trials"] = 2
        self.new_run(plan)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        alias = self.add_case("renamed", mechanism="anchor")
        self.e.evaluate(cid, alias)
        self.assertEqual(self.e.pressure_debt(cid), {"scale": 1, "change": 1, "joint": 1})
        different = self.add_case("independent", trial_basis="different physical contrast")
        self.e.evaluate(cid, different)
        self.assertEqual(self.e.pressure_debt(cid), {})

    def test_26_same_trial_id_cannot_cover_multiple_cells(self):
        self.set_config(pressure={"trials": [self.trial(k) for k in ("scale", "change", "joint")]})
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(sum(self.e.pressure_debt(cid).values()), 2)

    def test_27_candidate_changes_cannot_inherit_old_pressure(self):
        old = self.candidate()
        self.e.evaluate(old, self.wid)
        new = self.candidate(name="changed.py", operator="*")
        self.e.s["measurements"][new + ":" + self.wid] = copy.deepcopy(
            self.e.s["measurements"][old + ":" + self.wid])
        self.assertEqual(self.e.pressure_debt(new), {"scale": 1, "change": 1, "joint": 1})

    def test_28_all_identity_bindings_are_required(self):
        cid = self.candidate()
        for field in ("candidate", "policy", "workload", "nonce"):
            with self.subTest(field=field):
                self.set_config(pressure={field: "wrong-binding"})
                self.e.evaluate(cid, self.wid)
                self.assertEqual(self.e.pressure_debt(cid), {"scale": 1, "change": 1, "joint": 1})

    def test_29_replay_must_refresh_attestation_nonce(self):
        cid = self.candidate()
        row = self.e.evaluate(cid, self.wid)
        self.set_config(pressure={"nonce": row["nonce"]})
        r = self.e.release_check(cid)
        self.assertEqual(r["status"], "BLOCKED")
        self.assertTrue(r["pressure_debt"])
        ops = [x["detail"]["op"] for x in self.e.s["history"] if x["event"] == "dispatch"]
        self.assertNotIn("check_release", ops)

    def test_30_malformed_trials_and_missing_evidence_do_not_count(self):
        cid = self.candidate()
        bad = self.trial("scale")
        bad["evidence"] = ""
        bad_id = self.trial("change")
        bad_id["trial"] = "not-a-canonical-id"
        bad_bool = self.trial("joint")
        bad_bool["evidence"] = True
        self.set_config(pressure={"trials": [None, [], 4, {"cell": []}, bad, bad_id, bad_bool]})
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.pressure_debt(cid), {"scale": 1, "change": 1, "joint": 1})

    def test_31_absent_policy_fails_closed_without_burning_worker_jobs(self):
        self.new_run(None)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED_PRESSURE")
        self.assertEqual(self.e.next()["status"], "BLOCKED_CONFIG")
        self.assertEqual(self.e.s["turns"], 0)

    def test_32_invalid_minimums_fail_closed(self):
        for value in (0, -1, True, "2"):
            with self.subTest(value=value):
                plan = copy.deepcopy(support.PRESSURE_PLAN)
                plan["cells"]["scale"]["min_trials"] = value
                self.new_run(plan)
                cid = self.candidate()
                self.assertEqual(self.e.pressure_debt(cid), {"PRESSURE_POLICY_REQUIRED": 1})

    def test_33_missing_pressure_forces_workload_job_and_blocks_distraction(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        self.assertEqual(job["kind"], "workload")
        self.assertEqual(job["pressure_candidate"], cid)
        self.assertEqual(job["pressure_debt"], {"scale": 1, "change": 1, "joint": 1})
        result = self.e.submit(self.response(job, [self.proposal(name="distraction.py", operator="*")]))
        self.assertIn("executable workload", result[0]["rejected"])

    def test_34_same_mechanism_fast_probe_is_admitted_for_missing_pressure(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        wid = self.add_case("extent_probe", mechanism="anchor", seconds=.001,
                            pressure_cells=["scale"], trial_basis="new extent")
        self.assertIn(wid, self.e.s["workloads"])
        self.assertLess(self.e.s["workloads"][wid]["regret"], 0)

    def test_35_inactive_pressure_bundle_is_not_starved_by_active_cap(self):
        self.new_run(copy.deepcopy(support.PRESSURE_PLAN), active=1)
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        wid = self.add_case("pressure_bundle", trial_basis="independent suite")
        self.assertFalse(self.e.s["workloads"][wid]["active"])
        self.set_config()
        self.e.next()
        self.assertIn(cid + ":" + wid, self.e.s["measurements"])
        self.assertEqual(self.e.pressure_debt(cid), {})

    def test_36_budget_stop_does_not_discharge_pressure(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.e.limits["worker_turns"] = self.e.s["turns"]
        result = self.e.next()
        self.assertEqual(result["status"], "QUIESCENT")
        self.assertEqual(result["release_status"], "NOT_VALIDATED")
        self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED_PRESSURE")

    def test_37_failed_retry_persists_invalidation(self):
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.set_config(adapter_fail=True)
        with self.assertRaisesRegex(RuntimeError, "adapter failed"):
            self.e.evaluate(cid, self.wid)
        restored = Engine(self.e.root)
        self.assertNotIn(cid + ":" + self.wid, restored.s["measurements"])
        self.assertTrue(restored.pressure_debt(cid))
        self.assertNotIn(cid, restored.s["frontier"])

    def test_38_predispatch_failure_cannot_resurrect_old_coverage(self):
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.e.s["paused"] = True
        with self.assertRaisesRegex(RuntimeError, "paused"):
            self.e.evaluate(cid, self.wid)
        restored = Engine(self.e.root)
        self.assertTrue(restored.pressure_debt(cid))
        self.assertNotIn(cid, restored.s["frontier"])

    def test_39_incorrect_measurement_does_not_count(self):
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.set_config(evaluate={"correct": False})
        self.e.evaluate(cid, self.wid)
        self.assertTrue(self.e.pressure_debt(cid))
        self.assertEqual(self.e.release_check(cid)["status"], "BLOCKED_PRESSURE")

    def test_40_new_evidence_revokes_pending_pressure_job(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        self.e.evaluate(cid, self.wid)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.e.submit(self.response(job, []))

    def test_41_single_bundle_contract_rejects_multiple_workload_proposals(self):
        self.set_config(pressure=False)
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        job = self.e.next()
        f = self.artifact("bundle.json", '{"mechanism":"suite"}')
        proposal = {"kind": "workload", "files": [f], "description": "suite"}
        with self.assertRaisesRegex(ValueError, "one workload bundle"):
            self.e.submit(self.response(job, [proposal, proposal]))

    def test_42_coverage_does_not_require_a_slowdown_or_internal_rebuild(self):
        self.set_config(evaluate={"seconds": .0001, "profile": {"rebuild_count": 0}})
        cid = self.candidate()
        self.e.evaluate(cid, self.wid)
        self.assertEqual(self.e.pressure_debt(cid), {})
        self.assertEqual(self.e.release_check(cid)["status"], "DEVELOPMENT_GATES_PASS")


if __name__ == "__main__":
    unittest.main(verbosity=2)

