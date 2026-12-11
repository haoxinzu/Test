# Node 3 pressure coverage gate

## Result and scope

The patched standard-library core is **596 physical lines** (48 more than the 548-line baseline). **42/42 tests pass: all 19 original behavioral tests and 23 new gate regressions.** The original nineteen test-method ASTs are unchanged; their shared fixture configuration and adapter now provide an explicit pressure policy and controlled attestations.

This is an executed controller patch, not a new C1 score. C1 and D1 experiments below have not been run here. The GitHub connection could not resolve the supplied new short refs 77035f7 or 727e0a6, so the patch targets the previously delivered controller with SHA-256:

    b44323d249fe48804b586533e46aa9b636e07c212cc31d17ee304f18dd9376d1

The user's reported 8.1354× / 0.5521× result motivates the repair. Their ratio is about 14.7354×, but it is a ratio of separately reference-normalized scores: reference medians differ (13.14 s and 15.63 s). The next comparison uses randomized paired runs with a common reference; it should not describe 14.74× as an already-paired timing measurement.

## 1. Mechanism: release requires coverage of frozen experimental contrasts

A candidate is releasable only when:

    all correctness obligations pass
    AND the declared performance aggregation/guards pass
    AND pressure_debt(candidate) is empty.

Pressure debt is a map from required contrast cells to missing distinct trials. The policy is frozen under release_policy.pressure in task.json. A cell names an experimental predicate: a meaningful factor range, what must be held fixed, and any required semantic effect. The adapter executes and checks that predicate. The generic core contains no graph, partition, witness-edge, query-count, or C1-specific law.

For a stateful performance task, the minimal useful matrix is:

| Corner | Load/scale | Semantic dependency change |
|---|---|---|
| 00 | Low | Low |
| 10 | High | Low |
| 01 | Low | High |
| 11 | High | High |

The required contrasts are independently varying the first factor, independently varying the second, and their selected interaction. The interaction can use all four corner executions. A joint case cannot replace the two independent contrasts.

The recommended initial policy requires two distinct physical contrast histories per cell. This is a minimum coverage policy, not a statistical confidence guarantee. Repeated timings of the same history do not provide additional distinct trials.

A better representation may face a destructive semantic change without rebuilding. That counts as exposure when the adapter verifies the input challenge and correct response. The policy must not require an incumbent-specific counter such as rebuild_count > 0, or a slowdown. The gate measures whether the challenge was faced, not whether the old failure occurred.

## 2. Exact core changes

1. **evaluate()** passes the frozen pressure policy to the trusted adapter and stores its attestation with the fresh evaluation nonce. It first removes and persistently invalidates any older measurement for that candidate/workload. Adapter failure, timeout, or pre-dispatch failure cannot resurrect previous coverage after reload.
2. **pressure_debt(cid)** checks candidate, workload, policy and nonce bindings; accepts only correct current measurements; requires nonempty string evidence references; deduplicates canonical trial IDs globally across cells; returns unmet cell counts.
3. **next()** prioritizes an executable pressure-workload job when the incumbent appears to meet the target but coverage is incomplete. Mandatory paradigm exit retains precedence. It includes the candidate, missing counts, and policy in the worker request. Missing policy returns BLOCKED_CONFIG instead of silently assuming coverage.
4. **submit()** requires one workload bundle for a forced pressure job. A candidate or primitive response cannot bypass the missing evidence. Bundle form avoids the older multi-workload admission issue where admitting one case invalidates the frontier before a second case can be admitted.
5. **add_workload()** permits legal, non-slowing cases with an already-known mechanism while pressure is missing. Finding no failure can still be informative. Otherwise the older novelty/regret admission rule applies.
6. Pending pressure cases are evaluated even if a small active-workload cap would otherwise omit them.
7. **release_check()** blocks before aggregate release when debt remains, replays all known cases, and rechecks pressure after replay before calling the aggregate release checker.
8. Job or wall-budget exhaustion may stop the controller, but returns NOT_VALIDATED. It never discharges coverage. Explicit operator pause remains available.

There is no requirement to spend all eight jobs. One worker completion can propose a bundle containing the whole factorial suite. Release at job3 is legitimate if the exact artifact has real coverage and passes the ordinary gates.

## 3. Policy and adapter contract

Example pressure fragment, to merge into a NEW frozen release_policy:

    {
      "pressure": {
        "version": "contrasts/1",
        "cells": {
          "scale": {
            "min_trials": 2,
            "predicate": "vary load over the frozen envelope while holding change regime fixed"
          },
          "change": {
            "min_trials": 2,
            "predicate": "vary effective semantic-change pressure while holding load fixed"
          },
          "joint": {
            "min_trials": 2,
            "predicate": "execute and compare the registered four-corner interaction"
          }
        }
      }
    }

This is a schema example. Before freezing a real task, resolve predicates to actual adapter checks and record the applicable quantitative envelope, controlled variables, semantic-effect checks, and timing/performance rules. Unknown predicates must fail closed in the adapter. Merely naming cells differently establishes no causal independence.

The core sends pressure_policy in the existing evaluate payload. A successful adapter result may include:

    "pressure": {
      "candidate": "sha256(canonical candidate name/hash manifest)",
      "workload": "sha256(canonical workload name/hash manifest)",
      "policy": "sha256(canonical pressure policy)",
      "nonce": "the exact current adapter request nonce",
      "trials": [
        {
          "cell": "scale",
          "trial": "64 lowercase hex characters identifying the physical contrast",
          "satisfied": true,
          "evidence": "reference to actual predicate/control/extent evidence"
        }
      ]
    }

Canonical manifests use the existing identity(files) and encode() functions: the ordered list of name/hash objects, sorted object keys, compact separators, ASCII escaping, no nonfinite numbers. The existing adapter protocol and nonce echo remain mandatory.

**Canonical trial identity** is the hash of the effective semantic execution histories and initial conditions making up the contrast. Normalize the collection so reversing an otherwise identical comparison does not create another trial. Exclude filenames, cell labels, evaluation nonces, timestamps, and mere generator seeds that do not change the realized history. A seed that produces a different effective history naturally produces a different identity. The adapter must retain those histories or immutable reconstructible artifacts.

**satisfied** means the intended contrast actually executed: relevant bounds were reached, controls were held as specified, the semantic perturbation was meaningful, and the contract checks passed. It is not a worker claim and not a synonym for a high speedup. The evidence reference must identify the actual check. The core checks bindings and completeness; the trusted adapter establishes the causal/physical meaning.

**Release performance still follows the frozen task policy.** Include deployment-critical pressure strata in the aggregate/guards. Do not let the release adapter continue scoring only the old easy anchors after adding a pressure suite. Conversely, do not require every small correctness-only case to reach 10×. The semantic coverage condition and performance condition are separate. In the old-versus-patched ablation, keep the quantitative rule identical: check_release.pass reports whether the actually measured scored strata meet their thresholds. The patched core additionally enforces completeness of the required pressure evidence; the old core does not. This isolates the missing-coverage check without fabricating scores for unmeasured strata.

**Trust boundary.** The adapter/state must remain protected from candidate writes and use real execution. These checks do not cryptographically prove a lying adapter correct, infer independence from arbitrary strings, or replace host CPU/process/provider metering.

## 4. Migration and application

Do not edit a hash-pinned existing task manifest in place. Create a new experiment lineage containing:

- Parent run/candidate and source hashes.
- The new frozen pressure policy, instrument manifest, release aggregation and guards.
- Preserved raw prior observations for reference, without assigning them new coverage credit.
- Fresh measurements with current candidate/policy/workload/nonce bindings.

Runs without a valid pressure policy now fail closed. There is no silent legacy-success mode.

Apply node3_pressure.patch from the directory containing the original reference files, after verifying the base hash. The patch updates core and fixture support and adds test_pressure_gate.py. It does not include a real C1 adapter or alter a C1 algorithm.

    git apply --check node3_pressure.patch
    git apply node3_pressure.patch
    python -m unittest -v test_node3_core test_pressure_gate

If the user’s current core differs from the base hash, port the small semantic changes and rerun the tests; do not blindly overwrite local changes. The portable package also contains all resulting files.

### Test coverage

The added 23 tests cover: fast anchors with no pressure; legitimate early release; over-testing one cell; joint-only coverage; ineffective perturbations; renamed duplicate histories; cross-cell double counting; changed artifacts; all four identity bindings; stale replay nonces; malformed evidence; missing/invalid policy; forced workload jobs; admitting useful non-slowing probes; active-corpus starvation; budget exhaustion; failed and pre-dispatch re-evaluations; incorrect measurements; stale jobs; one-bundle submission; and a representation surviving pressure with zero rebuilds.

All original 19 test-method bodies are unchanged. The fixture policy and test adapter were extended because the old successful-release fixture had no pressure semantics. Test scores and pressure assertions are explicitly controlled fixtures, not measured algorithmic performance.

## 5. Exact next experiment: C1

### A. Prove the stopping-policy repair first

Using the frozen 77035f7 implementation, create a new lineage with the new policy. Keep the solver code unchanged. Replay the two original development workloads.

Expected result: the old policy reports its development pass; the patched core returns BLOCKED_PRESSURE because the histories do not satisfy the registered contrasts. The 47.24× development score must not override missing coverage. This is a gate test, not a claim of improved throughput.

Then run a pressure bundle against the SAME solver before optimizing it. Record which contrasts expose a cost cliff. Do not prescribe a graph algorithm to the worker.

### B. Freeze the public pressure envelope

Use the public C1 API and legal histories; keep durability, idempotence, watchers, cycles and snapshot semantics unchanged.

A concrete next development bundle uses two independently generated graph/history contexts and all four corners per context. At each corner keep node count 50,000 and structural-update count 256 fixed. Use 3,000 total root requests at low demand and 65,536 at high demand, distributed deterministically across updates. These are declared new development settings—not copied hidden histories. Hold the root-distribution family and other factors fixed within each contrast.

For the second factor, vary validity-preserving versus validity-challenging legal modifications. The trusted oracle/inspection must demonstrate a real semantic dependency change or challenge to the current reuse assumptions. A no-op rewire does not count. A candidate that handles the challenge without rebuilding is allowed to pass. Graph shapes, alias sharing, watcher cases, and histories must vary across the two contexts; neither the core nor the policy mandates a particular solution representation.

The independent load and change contrasts plus the four-corner interaction give six distinct contrast records from eight corner histories. One workload bundle may contain them all. Every run, reference comparison and re-evaluation consumes the declared CPU/action budget. Use the same development suite and instrumentation for the controls.

The deployment-critical high-demand/high-change stratum must participate in release performance validation. For this C1 run, preregister a 10× median paired-speedup guard for that deployment stratum alongside the official contract’s aggregate rule. Low-load correctness/diagnostic cases do not individually inherit the 10× requirement. This is an explicit development guard, not a replacement for the official sealed endpoint.

### C. Use the remaining five jobs as diagnostic continuation

The current artifact can receive up to five further worker completions, cumulatively charged with the original three and all consumed CPU/tokens. If prior usage cannot be recovered, report a separate follow-up budget. Since the sealed failure is now disclosed, label this continuation DEVELOPMENT, not a fresh blind comparison.

Priority is pressure acquisition, then repair/re-representation if pressure exposes a cliff, then revalidation of the changed artifact. Do not force all five jobs to be spent. A successful early stop requires complete current-artifact coverage and the ordinary gates.

### D. Fresh matched experiment

Use three arms from the same original 3ccdbc3 solver with fresh worker contexts:

1. Old Node 3 release policy.
2. Patched Node 3 release policy.
3. Multi-retry vanilla with full profiler/rewrite freedom.

All arms receive the same public diagnosis, tools, initial development corpus, available pressure-bundle generator and initial artifact. Actual adaptive measurements are charged to the arm that requests them and logged; equal access is not a claim that agents chose identical experiments. A separate shared-evidence replay can compare decisions on the same measured pressure corpus. Freeze the pressure policy before optimization. Use the same worker/version/effort and ceilings: 8 worker completions, 20-minute wall time, 600 local CPU seconds, 128,000 input tokens and 64,000 output tokens when metered, and the existing identical memory/action caps. Count helpers, profiling, compilation and reference runs. A controller job is not necessarily one provider inference call; record actual provider usage where available.

The pressure suite is a single adapter workload bundle, so set the per-adapter wall timeout to at most 600 seconds while the host still enforces the 600-second cumulative CPU and 1,200-second campaign-wall limits. Apply the same limit to every arm. If the suite cannot fit, report incomplete validation rather than silently shrinking pressure.

The old published sealed case is HISTORICAL REPLAY. Freeze final candidate artifacts before grading on fresh reserved legal histories. Run candidate/reference pairs sequentially in randomized order on the same host; preserve the official replicate/median rule and all correctness gates, including the 528 crash episodes and the concurrency checks. For the fresh performance comparison, use six reserved histories with seven paired timing repetitions each, and report per-history paired ratios. These timing samples are not independent invention campaigns.

Primary C1 success remains the official at-least 10× median gate with every correctness/resource gate. A single 10.24× replicate does not pass the median requirement. Report patched-versus-old Node 3 separately from patched-versus-vanilla. One campaign is a demonstration; repeat independent campaigns before claiming repeatable superiority.

The rounded reported Node 3 reference implies a 1.314 s target against 1.615 s candidate median: about 0.301 s or 18.6% runtime reduction, corresponding to about 1.229× further throughput acceleration. The gate patch does not predict that gain; it forces the missing evidence to be obtained before a success decision.

## 6. Next experiment: qualify D1

Keep the prior temporal-reconciliation API and oracle unchanged: exact sales/prices, effective-time lookup, retroactive corrections/retractions, historical branching snapshots, and bounded aggregate outputs.

Freeze six pressure cells, each with two distinct contrast histories:

| Cell | Required contrast |
|---|---|
| Volume | Vary live-fact count while holding logical workload mix fixed |
| Demand | Vary queries per effective correction while holding state/change regime fixed |
| Correction | Vary meaningful retroactive effect extent at fixed volume/demand |
| Versions | Vary retained historical branches at fixed volume/demand/change extent |
| Demand × correction | High query multiplicity combined with meaningful retroactive changes |
| Versions × correction | Independent historical branches combined with corrections |

Use the previous scale grid 4,096/16,384/65,536/262,144 sales, prices=sales/8, keys=sales/32; pick the largest size meeting the published direct-reference calibration ceiling before optimization. Use N/4,N/2,N, demand multipliers 1/4/16, and retained versions 1/4/16 in registered contrasts. Set correction extents to one applicable sale, roughly 1% of applicable sales, and roughly 25%; the oracle verifies the realized extent. Clamp only to the published legal bounds and record the actual counts.

Effective pressure can delete a selected price to expose a differently valued predecessor, move an effective-time boundary across populated sale times, or apply different corrections to the same ID on separate branches. Missing-ID deletions, stale claims, or changes with no relevant relational effect cannot satisfy the correction cell. The candidate need not perform a particular kind of rebuild.

First validate the generator/pressure checker against the independent slow oracle and selected independent cross-checks. Then run a full-budget multi-retry vanilla pilot using the same public pressure evidence.

D1 qualifies for the requested failure-wall experiment only if vanilla fails correctness or stays below 2× on the preregistered aggregate AND an independent feasible implementation/calibration establishes that 10× is attainable under the same contract/resources. A 2–10× vanilla result does not qualify; an infeasible target does not qualify either. Retain negative qualification results.

After qualification, freeze semantics, scale, checker, score and algorithms. Reserve new histories and combinations of known stress factors, including high demand with retroactive changes and branching with different corrections. The final D1 gate remains at least 10× equal-stratum geometric-mean speedup, at least 0.8× per stratum, exact correctness and resource compliance. Compare old versus patched release policies under the same 8-job ceilings. Test executable-memory transfer in a separate ablation so it does not confound the release-gate effect.

