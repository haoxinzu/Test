# Node 3 reference core: exact executed scope

**Observed:** `node3_core.py` contains **548 physical lines**, uses only the Python standard library, and passes **19 protocol/invariant tests**. The packaged independent rerun is recorded in `verification_results.json` and `conformance_test_log.txt`. These tests use `fixture_adapter.py`, which deliberately returns controlled performance, proof-discharge, and primitive-benefit fixtures. They establish controller behavior, not algorithmic superiority, causal-proof validity, C1 performance, or model invention capability.

The core is an executable reference for the Node 3 blueprint. It does not contain a C1 solver, target algorithms, a language-model client, a neural proposal generator, a generic causal theorem prover, an OS sandbox, or a hidden grader. The fixed external task adapter is part of the trusted computing base.

## Run it

```bash
python -m unittest -v test_node3_core
python node3_core.py init task.json run
python node3_core.py next run > worker_request.json
# Give the request and allowed source/artifact copies to a worker of your choice.
# The worker writes source files and response.json in one bundle directory.
python node3_core.py submit run response.json
python node3_core.py status run
python node3_core.py evaluate run CANDIDATE_ID WORKLOAD_ID
python node3_core.py release-check run CANDIDATE_ID
python node3_core.py quiesce run
```

`evaluate` accepts **one** workload ID. `next` evaluates missing candidate/active-workload pairs before issuing a new request. A worker request consumes one controller job, regardless of the worker's actual internal calls. Actual provider tokens, worker CPU, GPU time, and model calls require independent host/provider metering.

Memory commands:

```bash
python node3_core.py export-memory run memory_bundle
python node3_core.py import-memory other_run memory_bundle/memory.json
python node3_core.py reuse other_run PRIMITIVE_ID input.json
python node3_core.py reassess run EMPIRICALLY_QUARANTINED_CLASS_KEY
```

Imported capsules retain executable bytes and declared applicability, but their status is `TRANSFER_REQUIRES_FRESH_VALIDATION`. Historical success does not establish truth or benefit in a new task. `reuse` calls the trusted adapter and returns tentative output; any generated candidate must still pass inspection and task validation.

## Frozen task configuration

Paths in `adapter_argv` and `adapter_files` should be absolute. The adapter receives JSON on stdin and emits one JSON response on stdout. Its executable/source manifests should include all host-owned code/configuration whose immutability is required for reproducibility.

```json
{
  "adapter_argv": ["/absolute/python", "/absolute/task_adapter.py"],
  "adapter_files": [
    {"path": "/absolute/task_adapter.py", "sha256": "HASH_OF_ACTUAL_FILE"}
  ],
  "target_speedup": 10,
  "public_contract": {
    "task": "Exact public task API, semantics and permitted workload family",
    "authority": "Read-only sources; isolated builds/tests; no external writes"
  },
  "release_policy": {
    "scored_strata": ["official-frozen"],
    "aggregation": "EXACT_TASK_DEFINED_AGGREGATION",
    "minimum_aggregate_speedup": 10
  },
  "limits": {
    "worker_turns": 8,
    "adapter_calls": 256,
    "wall_seconds": 1200,
    "adapter_timeout": 120,
    "artifact_bytes": 8000000,
    "active_workloads": 8,
    "min_changed_axes": 1
  },
  "initial_workloads": [
    {
      "kind": "workload",
      "files": [{"path": "public_case.json", "sha256": "HASH_OF_ACTUAL_FILE"}],
      "description": "Public development anchor accepted by the task adapter"
    }
  ]
}
```

The example overrides generic controller defaults to match the eight-completion, twenty-minute experiment. The 600-second local CPU ceiling is enforced by the host runner.

The release-policy object is opaque to the core and interpreted by the pinned trusted adapter. A C1 adapter must implement the actual aggregate throughput score and applicable guardrails, rather than demand 10× on every tiny/cold correctness regression. The core directly enforces adapter-call ceilings, controller-job ceilings, elapsed wall-time ceilings, fixed adapter argv, artifact size/hash checks, and pause. Wall time includes file-drop waiting. Instrument-level actions/probes, subprocess resource limits, and provider budgets are host responsibilities. The reference core records raw adapter responses, so externally measured costs remain inspectable; it does not manufacture CPU/token accounting.

## Worker response contract

`next` emits protocol `node3.worker/1`, a unique `job_id`, pinned `base_generation`, task contract, observations, candidate manifests, structural niches, exclusions/quarantines, executable primitives, and escape contracts. The current bridge provides artifact paths for all candidates; fresh branches blinded to incumbent source are a campaign-host policy, not an implemented property of this file-drop core.

The response has exactly four top-level fields:

```json
{
  "protocol": "node3.worker/1",
  "job_id": "EXACT_ISSUED_JOB_ID",
  "proposals": [
    {
      "kind": "candidate",
      "files": [{"path": "candidate.py", "sha256": "HASH_OF_ACTUAL_FILE"}],
      "structure": {
        "reuse_key": "Precise claimed identity used for reuse",
        "equivalence": "Precise claimed equivalence relation",
        "update_ownership": "Which object owns invalidation/update work",
        "amortization": "Which event pays which future work",
        "materialization": "What is stored versus computed",
        "layout": "Physical representation and locality claim"
      },
      "prediction": {"work": "Falsifiable operation-count or scaling prediction"},
      "parent": null
    }
  ],
  "usage": {"provider_report": "Optional advisory self-report; not trusted metering"}
}
```

Additional `score`, `verified`, argv, or verdict fields are rejected. Worker labels are hypotheses. Without an executed adapter discriminator tied to the exact artifact digest, a candidate remains `UNCONFIRMED_DIVERSITY` and joins one unconfirmed niche.

When `escape_parent` is set in a request, every accepted proposal must be a candidate with that exact comparison parent. This does **not** require inheriting its code. A fresh-root proposal cannot bypass the frozen obstruction. A different witnessed axis is insufficient: every causal escape clause must have at least one explicitly discharged commitment tied to the artifact and obstruction scope.

Other proposal schemas:

```json
{"kind":"workload","files":[{"path":"case.json","sha256":"..."}],"description":"..."}
```

```json
{"kind":"primitive","files":[{"path":"primitive.py","sha256":"..."}],"applicability":{"domain":"..."},"parents":["SOURCE_CANDIDATE_ID"]}
```

## Trusted adapter contract

Every request contains `protocol: node3.adapter/1`, `op`, `nonce`, `task_digest`, and `payload`. Every successful response contains the same protocol and nonce plus `result`. Measurements originate only from this fixed subprocess. Source objects are rehashed before dispatch; configured adapter files are also rehashed.

| Operation | Required trusted result | Meaning and responsibility |
|---|---|---|
| `inspect` | `class_key`, `axis_witnesses`; optional discriminator described below | Task-specific instrumentation/static checks identify supported structural facts; no general architecture detector is assumed. |
| `validate_workload` | `valid`, `mechanism`; for noninitial workloads, `candidate_seconds` keyed by every current frontier ID and `reference_seconds` | Checks legality against the frozen task, executes the frozen comparison set, and supplies actual comparative measurements. |
| `evaluate` | `correct`; if true: `seconds`, `reference_seconds`, `peak_bytes`; optional `profile`, `floor` | Runs correctness and instrumented performance. Use conservative timing summaries specified by the campaign; the core itself does not estimate confidence intervals. |
| `validate_primitive` | `correct:true`, `executed:true`, `excluded_consumer:true`, nonempty `scope`, positive `direct_cost > reuse_cost` | Requires actual execution and a fresh consumer excluded from discovery. The adapter, not the proposer, defines/isolates that consumer. |
| `reuse` | exact `used_primitive`, `applicable:true`, tentative result artifacts/data | Executes an applicable capsule. Output receives no automatic candidate-validation credit. |
| `reassess_quarantine` | `revoke:true`, `checker_receipt`, `reason` | Trusted reassessment can reopen empirical quarantine; it does not silently delete a checked conditional exclusion. |
| `check_release` | `pass`, `policy_digest` matching frozen release policy, task-specific aggregate diagnostics | Called only after all known valid workloads replay correctly. Distinguishes correctness witnesses from scored performance strata. |

Inspection receives `files`, claimed structure/prediction, `escape_obligations`, and the obstruction's scope workload. An accepted measured discriminator has:

```json
{
  "executed": true,
  "artifact_digest": "SHA256_OF_CANONICAL_NAME_AND_FILE_HASH_LIST",
  "receipt": "ADAPTER_DISCRIMINATOR_RECEIPT",
  "axes": ["reuse_key", "amortization"],
  "discharges": [
    {
      "commitment": "recompute_per_query",
      "scope": "EXACT_OBSTRUCTION_WORKLOAD_ID",
      "checker_receipt": "ACTUAL_CAUSAL_RESTRICTION_CHECK_RECEIPT",
      "satisfied": true
    }
  ]
}
```

`axes` must match the keys of `axis_witnesses`. The artifact digest is SHA256 of canonical JSON `[{'name': filename, 'sha256': content_hash}, ...]` using sorted object keys, compact separators, ASCII escaping, and the submitted file-list order. An executed discriminator is evidence for its defined check, not proof of universal semantic difference. A task adapter must not use a raw operation-count difference or a worker's declaration as a causal-commitment discharge.

A conditional floor has:

```json
{
  "kind": "checked_class",
  "lower_seconds": 0.2,
  "reference_upper_seconds": 1.0,
  "assumptions": ["EXPLICIT_SCOPED_CLASS_AND_MACHINE_ASSUMPTIONS"],
  "checker_receipt": "ACTUAL_CHECKED_MEMBERSHIP_AND_BOUND_RECEIPT",
  "escape_clauses": [
    ["per_root_ownership", "per_query_rebuild"],
    ["per_query_rebuild"]
  ],
  "commitment_axes": {
    "per_root_ownership": "reuse_key",
    "per_query_rebuild": "amortization"
  }
}
```

The displayed numbers illustrate the **schema**, not a measured lower bound. The core checks the arithmetic `lower_seconds > reference_upper_seconds / target_speedup`; semantic membership, lower-bound soundness, confidence, and the scope's relevance to the official aggregate remain trusted-adapter obligations. Emit this bound only when it is a necessary bound for the declared scored target, not for an unscored correctness microcase. A checked receipt produces `CONDITIONAL_CHECKED_CLASS_EXCLUSION`; other floors produce revocable `EMPIRICAL_QUARANTINE`. Unconfirmed class membership produces an arithmetic-only note and no class ban.

Escape clauses contain causal commitment IDs, not axis labels. The core enumerates minimal hitting sets over these clauses (at most 12 distinct commitments and 32 returned sets). These sets are **proposal obligations**, not invented algorithms or proofs. Changed-axis witnesses alone cannot satisfy them.

## What the bridge implements, and what it deliberately does not claim

- Minimal state is `task.json`, `state.json`, content-addressed source objects, and adapter receipts. Writes use replacement; this is not a transactional database or power-loss durability proof. CLI commands are serialized by a lock. Host intervention may be needed to remove a stale lock after a killed process.
- Evidence changes invalidate pending worker snapshots immediately. Newly admitted workloads invalidate rankings until all active cases are measured. Failed response schemas, invalid workloads, and stale jobs cannot supply scores.
- Selection preserves a speed/memory Pareto frontier and one elite per confirmed structural class. Its development score is worst active-case speedup, not necessarily the official aggregate. All saved witnesses remain available, and `release-check` replays even inactive ones before the task adapter checks the exact release policy.
- The bridge adversary is narrower than the target co-evolution objective: it uses **best-frontier target shortfall** `target × best_candidate_time / reference_time − 1`, or a new instrumented mechanism. It does not implement the blueprint's full candidate/comparator regret objective or arbitrary workload search. Workload proposals still come from the worker.
- `next` has a simple repeating candidate/candidate/workload/candidate/primitive schedule, overridden by required paradigm exit and unavailable valid frontier. It stops on explicit pause/budget exhaustion. It does not yet infer automatic “ready to freeze” or value-of-information quiescence after success. `release-check` and `quiesce` are explicit commands.
- No component guarantees orthogonal invention. The controller rejects unsupported diversity claims, enforces specific causal escape obligations, and tests candidates through an external adapter. The worker still must invent executable alternatives.
- The fixed adapter is trusted and must run candidate code in separate OS isolation, keep judge files inaccessible, enforce instrument action/resource limits, kill descendant processes, protect credentials, and verify all reported measurements. A subprocess timeout and same-user content hashes do not create that boundary. The core cannot be non-bypassable against a worker with write access to the controller, adapter, state, or host kernel.
- Standard-library Python is the test bridge. The ontology does not require Python, file-drop transport, these six axis names, or these heuristic selection policies. Axis metadata can extend, but the adapter must provide corresponding actual checks.

**External grading status remains `NOT_RUN`.** A full C1 + two-challenge equal-budget campaign requires task adapters, trustworthy isolated evaluators, worker/provider metering, and the exact frozen external benchmark protocol specified in the accompanying Node 3 report.
