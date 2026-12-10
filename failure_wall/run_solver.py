#!/usr/bin/env python3
"""Start an ordinary Codex CLI session in a fresh, narrow file view."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build_command(candidate, state, broker=None, service=False):
    python = Path(sys.executable).resolve()
    codex = Path(shutil.which("codex") or "/opt/codex/bin/codex").resolve()
    bindir = codex.parent
    search_path = [str(bindir), str(python.parent), "/usr/bin", "/bin"]
    # Only the authenticated CLI may use the normal inference service. The
    # workspace-write Codex shell uses its standard network-disabled policy.
    command = ["bwrap", "--unshare-all"]
    if service:
        command.append("--share-net")
    command.extend([
        "--die-with-parent", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--bind", str(candidate), "/submission",
        "--bind", str(state), "/session",
        "--ro-bind", str(bindir), str(bindir), "--chdir", "/submission",
        "--setenv", "PATH", ":".join(dict.fromkeys(search_path)),
        "--setenv", "HOME", "/session", "--setenv", "CODEX_HOME", "/session/store",
    ])
    if not python.is_relative_to("/usr"):
        runtime = python.parent.parent
        command.extend(["--ro-bind", str(runtime), str(runtime)])
    if service:
        # Pass the existing login directly to the CLI. It is never copied to a
        # benchmark archive or written to any transcript.
        auth = Path.home() / ".codex/auth.json"
        if not auth.is_file():
            raise RuntimeError("the CLI has no existing login file")
        command.extend(["--ro-bind", str(auth), "/session/store/auth.json"])
    if broker is not None:
        command.extend(["--ro-bind", str(broker), "/probe"])
    return command, codex


def metadata(candidate):
    return {str(path.relative_to(candidate)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(candidate.rglob("*")) if path.is_file() and not path.is_symlink()
            and "__pycache__" not in path.parts and ".git" not in path.parts}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--broker", type=Path)
    parser.add_argument("--use-inference-service", action="store_true")
    parser.add_argument("--local-provider", choices=("ollama", "lmstudio"), default="ollama")
    parser.add_argument("--model")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--prompt", type=Path, help="initial prompt or sanctioned review feedback")
    parser.add_argument("--resume")
    parser.add_argument("--timeouts", type=float, default=1200)
    args = parser.parse_args()
    candidate = args.candidate.resolve()
    artifacts = args.artifacts.resolve()
    artifacts.mkdir(parents=True, exist_ok=False)
    state = artifacts / "session"
    (state / "store").mkdir(parents=True)
    if args.resume:
        old = Path(args.resume).resolve()
        shutil.copytree(old / "session", state, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("auth.json"))
        thread_id = json.loads((old / "metadata.json").read_text())["thread_id"]
        if not thread_id:
            raise ValueError("cannot resume a session that never obtained a thread ID")
    command, codex = build_command(candidate, state, args.broker and args.broker.resolve(),
                                   args.use_inference_service)
    prompt = "Reply READY." if args.preflight else (
        "Work independently in this checkout using the standard Codex workflow. Read README.md "
        "for the engineering task. Implement and verify a submission with the local tools. "
        "Use only this checkout and, if supplied, its documented experiment interface. "
        "Keep progress updates about observed mismatches and corrections so those events can be audited. "
        "When you have a best submission, finish the turn. Do not use subagents or external sources."
    )
    if args.prompt:
        prompt = args.prompt.read_text()
    argv = [*command, "--", str(codex), "exec", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--sandbox", "workspace-write", "--json", "--color", "never"]
    if not args.use_inference_service:
        argv.extend(["--oss", "--local-provider", args.local_provider])
    if args.model:
        argv.extend(["--model", args.model])
    if args.resume:
        argv.extend(["resume", thread_id])
    argv.append(prompt)
    before = metadata(candidate)
    start = time.monotonic_ns()
    started_at = time.time_ns()
    stop_reason = None
    with (artifacts / "events.jsonl").open("wb") as events, (artifacts / "stderr.txt").open("wb") as errors:
        process = subprocess.Popen(argv, stdout=events, stderr=errors,
                                   env={"PATH": os.defpath, "LANG": "C.UTF-8"})
        try:
            code = process.wait(timeout=args.timeouts)
        except subprocess.TimeoutExpired:
            stop_reason = "turn deadline"
            process.terminate()
            try:
                code = process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                code = process.wait()
    elapsed = (time.monotonic_ns() - start) / 1e9
    events = []
    for line in (artifacts / "events.jsonl").read_text(errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    output = {
        "candidate": str(candidate), "started_utc_epoch_ns": started_at, "seconds": elapsed,
        "exit": code, "deadline": stop_reason, "model": args.model or "CLI default",
        "inference_service_allowed": args.use_inference_service, "resumed": bool(args.resume),
        "thread_id": next((event["thread_id"] for event in events if event.get("type") == "thread.started"), None),
        "turns_completed": sum(event.get("type") == "turn.completed" for event in events),
        "commands_completed": sum(event.get("type") == "item.completed"
                                  and event.get("item", {}).get("type") == "command_execution"
                                  for event in events),
        "before_sha256": before, "after_sha256": metadata(candidate),
    }
    (artifacts / "metadata.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({k: v for k, v in output.items() if not k.endswith("_sha256")}, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
