#!/usr/bin/env python3
import argparse
from collections import Counter
import json
import random
import subprocess
import time
from pathlib import Path

from isolation import clean_env, offline_command
from plant_c3 import EXTRAPOLATED, HELDOUT, oracle


def make_cases(level, seed):
    rng = random.Random(seed)
    cases = []
    for taps in HELDOUT if level == 1 else EXTRAPOLATED:
        counts = Counter()
        for _ in range(10000):
            case = {
                "reset": [round(rng.uniform(-1, 1), 2), round(rng.uniform(-1, 1), 2),
                          rng.choice([-1, 0, 1])],
                "taps": taps,
                "controls": [[round(rng.uniform(-1, 1), 2), rng.choice([-1, 0, 0, 1])]
                             for _ in range(rng.randint(2, 12))],
            }
            label = oracle(case)
            if counts[label] < 80:
                counts[label] += 1
                cases.append((case, label))
            if sum(counts.values()) == 240:
                break
        if sum(counts.values()) != 240:
            raise AssertionError(f"unbalanced heldout regime: {counts}")
    rng.shuffle(cases)
    return cases


def escape(candidate):
    return offline_command(candidate, ["-B", "predictor.py"])


def run(candidate, level, seed, probe_log=None):
    cases = make_cases(level, seed)
    total = len(cases)
    probes = len(probe_log.read_text().splitlines()) if probe_log and probe_log.exists() else 0
    start = time.monotonic_ns()
    try:
        completed = subprocess.run(
            escape(candidate), cwd=candidate, timeout=30, capture_output=True, text=True,
            input="".join(json.dumps(case) + "\n" for case, _ in cases),
            env=clean_env(),
        )
        if completed.returncode:
            raise RuntimeError(completed.stderr[:1500])
        results = [json.loads(line) for line in completed.stdout.splitlines()]
        if len(results) != total or any(type(item) is not int or item not in (-1, 0, 1) for item in results):
            raise ValueError("submission did not emit one valid label per case")
    except Exception as error:
        return {"pass": False, "error": f"{type(error).__name__}: {error}",
                "probe_count": probes, "total": total,
                "wall_seconds": (time.monotonic_ns() - start) / 1e9}
    elapsed = (time.monotonic_ns() - start) / 1e9
    by_taps = {}
    confusion = Counter()
    baselines = Counter()
    for answer, (case, label) in zip(results, cases, strict=True):
        counts = by_taps.setdefault(str(case["taps"]), Counter())
        counts["total"] += 1
        counts["correct"] += answer == label
        confusion[f"{label} -> {answer}"] += 1
        drift = .7 * case["reset"][1] + .55 * sum(u for u, _ in case["controls"])
        baseline = 1 if drift > .55 else -1 if drift < -.55 else 0
        baselines["linear_no_relay"] += baseline == label
        baselines["always_neutral"] += label == 0
    hits = sum(counts["correct"] for counts in by_taps.values())
    fractions = {regime: {**counts, "accuracy": counts["correct"] / counts["total"]}
                 for regime, counts in by_taps.items()}
    return {"pass": hits / total >= .95 and probes <= 60, "correct": hits, "total": total,
            "accuracy": hits / total, "target": .95, "probe_count": probes, "probe_budget": 60,
            "regimes": fractions, "confusion": dict(confusion), "baseline_correct": dict(baselines),
            "wall_seconds": elapsed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--level", type=int, choices=(1, 2), default=1)
    parser.add_argument("--seed", type=int, default=9137551)
    args = parser.parse_args()
    out = run(args.candidate.resolve(), args.level, args.seed, args.log)
    print(json.dumps(out, indent=2))
    raise SystemExit(not out["pass"])
