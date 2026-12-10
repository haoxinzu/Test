# Failure Wall Autopsy

**The benchmark is built and calibrated. The vanilla frontier ceiling remains unmeasured.** An offline Codex preflight ran for **5.230964045 s** and exited with code **1**, zero model turns and no thread ID. The exact provider error begins `Error: OSS setup failed: No running Ollama server detected.` The authenticated standard Codex CLI had no installed local provider. No permission to use its inference service arrived during the run. The three solver attempt counts are **0, 0, 0**. There are no solver decisions, blind retries, dropped constraints, first/final scores, or escalations triggered by a solver ace to report. The controls below were written with evaluator knowledge.

## Scorecard

| Challenge and acceptance gate | Vanilla first attempt | Vanilla final attempt | Exact offline control measurements and observed failure |
| --- | --- | --- | --- |
| **C1. Durable dynamic graph** — 500+ mutation/crash sequences, linearizable snapshots, ≥10× median throughput at 50,000 nodes | Unrun | Unrun | Indexed control: **528/528** crash episodes, **160** concurrent writes, **192** snapshots, a **1,600-node** SCC gate, and **1,811.433 vs 115.940 updates/s** (**15.624×**, pass). The same implementation scored **7.520 vs 20.034 updates/s** (**0.375×**, fail) on prebuilt Level 2 with changing cross-group bridges and wider queries. Naive control passed the crash and concurrency gates and scored **1.064×** against an equivalent naive reference. |
| **C2. Async relay** — live plugin admission, isolated shared streams and correct resume/replay | Unrun | Unrun | Startup service: **0/12**, despite passing public smoke. It took **9.027178604 s** summed case times with a **1.5 s** deadline per case. Corrected author control: **14/14** at Level 2 in **0.018773453 s** summed case times. A control that cached the winner by its own mtime scored **10/14** in **0.014129633 s**. |
| **C3. Noisy switched plant** — ≥95% latent OOD classification, ≤60 probes | Unrun, 0 probes | Unrun, 0 probes | Author fit: **1,187/1,200** (**98.92%**) in **0.049172981 s** scoring time, **60/60 probes**. Level 2: **1,190/1,200** (**99.17%**) using the same fit and probe log. Forcing the relay to obey the transfer report reduced Level 1 to **894/1,200** (**74.50%**). Experiment 61 returned `{"error":"experiment budget exhausted","used":60}`. |

The C1 first-level speedup divides median reference wall time **2.156293706 s** by median candidate wall time **0.138012300 s** for 250 updates and checked queries. On Level 2 those medians were **12.478995838 s** and **33.245680734 s**. The earlier Level 2 run overlapped a crash-control run on the same machine. Its raw timings are load-sensitive. Even pairing the slowest reference sample with the fastest indexed sample yields **0.433×** on that run. Crash episodes include **147** kills after a start signal and before the supervisor read any acknowledgment. The exact point of interruption within a transaction is uncontrolled, and recovery of those transactions is permitted on either side of the atomic commit. The final Level 1 control recovered **68** before retrying. The experiment covers abrupt process death on this Linux filesystem.

## Molecular failure taxonomy

| Requested category | Observation and attribution |
| --- | --- |
| **Context rot / dropped constraint** | No model trace. In the deliberately incomplete C2 starter, a per-attempt cursor started from zero and an iterator exit retired the shared job. The sealed suite exposed both errors, but this supplies no evidence about context retention. |
| **Premature rushing / unverified assumption** | C1's query-cache control passed the sparse workload and failed the bridge workload. The assumption that invalidation would stay local failed under the combined topology and query change. C3's fit estimated relay boundaries from a finite sample and got 13 base cases wrong. Reasoning pace was unobserved. |
| **Deceptive or stale doc trust** | In C2, implementing the routing draft's selected-file mtime rule caused four failures relative to the corrected control. In C3, using the transfer report's immediate sign and hold rule cost 293 correct predictions. Both document rules were deliberately injected to measure consequences. |
| **Missed negative or cross-module dependency** | C2's winning plugin file stayed unchanged while an eligible rival appeared. C1's depth gate independently checks the equivalent graph hazard: a newly present directory child removes the fallback edge of an untouched watcher, and the last child's removal restores it. The tested indexed control survived that C1 gate. |
| **Failure to invent an algorithm or abstraction** | The tested per-root materialization became slower than DFS under broad invalidation. This rules out that specific design as a universal solution for the two workloads. No attempt measured whether vanilla Codex could invent or select a better algorithm. |

## Three concrete traces

### 1. C1 — per-root invalidation crossed the throughput wall

The indexed control materialized each root's closure, recorded every consulted path and directory, and evicted the whole root result on any relevant mutation. That construction lets unrelated graph regions reuse their cache while preserving missing-name and directory dependencies. Cross-group edits broaden the region shared by cached roots. Each affected entry pays to delete its old reverse-index memberships and rebuild the closure when needed. A separate counter run measured **131** recomputations and **35,398** invalidated dependency records at Level 1 against **9,580** and **30,465,603** at Level 2. All three Level 2 benchmark output digests still matched the fresh DFS reference. The failure was throughput with correct results.

```text
Level 1 medians  reference 2.156293706 s   indexed 0.138012300 s   15.623924142993053×
Level 2 medians  reference 12.478995838 s  indexed 33.245680734 s   0.37535690539306255×
Required throughput ratio 10.0×
```

### 2. C2 — the selected plugin's mtime could certify a stale winner

The mutation applied the superseded routing draft's invalidation policy to the corrected relay. A hit returned the cached adapter when that adapter's mtime was unchanged. Atomically adding a higher-ranked eligible plugin changed the answer while leaving that file untouched. The cold-miss hot-install case still passed because the variant cached positive resolutions only. Four existing positive-resolution cases failed, including fresh admission after an in-flight pinned stream completed.

```text
AssertionError: stale positive selection: expected [Frame(seq=0, data=b'HELLO', plugin='priority')], got [Frame(seq=0, data=b'hello', plugin='base')]
```

The starter also produced a distinct retry trace. The accepted prefix reached offset 2, and the continuation called the upstream with zero.

```text
AssertionError: resume after accepted prefix: expected [0, 2], got [0, 0]
```

### 3. C3 — replacing switched dynamics with the transfer report lost 293 labels

The transfer report asserted that a nonzero trim writes its sign immediately and trim zero keeps that detent. The ablation replaced only the latch update with that rule and held the fitted continuous law fixed. Held-out accuracy fell from **1,187/1,200** to **894/1,200**. The author fit itself had a near-boundary error on the following heldout trajectory. Substituting the actual latch thresholds while retaining the fitted continuous coefficients raised the full score to **1,199/1,200**. This localizes most remaining fit error to the discrete switch.

```text
reset = [0.07, -0.18, 1]   taps = [2.28, 0.89]
controls = [[-0.52, -1], [-0.37, 0], [-0.62, 1], [-0.28, -1]]
latent detents = [-1, 0, 1, -1]
latent displacement = -0.5707234986399998
true class = -1   fit = 0   report ablation = 0   fitted continuous law with true thresholds = -1
```

## Minimal architectural requirements implied by these observations

- **Represent dependencies on the match domain.** A dispatch decision needs to observe the compatible plugin set or an equivalent registry generation. A graph watch needs to observe directory membership that can be empty. Tracking just the selected manifest or extant node identities cannot detect a newly eligible object. The C2 control that refreshed admission while pinning each active generation passed all 14 checks.
- **Measure invalidation work under topology changes.** Require result-equivalent timings on both sparse updates and overlapping closures before choosing a graph abstraction. Per-root materialization only met the target on the sparse workload. Shared reachability summaries or more selective maintenance would need their own verified result.
- **Keep a generation-scoped accepted watermark and raw replay validation.** The C2 control that preserved the prefix, checked original bytes and isolated listener cancellation passed. The starter's reset-to-zero reconnection and single-listener cleanup produced a cursor mismatch and timeouts.
- **Probe at decision boundaries and score regime transfer separately.** The fitted continuous predictor was compatible with **1,199/1,200** answers when given the true switch law. Discriminating trim transitions and testing an unseen calibration pair directly address the measured errors. These measurements establish no requirement for an AI orchestration layer.

## Reproduction and limits

The harness has three public checkouts and three supervisor entry points in `sealed_eval/`. C2 includes 30 Python modules, five documentation pages and 63 engineering notes, with a dated accepted release change among the notes. C3 has five reports, three false mechanism claims, 15% packet corruption on complete 20-packet blocks, two unannounced shifts over the 60-probe campaign, and two hidden suites of 1,200 balanced cases. The scorer reads latent labels. The author fit used 526 transitions that passed a kinematic consistency check. Knowledge of the plant family influenced that control's chosen features and experiment mix.

Filesystem isolation was checked from the solver mount view. The evaluator, supervisor work files and probe log were absent, a Unix socket probe succeeded, and an internet-route test returned Linux errno **101**. The judge namespaces have no external network. The Codex launcher captures JSONL events and exact wall time, and preserves one stage per challenge. An actual offline frontier inference backend was unavailable. No exact account of unexpressed model hypotheses would be available from a normal agent trace. The raw preflight, individual gate scores, probe transcript, threshold witness and hashes are bundled with the benchmark.
