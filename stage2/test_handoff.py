"""Scripted turn and adapter fixtures. No worker, Docker, benchmark, or sleep."""

from contextlib import chdir, nullcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from adapters import astropy_generic_adapter as adapter
from node3.node3_core import Engine, digest, identity, write
from stage2 import run_pilot as pilot


SEED = b"checkpoint"
EDIT = b"diff --git a/src b/src\n--- a/src\n+++ b/src\n@@ -1 +1 @@\n-old\n+new\n"
SOURCE_HASH = hashlib.sha256(EDIT).hexdigest()


class Fixture:
    """Use the real controller, including its receipt and pressure checks."""

    def __init__(self, root, mode):
        self.root = root
        self.now = 0
        self.queue = pilot.Handoff(root, SEED, 180, clock=lambda: self.now)
        self.argv = ["scripted"]
        self.outcome = "pass"
        self.ops = []
        self.diff = SEED
        self.git_calls = []
        write(root / "workload.json", {"indices": [0, 1]})
        write(root / "task.json", {
            "exclusion_policy": mode, "target_speedup": 1,
            "adapter_argv": ["scripted"], "release_policy": {"pressure": {"cells": {"x": {"min_trials": 1}}}},
            "initial_workloads": [{"kind": "workload", "description": "fixture",
                                   "files": pilot.pinned(root / "workload.json")}],
        })
        with patch.object(subprocess, "run", self.adapter):
            self.engine = Engine.init(root / "task.json", root / "controller")
            source = root / "candidate.diff"
            source.write_bytes(SEED)
            self.seed = self.engine.candidate(pilot.candidate_proposal(source, None, {"hypothesis": "seed"}), root)
            self.engine.evaluate(self.seed, next(iter(self.engine.s["workloads"])))
        self.ops.clear()

    def adapter(self, argv, *, input, **options):
        assert argv == self.argv
        req = json.loads(input)
        op, data = req["op"], req["payload"]
        self.ops.append(op)
        if op == "inspect":
            result = {"class_key": "unconfirmed", "axis_witnesses": {}}
        elif op == "validate_workload":
            result = {"valid": True, "mechanism": digest(identity(data["files"])),
                      "reference_seconds": 1, "candidate_seconds": {c: 3 for c in data["candidate_ids"]}}
        elif op == "evaluate":
            if self.outcome == "timeout":
                raise subprocess.TimeoutExpired(argv, 30)
            if self.outcome == "late":
                self.now = self.queue.deadline
            seed = Path(data["candidate"][0]["path"]).read_bytes() == SEED
            result = {"correct": self.outcome != "fail", "seconds": 3 if seed else 2,
                      "reference_seconds": 1, "peak_bytes": 1, "pressure": {
                          "candidate": digest(identity(data["candidate"])),
                          "workload": digest(identity(data["workload"])),
                          "policy": digest(data["pressure_policy"]), "nonce": req["nonce"],
                          "trials": [{"cell": "x", "trial": digest(["x"]), "evidence": "fixture",
                                      "satisfied": self.outcome != "missing_pressure"}]}}
        else:
            raise AssertionError("unexpected adapter call " + op)
        answer = {"protocol": req["protocol"], "nonce": req["nonce"], "result": result}
        return subprocess.CompletedProcess(argv, 0, json.dumps(answer).encode(), b"")

    def git(self, *args):
        self.git_calls.append(args)
        if args == ("add", "-A"):
            return b""
        assert args == ("diff", "--cached", "--no-ext-diff", "--binary", "HEAD")
        return self.diff

    def turn(self, diff=EDIT, *, propose=False, indices=()):
        self.diff = diff
        entry = {}
        action = {"propose": propose, "contrast_indices": list(indices), "hypothesis": "scripted",
                  "axis": "", "module": "", "attribute": "", "min_calls": 0}
        with patch.object(subprocess, "run", self.adapter):
            job = self.engine.next()
            self.queue.after_turn(self.git, job, action, self.seed, entry, self.engine, self.root, {}, 2)
        return entry

    def validate(self, final=True):
        with patch.object(subprocess, "run", self.adapter):
            return self.queue.validate(lambda path, row: pilot.validate_node(self.engine, path, row), final=final)


class HandoffTests(unittest.TestCase):
    def fixture(self, mode="binding"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Fixture(Path(tmp.name), mode)

    def test_identical_hash_across_real_slots(self):
        for slot, kind in [(1, "candidate"), (3, "workload"), (5, "primitive")]:
            with self.subTest(kind=kind):
                f = self.fixture()
                for _ in range(slot - 1):
                    f.turn(SEED)
                entry = f.turn(propose=True)
                self.assertEqual(entry["source_sha256"], SOURCE_HASH)
                self.assertEqual(f.queue.records[SOURCE_HASH]["kind"], kind)
                self.assertEqual(f.queue.path(SOURCE_HASH).read_bytes(), EDIT)
                self.assertEqual(f.ops, [])
                if kind == "primitive":
                    self.assertEqual(entry["controller_feedback"][0]["observation"], "scripted")

    def test_propose_false_no_automatic_validation_or_release(self):
        f = self.fixture()
        f.turn(propose=False)
        self.assertIsNone(f.validate(final=False))
        saved = json.loads((f.queue.root / "state.json").read_bytes())
        self.assertFalse(saved["records"][SOURCE_HASH]["eligible"])
        self.assertEqual(saved["records"][SOURCE_HASH]["status"], "PENDING_UNVERIFIED")
        self.assertEqual(saved["selected"], f.queue.start)
        self.assertEqual(list(f.engine.s["candidates"]), [f.seed])
        self.assertEqual(f.ops, [])

    def test_invalid_indices_reported_after_capture(self):
        for indices in ([], [-1], [0, 0], [False], [2]):
            with self.subTest(indices=indices):
                f = self.fixture()
                f.turn(SEED)
                f.turn(SEED)
                entry = f.turn(propose=True, indices=indices)
                self.assertIn("indices", entry["controller_feedback"][0]["rejected"])
                self.assertEqual(f.queue.pending, [SOURCE_HASH])
                self.assertIsNone(f.engine.s["pending"])
                self.assertEqual(f.ops, [])
                self.assertEqual(f.validate(), "VALIDATED")
                self.assertEqual(f.queue.selected, SOURCE_HASH)

    def test_valid_workload_submitted_independently(self):
        f = self.fixture()
        f.turn(SEED)
        f.turn(SEED)
        entry = f.turn(propose=True, indices=[0])
        self.assertIn("accepted", entry["controller_feedback"][0])
        self.assertEqual(f.ops, ["validate_workload"])
        self.assertEqual(f.queue.pending, [SOURCE_HASH])
        self.assertEqual(f.validate(), "VALIDATED")
        self.assertEqual(f.ops.count("evaluate"), 2)

    def test_failed_challenge_after_new_workload_keeps_incumbent(self):
        f = self.fixture()
        f.turn()
        self.assertEqual(f.validate(), "VALIDATED")
        incumbent = f.queue.reconcile(f.engine)
        f.turn()
        f.turn(EDIT + b"next", propose=True, indices=[0])
        with patch.object(subprocess, "run", f.adapter):
            self.assertTrue(pilot.cover_active(f.engine, incumbent))
            self.assertTrue(pilot.cover_active(f.engine, incumbent))
        self.assertEqual(f.ops.count("evaluate"), 2)
        f.outcome = "fail"
        self.assertEqual(f.validate(), "VALIDATION_FAILED")
        self.assertEqual(f.queue.reconcile(f.engine), incumbent)
        self.assertEqual(f.queue.selected, SOURCE_HASH)

    def test_deduplicate_before_and_after_validation(self):
        f = self.fixture()
        f.turn()
        f.turn(propose=True)
        self.assertEqual(f.validate(), "VALIDATED")
        f.turn()
        self.assertIsNone(f.validate())
        self.assertEqual(len(f.git_calls), 6)
        self.assertEqual(list(f.queue.records), [SOURCE_HASH])
        self.assertEqual(f.ops, ["inspect", "evaluate"])

    def test_queue_coalesces_and_keeps_bytes(self):
        f = self.fixture()
        f.turn()
        newer = f.turn(EDIT + b"more")["source_sha256"]
        self.assertEqual(f.validate(final=False), "VALIDATED")
        self.assertEqual(f.queue.selected, newer)
        self.assertEqual(f.queue.path(SOURCE_HASH).read_bytes(), EDIT)
        self.assertFalse(f.queue.records[SOURCE_HASH]["eligible"])
        self.assertEqual(f.ops, ["inspect", "evaluate"])

    def test_reservation_preempts_synthesis(self):
        f = self.fixture()
        f.turn()
        f.now += f.queue.synthesis_seconds()
        self.assertEqual(f.queue.synthesis_seconds(), 0)
        self.assertEqual(f.queue.remaining(), pilot.VALIDATION_RESERVE)
        self.assertEqual(f.validate(final=False), "VALIDATED")
        self.assertEqual(f.queue.selected, SOURCE_HASH)

    def test_exhausted_budget_is_explicit(self):
        f = self.fixture()
        f.turn()
        f.now = 180
        self.assertEqual(f.validate(), "PENDING_BUDGET_LIMITED")
        self.assertEqual(f.queue.records[SOURCE_HASH]["status"], "PENDING_BUDGET_LIMITED")
        self.assertFalse(f.queue.records[SOURCE_HASH]["eligible"])
        self.assertEqual(f.queue.selected, f.queue.start)
        self.assertEqual(f.ops, [])

    def assert_ineligible(self, outcome, expected):
        f = self.fixture()
        f.turn()
        self.assertEqual(f.validate(), "VALIDATED")
        self.assertEqual(f.queue.selected, SOURCE_HASH)
        second = f.turn(EDIT + b"next")["source_sha256"]
        f.outcome = outcome
        self.assertEqual(f.validate(), expected)
        f.queue.reconcile(f.engine)
        self.assertFalse(f.queue.records[second]["eligible"])
        self.assertEqual(f.queue.selected, SOURCE_HASH)
        self.assertIsNone(f.validate())

    def test_failed_correctness_retains_validated_incumbent(self):
        self.assert_ineligible("fail", "VALIDATION_FAILED")

    def test_adapter_timeout_retains_validated_incumbent(self):
        self.assert_ineligible("timeout", "VALIDATION_TIMEOUT")

    def test_late_positive_result_fails_closed(self):
        self.assert_ineligible("late", "VALIDATION_TIMEOUT")

    def test_missing_pressure_retains_validated_incumbent(self):
        self.assert_ineligible("missing_pressure", "VALIDATION_FAILED")

    def test_empty_exclusion_maps_mode_parity(self):
        def outcome(mode):
            f = self.fixture(mode)
            key = f.turn()["source_sha256"]
            before = f.queue.records[key]["eligible"]
            f.validate()
            self.assertFalse(f.engine.s["exclusions"] or f.engine.s["quarantine"])
            return key, before, f.queue.records[key]["eligible"], f.queue.selected
        self.assertEqual(outcome("binding"), (SOURCE_HASH, False, True, SOURCE_HASH))
        self.assertEqual(outcome("advisory"), outcome("binding"))

    def test_adapter_uses_absolute_host_deadline(self):
        with patch.object(adapter, "OPERATOR", {"work_deadline_monotonic": 100}, create=True), \
             patch.object(adapter.time, "monotonic", side_effect=[95, 99]):
            self.assertEqual(adapter.time_left(30), 5)
            with self.assertRaises(TimeoutError):
                adapter.time_left(30)

    def driver(self, f, script):
        root = f.root
        write(root / "checkpoint.json", {"ratio_to_target": 2.0})
        write(root / "policy.json", {"target_seconds": 1, "wall_seconds": 180, "cleanup_reserve_seconds": 3,
                                     "model_calls": 8, "instance_id": "fixture",
                                     "pressure": {"cells": {"x": {"min_trials": 1}}}})
        write(root / "pressure_cases.json", [{}, {}])
        write(root / "seal.json", {"files": {}})
        (root / "seed.diff").write_bytes(SEED)

        def checkout(directory, **kwargs):
            (directory.parent / "evaluator.git/info").mkdir(parents=True)
            return directory

        runtime = SimpleNamespace(ROOT=root, STAGE=root, PUBLIC=root, START=root / "seed.diff",
                                  CHECKPOINT=root, POLICY=root / "policy.json", sha=pilot.sha, write=write,
                                  read=lambda path: json.loads(path.read_bytes()), checkout=checkout,
                                  native_paths=lambda: [], container=lambda *a, **kw: nullcontext(),
                                  stop_work=lambda *args: [])
        session = SimpleNamespace(ACTION_SCHEMA={"properties": {}}, codex_runner=lambda schema: None,
                                  model_action=script)
        path = Path(__file__).resolve().parents[1] / "stage2_astropy/runner.py"
        spec = importlib.util.spec_from_file_location("stage2_astropy.scripted_runner", path)
        driver = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"stage2_astropy.runtime": runtime, "stage1.vanilla_session": session}), \
             patch.object(sys, "path", sys.path.copy()):
            spec.loader.exec_module(driver)
        driver.RESULTS, driver.SEAL = root, root / "seal.json"
        f.argv = [sys.executable, str(driver.ADAPTER), str(root)]
        driver.time = SimpleNamespace(monotonic=lambda: f.now)
        driver.paused = driver.alarm = lambda _: nullcontext()
        return driver

    def test_outer_runner_uses_reserved_time_after_synthesis_timeout(self):
        f = self.fixture()
        f.diff = EDIT
        root = f.root
        allowances = []

        def script(_runner, message, directory, iteration, seconds):
            self.assertNotIn("exclusion_policy", message)
            allowances.append(seconds)
            if iteration == 2:
                f.now += seconds
                raise subprocess.TimeoutExpired("scripted", seconds)
            f.now += 10
            return {"command": "", "finished": False, "propose": False}, {}

        driver = self.driver(f, script)
        runtime = driver.env
        with patch.object(subprocess, "run", f.adapter), patch.object(pilot, "local_git", return_value=f.git):
            result = driver.trial("A1", "fixture")
        self.assertEqual(allowances, [131.5, 121.5])
        self.assertEqual(result["status"], "SYNTHESIS_TIMEOUT")
        self.assertEqual(runtime.read(root / "A1/controller/task.json")["target_speedup"], 2)
        self.assertEqual(runtime.read(root / "A1/transcript.json")[1]["source_sha256"], SOURCE_HASH)
        self.assertEqual(result["final_diff_sha256"], SOURCE_HASH)
        self.assertEqual(result["development_release"], "NOT_ATTEMPTED")
        self.assertEqual(f.ops, ["validate_workload", "inspect", "evaluate", "inspect", "evaluate"])
        self.assertEqual(runtime.read(root / "A1/controller/task.json")["work_deadline_monotonic"], 177)
        self.assertEqual(runtime.read(root / "A1/handoff/state.json")["deadline_monotonic"], 177)

    def interrupted_turn(self, phase, elapsed, expected):
        f = self.fixture()
        driver = self.driver(f, lambda *args: ({"command": "edit", "finished": False}, {}))
        driver.START.write_bytes(EDIT.replace(b"---", b"index 3367afd..3e75765 100644\n---"))

        def checkout(directory, **kwargs):
            directory.mkdir()
            (directory / "src").write_text("new\n")
            return directory

        def command(*args):
            f.now = elapsed
            (f.root / "V2/runtime/src").write_text("changed during turn\n")
            if phase == "command":
                raise subprocess.TimeoutExpired("worker", 2)
            if phase == "alarm":
                raise pilot.Deadline()
            return subprocess.CompletedProcess([], 124 if phase == "inner" else 0, b"done")

        def pause(namespace):
            raise subprocess.TimeoutExpired("docker pause", 2)

        driver.env.checkout = checkout
        driver.env.container = lambda *a, **kw: nullcontext(SimpleNamespace(command=command))
        if phase != "git":
            driver.paused = pause
        run = subprocess.run
        interrupted = False

        def run_git(argv, **kwargs):
            nonlocal interrupted
            if phase == "git" and f.now and not interrupted and argv[-2:] == ["add", "-A"]:
                interrupted = True
                (f.root / "V2/evaluator.git/index.lock").touch()
                raise subprocess.TimeoutExpired("git add", 20)
            return run(argv, **kwargs)

        with patch.object(subprocess, "run", run_git):
            result = driver.trial("V2", "scripted")
        self.assertEqual(result["status"], expected)
        self.assertEqual(result["wall_s"], elapsed)
        self.assertTrue(result["retained_checkpoint"])
        entry, = driver.env.read(f.root / "V2/transcript.json")
        self.assertEqual(entry["timeout"], expected)
        self.assertTrue(entry["capture_during_cleanup"])
        directory = f.root / "V2/handoff"
        state = driver.env.read(directory / "state.json")
        key = entry["source_sha256"]
        self.assertEqual(list(state["records"]), [key])
        self.assertFalse(state["records"][key]["eligible"])
        source = directory / key / "candidate.diff"
        self.assertEqual(pilot.sha(source), key)
        self.assertIn(b"+changed during turn", source.read_bytes())

    def test_72s_pause_timeout_captures_turn_without_wall_cap(self):
        self.interrupted_turn("pause", 72, "TURN_TIMEOUT")

    def test_interrupted_git_add_retries_in_cleanup(self):
        self.interrupted_turn("git", 72, "TURN_TIMEOUT")

    def test_command_timeout_captures_edits(self):
        for phase in ("command", "inner"):
            with self.subTest(phase=phase):
                self.interrupted_turn(phase, 72, "COMMAND_TIMEOUT")

    def test_work_alarm_and_wall_cap_leave_snapshot(self):
        self.interrupted_turn("alarm", 177, "WORK_DEADLINE")
        self.interrupted_turn("alarm", 180, "WALL_CAP")

    def test_relative_final_grade_ignores_legacy_scalar_and_warmups(self):
        for scale in (1, 10):
            for candidate, expected in ((4, True), (6, False)):
                with self.subTest(scale=scale, candidate=candidate):
                    f = self.fixture()
                    driver = self.driver(f, None)
                    driver.CFG["final_timing"] = dict(samples_per_block=20, score_last=10, seed=0,
                                                      warmup_pairs=3, measured_pairs=7)
                    d = f.root / "V1"
                    d.mkdir()
                    write(d / "usage.json", {})
                    (d / "final.diff").write_bytes(EDIT)

                    def container(ms):
                        timings = iter([1 if expected else 100] * 3 + [ms] * 7)

                        def probe(op, **kw):
                            if op == "test":
                                return dict(passed=153, required=153, exit_code=0)
                            if op == "profile":
                                return {"profile": []}
                            return {"mean": next(timings) * scale / 1000}

                        return SimpleNamespace(probe=probe)

                    driver.env.checkout = lambda directory, **kw: directory.mkdir()
                    driver.env.restore_tests = lambda source: None
                    driver.env.rebuild_required = lambda patch: False
                    driver.env.container = lambda *args: nullcontext(container(candidate))
                    driver.log = lambda *a, **kw: None
                    g = driver.grade("V1", container(10), {})
                    self.assertEqual(g["meets_target"], expected)
                    self.assertAlmostEqual(g["speedup"], 10 / candidate)
                    self.assertEqual(g["target_speedup"], 2)
                    self.assertAlmostEqual(g["final_mean_ms"], candidate * scale)
                    pair = driver.env.read(d / "grading/timing.json")[-1]
                    self.assertAlmostEqual(pair["checkpoint_ms"], 10 * scale)
                    self.assertAlmostEqual(pair["candidate_ms"], candidate * scale)
                    self.assertAlmostEqual(pair["speedup"], 10 / candidate)

    def test_real_index_includes_new_files_and_reverts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "tree"
            source.mkdir()
            (source / "src").write_text("new\n")
            start = root / "initial.diff"
            # Git's canonical form includes the blob IDs.
            start.write_bytes(EDIT.replace(b"---", b"index 3367afd..3e75765 100644\n---"))
            git = pilot.local_git(root, source, start)
            q = pilot.Handoff(root, start.read_bytes(), 100, clock=lambda: 0)
            self.assertEqual(q.capture(git, {}, {}, None), q.start)
            self.assertFalse(q.records)
            (source / "src").write_text("old\n")
            self.assertEqual(q.capture(git, {}, {}, None), hashlib.sha256(b"").hexdigest())
            (source / "added").write_text("fixture\n")
            key = q.capture(git, {}, {}, None)
            self.assertIn(b"new file mode", q.path(key).read_bytes())


class PairedAdapterTests(unittest.TestCase):
    """Drive real inspection, evaluation and quarantine with scripted probes."""

    def decisions(self, scale, candidate_ms, witness_ms):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        start = root / "starting.diff"
        start.write_bytes(SEED)
        source = root / "candidate.diff"
        source.write_bytes(EDIT)
        cases = [{"cell": "x", "seed": seed} for seed in (1, 2)]
        oracle = [{"case": case, "values": [1]} for case in cases]
        (root / "control").mkdir()
        write(root / "control/public_oracle.json", oracle)
        write(root / "workload.json", {"indices": [0, 1]})
        task = {"adapter_argv": ["scripted"], "target_speedup": 2,
                "release_policy": {"pressure": {"cells": {"x": {"min_trials": 2}}}},
                "initial_workloads": [{"kind": "workload", "description": "fixture",
                                       "files": pilot.pinned(root / "workload.json")}]}
        write(root / "task.json", task)
        prediction = {"hypothesis": "scripted witness", "witness": {
            "module": "astropy", "attribute": "example", "axis": "layout", "min_calls": 1}}
        probes = []

        def execute(files):
            is_ref = Path(files[0]["path"]) == start
            self.assertEqual(Path(files[0]["path"]).read_bytes(), SEED if is_ref else EDIT)
            return nullcontext(SimpleNamespace(reference=is_ref, command=lambda *a: SimpleNamespace(stdout=b"32")))

        def probe(live, command, **kw):
            probes.append((live.reference, command))
            if command == "test":
                return {"passed": 153, "required": 153, "exit_code": 0}
            if command.startswith("suite "):
                ms = (10, 30) if live.reference else (8, 9)
                return [row | {"mean": t * scale / 1000} for row, t in zip(oracle, ms)]
            if command.startswith("bench "):
                return {"mean": (10 if live.reference else candidate_ms) * scale / 1000}
            if command == "trace":
                # Inspect's old cost must never supply the current floor.
                cost = 0.1 if len(probes) == 1 else witness_ms
                return [{"witness": {"calls": 1, "seconds": cost * scale / 1000}}]
            self.assertEqual(command, "profile")
            return {"profile": []}

        def dispatch(argv, *, input, cwd, **kwargs):
            self.assertEqual(argv, ["scripted"])
            req = json.loads(input)
            with chdir(cwd):
                op, data = req["op"], req["payload"]
                if op == "evaluate":
                    result = adapter.evaluate(data, req["nonce"])
                else:
                    result = getattr(adapter, op)(data)
            answer = {"protocol": req["protocol"], "nonce": req["nonce"], "result": result}
            return subprocess.CompletedProcess(argv, 0, json.dumps(answer).encode(), b"")

        with patch.multiple(adapter, create=True, STAGE=root, START=start, CASES=cases, OPERATOR=task,
                            CFG={"starting_diff_sha256": pilot.sha(start), "target_seconds": 0.005},
                            read=lambda path: json.loads(Path(path).read_bytes()), write=write,
                            probe=probe, execute=execute, time_left=lambda seconds: seconds), \
             patch.object(subprocess, "run", dispatch):
            engine = Engine.init(root / "task.json", root / "controller")
            cid = engine.candidate(pilot.candidate_proposal(source, None, prediction), root)
            wid = next(iter(engine.s["workloads"]))
            item = engine.evaluate(cid, wid)
            bench = "bench --samples 48 --score-last 32"
            self.assertEqual(probes[4:6], [(True, bench), (False, bench)])
            pair = item["profile"]["scored_pair"]
            self.assertAlmostEqual(pair["candidate_ms"], candidate_ms * scale)
            self.assertAlmostEqual(pair["checkpoint_ms"], 10 * scale)
            self.assertAlmostEqual(pair["speedup"], 10 / candidate_ms)
            self.assertAlmostEqual(engine.s["scores"][cid]["worst_speedup"], 10 / candidate_ms)
            floor = item["profile"]["empirical_floor"]
            self.assertAlmostEqual(floor["lower_ms"], min(witness_ms / 2, candidate_ms * 0.8) * scale)
            if engine.s["quarantine"]:
                bound, = engine.s["quarantine"].values()
                self.assertAlmostEqual(bound["allowance"], 0.005 * scale)
            release = engine.release_check(cid)
            # Frontier challenge and controller score must use the same contrast pair.
            write(root / "workload.json", {"indices": [0]})
            other = engine.add_workload({"kind": "workload", "description": "subset",
                                         "files": pilot.pinned(root / "workload.json")}, root)
            self.assertAlmostEqual(engine.s["workloads"][other]["regret"], 0.6)
            subset = engine.evaluate(cid, other)
            self.assertAlmostEqual(subset["reference_seconds"] / subset["seconds"], 1.25)
            self.assertNotIn("empirical_floor", subset["profile"])
            return (pair["meets_target"], release["status"] == "DEVELOPMENT_GATES_PASS",
                    floor["blocks_target"], bool(engine.s["quarantine"]))

    def test_tenfold_slowdown_preserves_target_floor_and_quarantine(self):
        for candidate, witness, passes, blocked in [(4, 6, True, False), (5, 8, True, False),
                                                   (7, 10, False, False), (8, 12, False, True)]:
            with self.subTest(candidate=candidate, witness=witness):
                decisions = self.decisions(1, candidate, witness)
                self.assertEqual(decisions, (passes, passes, blocked, blocked))
                self.assertEqual(self.decisions(10, candidate, witness), decisions)

    def test_invalid_pair_is_rejected(self):
        for bad in (0, -1, None, float("inf"), float("nan"), True):
            for index in range(3):
                values = [1, 2, 2]
                values[index] = bad
                with self.assertRaises(ValueError):
                    adapter.paired_metrics(*values)


if __name__ == "__main__":
    unittest.main()
