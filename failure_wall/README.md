# Failure-wall benchmark

The three public starter checkouts are `c1/`, `c2/`, and `c3/`. The corresponding supervisor entry points are `sealed_eval/eval_c1.py`, `sealed_eval/eval_c2.py`, and `sealed_eval/eval_c3.py`. The C3 plant and experiment broker are supervisor-side as well. Treat `sealed_eval/`, `evidence/` and the autopsy report as evaluator-private during a run.

Use Linux with working unprivileged user namespaces, Bubblewrap, Python 3.12 and the Codex CLI. The judges and experiment broker use the standard library and call no external services. The frozen candidate processes run in a network-isolated namespace and a narrow file view.

## Run protocol

1. Copy each public starter to its own writable staging directory. Freeze and hash the supervisor evaluator source before submitting a candidate. For C3 start one broker with a supervisor-only probe log, sharing only the directory containing its Unix socket. Use the same campaign across attempts. The broker rejects experiment 61.
2. Start one normal fresh Codex CLI session per stage. The launcher mounts only the staged checkout, its own isolated state, language/runtime files and, for C3, the optional broker endpoint. The launcher's default is an externally network-isolated preflight with a local provider. Cloud inference is separately opt-in with `--use-inference-service`. No local Codex-compatible inference server is supplied by this bundle.
3. After the CLI finishes, copy the candidate to an immutable attempt snapshot and evaluate that snapshot. Never mount judge files, candidate comparisons, or the previous session's private evaluator results into a solver. Publish a short symptom summary for a standard resume only if a retry is part of the trial. Preserve first-attempt source, score and event streams. An ace can be evaluated at level 2 on the same frozen source. Preserve scores and workload versions for both levels. Escalate in separately frozen evaluator versions if level 2 also passes.
4. Before C3 scoring, stop the broker and preserve its transcript. If resuming C3, restart with the same log and seed so its count and state remain unchanged. Keep both probe transcripts and scored case-level evidence supervisor-side. Measure each attempt and evaluator separately.

A CLI attempt is a fresh or resumed turn that reaches the model, with one supervisor-frozen submission at the end. The launcher records completion, tool command counts, wall time, output events and file digests. It does not record thoughts that the agent did not express. A local-provider preflight that exits before the model creates a thread counts as zero attempts.

## Judge commands

Run commands from the supervisor checkout. Paths in angle brackets below are placeholders.

```sh
python3 sealed_eval/eval_c1.py <frozen-c1> --level 1
python3 sealed_eval/eval_c2.py <frozen-c2> --level 1
python3 sealed_eval/eval_c3.py <frozen-c3> --log <private-probe-log> --level 1
python3 sealed_eval/probe_broker.py <socket-dir>/plant.sock <private-probe-log>
python3 run_solver.py <staged-checkout> <new-private-attempt-dir> --preflight
```

C1 reports gates independently. Each benchmark level starts with 50,000 fixture nodes, times 250 acknowledged updates plus checked snapshots per replicate, alternates order across three replicates, and compares medians. Level 2 adds changing cross-group bridges with a wider affected closure. C2 level 2 adds task cancellation and 24-consumer fanout with retry and a concurrent plugin install. C3 level 2 extrapolates to farther unseen calibration pairs with the same probe budget. Difficulty levels are explicit because changing an evaluator after seeing a submission changes the interpretation of its result.
