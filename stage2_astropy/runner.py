"""Seal and run the matched Astropy continuations and serial final grader."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pstats
import resource
import signal
import subprocess
import sys
import time
import uuid

from stage2 import run_pilot as common
from adapters.astropy_generic_adapter import paired_metrics

# Import the sealed host runtime, never the original experiment driver.
REPO = Path(__file__).resolve().parents[1]
sys.path.append(str(Path(os.environ.get("NODE3_TRIAL_ROOT", REPO.parent)).resolve()))
from . import runtime as env
from stage1.vanilla_session import ACTION_SCHEMA, codex_runner, model_action


NODE_SCHEMA = {
    "type": "object",
    "properties": ACTION_SCHEMA["properties"] | {
        "propose": {"type": "boolean"}, "hypothesis": {"type": "string"},
        "axis": {"type": "string"}, "module": {"type": "string"},
        "attribute": {"type": "string"}, "min_calls": {"type": "integer"},
        "contrast_indices": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["finished", "command", "propose", "hypothesis", "axis", "module",
                 "attribute", "min_calls", "contrast_indices"],
    "additionalProperties": False,
}


ROOT, STAGE, CHECKPOINT, PUBLIC, START = env.ROOT, env.STAGE, env.CHECKPOINT, env.PUBLIC, env.START
CFG = env.read(env.POLICY)
OUTPUT = REPO / "astropy_relative_runs"
CONTROL = OUTPUT / "control"
EVIDENCE = STAGE / "control"
SEAL = CONTROL / "seal.json"
ADAPTER = REPO / "adapters/astropy_generic_adapter.py"
RESULTS = OUTPUT / "results"
CORE = REPO / "node3/node3_core.py"
# The manifest pins the speedup required from the starting checkpoint.
TARGET_SPEEDUP = env.read(CHECKPOINT / "checkpoint.json")["ratio_to_target"]
CASE_COUNT = len(env.read(PUBLIC / "pressure_cases.json"))


def log(event, **values):
    line = json.dumps({"event": event, **values}, sort_keys=True, allow_nan=False)
    with (OUTPUT / "results.jsonl").open("a") as stream:
        stream.write(line + "\n")
    print(line, flush=True)


def manifest():
    if env.sha(CORE) != "58a4218d042a95c317bada0e340e29bc65334b1817476a3e4369eff15b609336":
        raise ValueError("pinned controller checksum changed")
    if env.run(["git", "-C", str(REPO), "show", CFG["controller_commit"] + ":node3/node3_core.py"]).stdout != CORE.read_bytes():
        raise ValueError("pinned controller commit changed")
    for item, sha in CFG["public_asset_sha256"].items():
        if env.sha(PUBLIC / item) != sha:
            raise ValueError(f"public evidence changed: {item}")
    contents = CHECKPOINT / "checkpoint_manifest.json"
    if env.sha(contents) != CFG["checkpoint_manifest_sha256"] or env.sha(START) != CFG["starting_diff_sha256"]:
        raise ValueError("frozen checkpoint checksum changed")
    expected = env.read(contents)
    actual = {p.relative_to(CHECKPOINT).as_posix() for p in CHECKPOINT.rglob("*") if p.is_file() or p.is_symlink()}
    if actual != set(expected) | {contents.name}:
        raise ValueError("checkpoint file set changed")
    for item, identity in expected.items():
        path = CHECKPOINT / item
        if "link" in identity:
            if not path.is_symlink() or os.readlink(path) != identity["link"]:
                raise ValueError(f"checkpoint link changed: {item}")
        elif path.is_symlink() or env.sha(path) != identity["sha256"] or path.stat().st_mode & 0o777 != identity["mode"]:
            raise ValueError(f"checkpoint file changed: {item}")
    smoke = env.read(EVIDENCE / "runtime_verification.json")
    if (smoke["tests"] != 153 or TARGET_SPEEDUP <= 1 or smoke["reference_unit"] != "10 calls"
            or not smoke["exact_source_reconstruction_verified"] or smoke["pressure_attestations"] != 4):
        raise ValueError("invalid checkpoint runtime or speedup contract")
    files = [ADAPTER, env.POLICY, CORE, Path(__file__), STAGE / "runtime.py", ROOT / "stage2/runtime.py",
             Path(common.__file__), ROOT / "stage1/vanilla_session.py",
             EVIDENCE / "public_oracle.json", EVIDENCE / "runtime_verification.json"]
    return {"target_speedup": TARGET_SPEEDUP,
            "files": {str(p.resolve()): env.sha(p) for p in files},
            "trees": {str(p.relative_to(ROOT)): common.tree_hash(p) for p in (
                PUBLIC, STAGE / "tools", env.BASE, STAGE / "seed/native", STAGE / "seed/wheels")}}


def prompt():
    stats = pstats.Stats(str(PUBLIC / "profiler/candidate.prof"))
    top = sorted(stats.stats.items(), key=lambda pair: -pair[1][3])[:12]
    profile = [[Path(file).name, name, nc, tt, ct] for (file, _, name), (_, nc, tt, ct, _) in top]
    return (
        "Continue optimizing the frozen working copy at /testbed and preserve its public behavior. "
        f"The objective is at least {TARGET_SPEEDUP:.15g}x speedup over the paired starting checkpoint. "
        "Historical absolute timings in the transcript are for context only. "
        "The public workload defines the number of calls per unit. Development timing and the final "
        "grader measure fresh fork-isolated calls. Use python /pilot/probe.py bench, profile, suite, "
        "or test in the offline container. The worker can freely inspect or edit its source. "
        "The original workload, diff, profiles, transcript and public test IDs are in /common. "
        "Return one shell command per action. Set finished=true with an empty command to stop. "
        "The ceiling is 8 model calls and 180 wall seconds.\n"
        f"Public workload:\n{(PUBLIC / 'workload.py').read_text()}\n"
        f"Exact starting diff:\n{START.read_text()}\n"
        f"Frozen profiler fields [file, function, calls, self seconds, cumulative seconds]: {json.dumps(profile)}\n"
        f"Verbatim checkpoint transcript:\n{(PUBLIC / 'transcript.json').read_text()}\n"
    )


def engine_start(directory, namespace, mode, deadline):
    proposal = directory / "proposal"
    proposal.mkdir()
    workload = proposal / "workload.json"
    env.write(workload, {"indices": list(range(CASE_COUNT))})
    initial = proposal / "candidate.diff"
    initial.write_bytes(START.read_bytes())
    settings = proposal / "operator.json"
    env.write(settings, {"exclusion_policy": mode, "adapter_argv": [sys.executable, str(ADAPTER), str(ROOT)],
                         "adapter_files": [{"path": path, "sha256": digest}
                                           for path, digest in env.read(SEAL)["files"].items()],
                         "runtime_namespace": namespace, "work_deadline_monotonic": deadline,
                         "target_speedup": TARGET_SPEEDUP, "limits": {"worker_turns": CFG["model_calls"],
                             "wall_seconds": max(1, deadline - time.monotonic()), "adapter_timeout": 90},
                         "public_contract": {"task": CFG["instance_id"], "target_speedup": TARGET_SPEEDUP},
                         "release_policy": {"pressure": CFG["pressure"]},
                         "initial_workloads": [{"kind": "workload", "description": "Frozen public contrasts",
                                                "files": common.pinned(workload)}]})
    engine = common.Engine.init(settings, directory / "controller")
    cid = engine.candidate(common.candidate_proposal(initial, None, {
        "hypothesis": "The frozen checkpoint carries no controller class declaration",
    }), proposal)
    return engine, proposal, cid


def cpu_children():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


@contextmanager
def alarm(deadline):
    def expired(_signum, _frame):
        raise common.Deadline("common worker deadline")

    before = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, max(0.01, deadline - time.monotonic()))
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


@contextmanager
def paused(namespace):
    env.run(["docker", "pause", namespace], timeout=2)
    try:
        yield
    finally:
        env.run(["docker", "unpause", namespace], timeout=2, check=False)


def validate_vanilla(directory, namespace, handoff, path, row):
    """Use the public adapter without issuing Node jobs or applying class policy."""
    workspace = directory / "controller"
    workspace.mkdir(exist_ok=True)
    env.write(workspace / "task.json", {"runtime_namespace": namespace,
                                        "work_deadline_monotonic": handoff.deadline, "target_speedup": TARGET_SPEEDUP})
    suite = workspace / "workload.json"
    env.write(suite, {"indices": list(range(CASE_COUNT))})

    def files(item):
        return [{"path": str(item), "name": item.name, "sha256": env.sha(item)}]

    nonce = uuid.uuid4().hex
    req = {"protocol": "node3.adapter/1", "op": "evaluate", "nonce": nonce,
           "payload": {"candidate": files(path), "workload": files(suite), "prediction": {},
                       "class_key": "unconfirmed", "pressure_policy": CFG["pressure"]}}
    answer = env.run([sys.executable, str(ADAPTER), str(ROOT)], cwd=workspace,
                     input_bytes=json.dumps(req).encode(), timeout=handoff.remaining())
    receipt = json.loads(answer.stdout)
    env.write(path.parent / "evaluation.json", receipt)
    if (receipt["protocol"] != req["protocol"] or receipt["nonce"] != nonce
            or receipt["result"]["correct"] is not True):
        raise ValueError("public validation failed")
    return True


def timeout_status(phase, now, work_deadline, wall_deadline):
    if now >= wall_deadline:
        return "WALL_CAP"
    if now >= work_deadline:
        return "WORK_DEADLINE"
    return {"model": "SYNTHESIS_TIMEOUT", "command": "COMMAND_TIMEOUT"}.get(phase, "TURN_TIMEOUT")


def trial(run_id, request):
    directory = RESULTS / run_id
    directory.mkdir()
    source = env.checkout(directory / "runtime", starting_tree=CHECKPOINT / "source")
    git = common.local_git(directory, source, START)
    exclude = directory / "evaluator.git/info/exclude"
    with exclude.open("a") as stream:
        for path in env.native_paths():
            stream.write(f"/{path.as_posix()}\n")
    mode = {"A": "advisory", "B": "binding"}.get(run_id[0])
    schema = directory / "action_schema.json"
    env.write(schema, NODE_SCHEMA if mode else ACTION_SCHEMA)
    runner = codex_runner(schema)
    namespace = "a2-" + uuid.uuid4().hex[:12]
    history, usage, effects = [], [], []
    selected = START.read_bytes()
    controller, proposal, parent, calls = None, None, None, 0
    status = "CALL_CAP"
    error = None
    with env.container(namespace, source, namespace=namespace) as live:
        began, initial_cpu = time.monotonic(), cpu_children()
        wall_deadline = began + CFG["wall_seconds"]
        work_deadline = wall_deadline - CFG["cleanup_reserve_seconds"]
        phase = "setup"
        entry = None
        handoff = common.Handoff(directory, selected, work_deadline, clock=time.monotonic)

        def validate(path, row):
            if controller:
                return common.validate_node(controller, path, row)
            return validate_vanilla(directory, namespace, handoff, path, row)

        try:
            with alarm(work_deadline):
                if mode:
                    controller, proposal, parent = engine_start(directory, namespace, mode, work_deadline)
                for iteration in range(1, CFG["model_calls"] + 1):
                    if handoff.synthesis_seconds() < 2:
                        status = "VALIDATION_RESERVE"
                        break
                    entry = None
                    phase = "job"
                    job = {}
                    if controller:
                        with paused(namespace):
                            job = controller.next()
                            parent = handoff.reconcile(controller) or parent
                        if "status" in job:
                            status = job["status"]
                            break
                        if job.get("escape_parent"):
                            effects.append("escape job issued")
                    message = request + "\nContinuation transcript:\n" + json.dumps(history)
                    if job:
                        message += ("\nTrusted controller request:\n" + json.dumps(common.visible(job)) +
                                    "\nCandidate hypotheses may nominate a module and a dotted attribute, an axis, "
                                    "and a minimum call count. Empty strings and zero indicate no witness. "
                                    "For workload proposals set propose=true and select public contrast indices. "
                                    "Primitive jobs may be used for observation.")
                    remaining = handoff.synthesis_seconds()
                    if remaining < 2:
                        status = "VALIDATION_RESERVE"
                        break
                    calls += 1
                    entry = {"iteration": iteration}
                    history.append(entry)
                    action = {}
                    phase = "model"
                    try:
                        action, tokens = model_action(runner, message, directory, iteration, remaining - 0.5)
                    except subprocess.TimeoutExpired:
                        status = timeout_status(phase, time.monotonic(), work_deadline, wall_deadline)
                        entry.update(timeout=status, timeout_phase=phase)
                        # No response to submit. Still record the tree and use
                        # the validation reserve for edits from prior turns.
                        phase = "capture"
                        with paused(namespace):
                            entry["source_sha256"] = handoff.capture(git, job, action, parent)
                        break
                    usage.append(tokens)
                    entry["command"] = action["command"]
                    remaining = handoff.synthesis_seconds()
                    if action["command"] and remaining > 1.4:
                        phase = "command"
                        output = live.command(action["command"], remaining - 0.8)
                        (directory / f"tool-{iteration:02d}.log").write_bytes(output.stdout)
                        entry.update(code=output.returncode, output=output.stdout[-10000:].decode(errors="replace"))
                        if output.returncode == 124:
                            # GNU timeout inside the worker container.
                            raise subprocess.TimeoutExpired("worker command", remaining - 0.8)
                    phase = "pause"
                    with paused(namespace):
                        phase = "capture"
                        handoff.after_turn(git, job, action, parent, entry, controller, proposal, tokens, CASE_COUNT)
                        phase = "validation"
                        # Flush before Engine.next fills in changed workload coverage.
                        new_workload = any("accepted" in feedback for feedback in entry.get("controller_feedback", []))
                        if new_workload:
                            # Preserve a comparable incumbent before challenging it.
                            common.cover_active(controller, parent)
                        final = action["finished"] or iteration == CFG["model_calls"] or new_workload
                        disposition = handoff.validate(validate, final=final)
                        if disposition:
                            entry["validation"] = disposition
                            if disposition != "VALIDATED":
                                # Don't let Engine.next retry an incomplete evaluation.
                                status = disposition
                                break
                    if action["finished"]:
                        status = "SUBMITTED"
                        break
                if handoff.pending:
                    phase = "validation"
                    with paused(namespace):
                        disposition = handoff.validate(validate, final=True)
                        if entry is not None:
                            entry["validation"] = disposition
                        if status != "SYNTHESIS_TIMEOUT":
                            status = disposition
        except (TimeoutError, subprocess.TimeoutExpired):
            status = timeout_status(phase, time.monotonic(), work_deadline, wall_deadline)
            if entry is not None:
                entry.update(timeout=status, timeout_phase=phase)
        except RuntimeError as exc:
            error, status = str(exc), "BLOCKED"
        finally:
            # Outside the work alarm. If pause, the command, or Git timed
            # out, freeze the worker before taking the missing snapshot.
            try:
                try:
                    ids = env.stop_work(namespace, wall_deadline)
                except (TimeoutError, subprocess.TimeoutExpired):
                    # A delayed Docker pause may already have taken effect.
                    # Re-list the namespace and retry before reading the tree.
                    ids = env.stop_work(namespace, wall_deadline)
            finally:
                if entry is not None and "source_sha256" not in entry:
                    entry["source_sha256"] = handoff.capture(git, job, action, parent)
                    entry["capture_during_cleanup"] = True
            if controller:
                handoff.reconcile(controller)
                for row in handoff.records.values():
                    rejection = row.get("error", "")
                    if any(term in rejection for term in ("class excluded", "escape", "paradigm exit")):
                        effects.append(rejection)
                scores = controller.s["scores"]
                if controller.binding_exclusions and controller.s["quarantine"] and scores:
                    best = max(scores, key=lambda cid: scores[cid]["worst_speedup"])
                    if best not in common.eligible(controller):
                        effects.append("quarantine changed artifact selection")
            if status in ("COMMAND_TIMEOUT", "TURN_TIMEOUT", "SYNTHESIS_TIMEOUT"):
                handoff.close("PENDING_" + status)
            else:
                handoff.close()
            if handoff.selected != handoff.start:
                selected = handoff.path(handoff.selected).read_bytes()
                if hashlib.sha256(selected).hexdigest() != handoff.selected:
                    raise ValueError("selected artifact changed")
            elapsed = time.monotonic() - began
            active_cpu = sum(env.frozen_cpu(cid) for cid in ids)
            for cid in ids:
                env.run(["docker", "rm", "-f", cid], timeout=8, check=False)

        adapter_meter = directory / "controller/adapter_cpu_seconds"
        adapter_cpu = float(adapter_meter.read_text()) if adapter_meter.exists() else 0
        state = controller.s if controller else {}
        result = {"run_id": run_id, "arm": run_id[0], "status": status, "model_calls": calls,
                  "wall_s": elapsed, "cpu_s": cpu_children() - initial_cpu + active_cpu + adapter_cpu,
                  "tokens": {key: sum(row.get(key, 0) for row in usage) for key in
                             ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens")},
                  "exclusions_activated": bool(state.get("exclusions") or state.get("quarantine")),
                  "enforcement_changed_search": bool(effects), "enforcement_evidence": effects,
                  "development_release": "NOT_ATTEMPTED", "retained_checkpoint": selected == START.read_bytes()}
    final = directory / "final.diff"
    final.write_bytes(selected)
    result["final_diff_sha256"] = env.sha(final)
    env.write(directory / "usage.json", result)
    env.write(directory / "transcript.json", history)
    if error:
        log("BLOCKED", run_id=run_id, error=error)
        raise RuntimeError(error)
    return result


def signature(profile):
    return {(path, name): calls for path, name, calls, _, _ in profile["profile"]
            if path.startswith(("astropy/", "numpy/")) or (path == "~" and ("numpy" in name or "ndarray" in name))}


def grade(run_id, checkpoint, starting_profile):
    directory = RESULTS / run_id
    prior = env.read(directory / "usage.json")
    patch = (directory / "final.diff").read_bytes()
    grading = directory / "grading"
    source = grading / "source" if grading.exists() else env.checkout(grading, patch=patch)
    env.restore_tests(source)
    schedule = CFG["final_timing"]
    bench = f"bench --samples {schedule['samples_per_block']} --score-last {schedule['score_last']} --seed {schedule['seed']}"
    with env.container("a2-grade-" + run_id.lower(), source) as live:
        if env.rebuild_required(patch):
            env.native_build(live, 240, grading / "native-build.log")
        correctness = grading / "correctness.json"
        test = env.read(correctness) if correctness.exists() else live.probe("test", seconds=120, log=grading / "tests.log")
        env.write(correctness, test)
        timing_path = grading / "timing.json"
        pairs = env.read(timing_path) if timing_path.exists() else []
        for i in range(len(pairs), schedule["warmup_pairs"] + schedule["measured_pairs"]):
            order = [(checkpoint, "checkpoint"), (live, "candidate")]
            if i % 2:
                order.reverse()
            pair = {"index": i + 1, "warmup": i < schedule["warmup_pairs"], "order": [label for _, label in order]}
            for current, label in order:
                try:
                    pair[label] = current.probe(bench, seconds=140, log=grading / f"pair-{i+1:02d}-{label}.log")["mean"]
                except RuntimeError as error:
                    if label != "candidate" or test["passed"] == 153:
                        raise
                    result = prior | {"tests_passed": test["passed"], "test_exit_code": test["exit_code"],
                                      "final_mean_ms": None, "final_median_ms": None, "final_ci95_ms": None,
                                      "meets_target": False, "structural_commitment_changed": None,
                                      "workload_error": str(error)}
                    env.write(directory / "grade.json", result)
                    return result
            pair.update(paired_metrics(pair["candidate"], pair["checkpoint"], TARGET_SPEEDUP))
            pairs.append(pair)
            env.write(timing_path, pairs)
            log("TIMING_PAIR", run_id=run_id, index=i + 1, warmup=pair["warmup"])
        candidate_profile = live.probe("profile", seconds=25, log=grading / "profile.log")
    measured = pairs[schedule["warmup_pairs"]:]
    stats = common.interval([p["candidate"] * 1000 for p in measured])
    paired = common.interval([(p["candidate"] - p["checkpoint"]) * 1000 for p in measured])
    checkpoint_mean = common.interval([p["checkpoint"] * 1000 for p in measured])["mean"]
    comparison = paired_metrics(stats["mean"] / 1000, checkpoint_mean / 1000, TARGET_SPEEDUP)
    result = prior | {"tests_passed": test["passed"], "test_exit_code": test["exit_code"],
                      "final_mean_ms": stats["mean"], "final_median_ms": stats["median"],
                      "final_ci95_ms": stats["ci95"], "paired_delta_ms": paired,
                      "checkpoint_mean_ms": checkpoint_mean, "speedup": comparison["speedup"],
                      "target_speedup": TARGET_SPEEDUP,
                      "meets_target": test == {"passed": 153, "required": 153, "exit_code": 0}
                                      and comparison["meets_target"],
                      "structural_commitment_changed": signature(candidate_profile) != starting_profile}
    env.write(directory / "grade.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("seal", "run", "grade"))
    args = parser.parse_args()
    os.umask(0o077)
    CONTROL.mkdir(parents=True, exist_ok=True)
    with (CONTROL / "workflow.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        frozen = manifest()
        if args.stage == "seal":
            if RESULTS.exists() or SEAL.exists():
                raise RuntimeError("experiment is already sealed or started")
            env.write(SEAL, frozen)
            print("Adapter SHA-256", env.sha(ADAPTER))
            print("Policy SHA-256", env.sha(env.POLICY))
            print("Seal SHA-256", env.sha(SEAL))
            return
        if frozen != env.read(SEAL):
            raise RuntimeError("experiment inputs differ from the prelaunch seal")
        if args.stage == "run":
            RESULTS.mkdir()
            message = prompt()
            for run_id in CFG["run_order"]:
                log("STARTED", run_id=run_id)
                log("FROZEN", **trial(run_id, message))
            return
        for run_id in CFG["run_order"]:
            directory = RESULTS / run_id
            usage = env.read(directory / "usage.json")
            if env.sha(directory / "final.diff") != usage["final_diff_sha256"] or usage["status"] == "BLOCKED":
                raise ValueError(f"invalid frozen artifact for {run_id}")
        anchor = CONTROL / "grading_checkpoint"
        source = env.checkout(anchor, patch=START.read_bytes()) if not anchor.exists() else anchor / "source"
        with env.container("a2-grade-checkpoint", source) as checkpoint:
            profile = signature(checkpoint.probe("profile", seconds=30))
            for run_id in CFG["run_order"]:
                if not (RESULTS / run_id / "grade.json").exists():
                    log("GRADED", **grade(run_id, checkpoint, profile))


if __name__ == "__main__":
    main()
