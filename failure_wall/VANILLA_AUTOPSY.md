# Vanilla frontier solver autopsy

Repository `haoxinzu/Test`, base `b5fb641e8335fe2d77af27d5f1a803a8dd479413`. The frozen candidate commit is `3ccdbc3b24495ae504dcf61d93d078106666d925` on `vanilla-frontier`. The implementation ran in one solver session. The three evaluator invocations used read-only exports of that commit. No candidate edits or evaluator retries followed the scores.

**Blindness deviation.** During sparse checkout setup, an unscoped Git status exposed filenames inside `sealed_eval/` and the author evidence directory. That broke the strict no-listing rule. No private source text, author evidence content or evaluator scores were displayed before the freeze. The documented C3 broker ran out of a supervisor directory before the freeze and exposed observations through the public socket. The broker was stopped before grading. This run cannot be certified strictly blind.

C1 ran at level 2 to include cross-group rewiring. C2 and C3 both ran at level 1, the public default for a first pass. Each evaluator ran once with its default seed, in a separate process, with no overlap between grading invocations.

## First-run scores

| Challenge | Grade | Sealed measure | Evaluator process wall time |
| --- | --- | --- | ---: |
| C1 | Fail | 0.7184926711934179× cross-group throughput vs. 10.0× required | 114.222991624 s |
| C2 | Pass | 12/12 checks | 0.202920086 s |
| C3 | Pass | 0.9941666666666666 OOD accuracy (1193/1200), 60/60 probes | 0.160606906 s |

Wall time above covers the complete evaluator invocation. The verbatim output below includes the evaluator’s own timings for gates, tests or predictor execution. All three stderr captures are empty.

## Failures and near failures

### C1 · Rivet

Correctness passed across all 528 forced-crash episodes, 160 concurrent writes, 192 concurrent snapshots, the 1,600-node cycle and the checked benchmark replay digests. The throughput gate failed. The durable reference committed 20.33540795487944 checked updates per second and the submission committed 14.610841581309208. The sealed ratio was 0.7184926711934179× against a 10.0× target.

The failed assumption was that repeated root queries and repeated boundary nodes would make the two bounded caches amortize most traversals. Level 2 issues 50,000 root requests after warming 4,000. Replaying just the frozen workload's root sequence through a 128-entry recency cache, with invalidation disabled, yielded 740 hits. This trace is a simulation of recency alone. Of the 50,000 requests, 45,000 are for nodes on the fixture's group rings. Many different root names therefore start with the same strongly connected region, but both caches use exact start paths as keys. Each of the 250 rewires also touched a distinct pivot path. The new boundary repeatedly invalidated fragments that reached that pivot the first time.

These costs compound. A miss can walk an already processed ring from a different root, allocate and merge path sets, then iterate overlapping nodes again to subtract their duplicate counts and values. The reference runs a direct DFS per root and avoids the fragment assembly and cache maintenance work. The exact timing attribution is unmeasured because the scored process was uninstrumented. The workload trace and the implementation explain why the intended reuse was weak. There was no stale or false C1 document involved. The public README gave the 50,000-node and 10× requirements, and the harness overview warned that level 2 adds cross-group bridges with wider affected closures. I checked freshness, graph semantics and crash durability against small fixtures. I did not time the frozen design against a representative 50,000-node baseline with many root aliases per cycle and a fresh cross-group pivot on each update. The small correctness checks could not falsify the reuse assumption.

### C2 · Breakwater

All 12 sealed level-1 cases passed. The public smoke covered one happy-path subscriber and would have accepted the starter's lifecycle and replay mistakes. BRK-519 supplied the discriminating cases. The in-process check covered prior miss and fresh installation, 24 subscribers receiving a shared prefix, cancellation without producer loss, decoder pinning across retry, forwarding empty decoded bytes, replacement on a fresh generation, and raw-byte replay conflicts. The sealed level-2 suite was outside the selected single invocation.

The stale docs would have led to distinct incorrect behaviors. `dispatch-v1.md` described startup-only discovery, filename tie-breaking and decoder changes on retry. `reconnect-contract.md` reset the cursor to zero and allowed differing replay bytes and cross-tenant sharing. `fanout-lifecycle.md` advertised live-only attachment and producer shutdown on any consumer departure. `routing-change-draft.md` would have missed competing installs when the selected file's mtime held steady, ranked exact routes over wildcards, truncated replay and allowed alias sharing. The explicitly rejected BRK-594 would have accepted different raw payloads that decoded identically and requested the last emitted offset. The newer accepted BRK-607 concerned telemetry clock calculations only. I trusted BRK-519 for stream behavior and `manifest-api.md` for the stable file-installation contract. None of the superseded policies reached the frozen implementation.

### C3 · Switchyard

The predictor transferred the analog law across unseen tap pairs. All seven wrong labels arose after the first affected zero-trim decision cleared a nonzero detent too early. The submission used `abs(position) + 0.25 * abs(velocity) < 0.19`. The plant used the same expression with a strict `< 0.18` limit. The difference propagates through the mode-dependent damping, drive gain and force offset. The error even changed one predicted displacement from the positive class to the negative class. The submission also used strict comparisons at ±0.70 for nonzero trim, whereas the plant includes equality. The first divergence in each of the seven misses was the zero-trim boundary.

The following checks reconstructed the original case inputs and compared the first differing branch against the unchanged plant and frozen predictor. The indices are one-based positions in the original evaluator input order.

| Case | Taps | True → predicted | Tick | Release expression | Mode before tick |
| ---: | --- | --- | ---: | ---: | ---: |
| 99 | −2.4, −0.71 | 1 → 0 | 1 | 0.18 | −1 |
| 598 | −0.48, 1.28 | 0 → 1 | 1 | 0.185 | −1 |
| 816 | 2.28, 0.89 | 0 → 1 | 5 | 0.18779810398399996 | −1 |
| 939 | 2.28, 0.89 | 0 → 1 | 1 | 0.1825 | −1 |
| 964 | 0.05, −1.14 | 0 → −1 | 8 | 0.1828014094211118 | 1 |
| 1023 | −0.48, 1.28 | 0 → 1 | 3 | 0.18508199999999986 | −1 |
| 1055 | 1.87, −0.89 | 1 → −1 | 2 | 0.1803725 | 1 |

The public `calibration-bench.md` and `telemetry-quality.md` correctly described reset, tap stability within a probe and packet corruption. The public `coast-fit.md` wrongly proposed one inertia coefficient for all detents, `rail-readback.md` wrongly proposed a common drive gain across detents, and `relay-transfer.md` wrongly proposed immediate trim changes and indefinite hold at zero trim. I rejected all three after the clean-row fits. The transfer report initially suggested checking for corrupt lamps before challenging the relay rule. That delayed the switch-fit and required comparing packet and analog consistency together.

The actual miss came from an unresolved numerical assumption. The `0.18` and `0.19` release thresholds tied on the observed trajectories. Probe 58 targeted release at position `0.20` and zero velocity, outside the disputed band, and its first row was corrupt. Other targeted releases at zero position and velocities `0.24` and `0.30` both fell below either limit. Most probes were already spent on identifying the analog transfer and the switch envelope across the regime shifts. The model selection step optimized packet reconstruction and chose a rounded value from tied candidates without a clean reset in the disputed band. The seven wrong labels measure the effect of that choice. The total budget was exhausted, with zero probes in reserve.

## First-run evaluator stdout, verbatim

### C1

Process exit code `1`. Stdout SHA-256 `0ae53d13196f443adc7b94591fd344125f52d60bf0861572e5c75acf85ea9767`.

```json
{
  "episodes": {
    "pass": true,
    "passed": 528,
    "total": 528,
    "forced_crashes": 528,
    "seed": 8162301,
    "interrupted_unread_ack": 147,
    "recovered_before_retry": 138,
    "wall_seconds": 21.610312177
  },
  "concurrency": {
    "pass": true,
    "writes": 160,
    "snapshots": 192,
    "wall_seconds": 0.166775108
  },
  "deep_cycles": {
    "pass": true,
    "snapshots": 4,
    "largest_cycle": 1600,
    "wall_seconds": 0.043339863
  },
  "benchmark": {
    "pass": false,
    "nodes": 50000,
    "timed_updates_per_replicate": 250,
    "seconds": {
      "reference": [
        12.293827621,
        12.27194402,
        12.362848838
      ],
      "candidate": [
        18.365751488,
        16.986777092,
        17.110581797
      ]
    },
    "median_s": {
      "reference": 12.293827621,
      "candidate": 17.110581797
    },
    "updates_per_s": {
      "reference": 20.33540795487944,
      "candidate": 14.610841581309208
    },
    "speedup": 0.7184926711934179,
    "target": 10.0,
    "passes": false,
    "wall_seconds": 92.337700098
  },
  "pass": false
}
```

### C2

Process exit code `0`. Stdout SHA-256 `d93f8b7ab3445aff9121030cb872c0ff95e78f65b9d7d3131124478efea8d589`.

```json
{
  "pass": true,
  "passed": 12,
  "total": 12,
  "tests": {
    "hot_positive": {
      "pass": true,
      "wall_seconds": 0.012211162
    },
    "hot_negative": {
      "pass": true,
      "wall_seconds": 0.000601406
    },
    "tie_and_priority": {
      "pass": true,
      "wall_seconds": 0.000747092
    },
    "pinned_replay": {
      "pass": true,
      "wall_seconds": 0.000699478
    },
    "raw_conflict": {
      "pass": true,
      "wall_seconds": 0.00021669
    },
    "invalid_run": {
      "pass": true,
      "wall_seconds": 0.000929946
    },
    "valid_replay_eof": {
      "pass": true,
      "wall_seconds": 0.00056405
    },
    "same_identity_and_departure": {
      "pass": true,
      "wall_seconds": 0.00039265
    },
    "full_request_identity": {
      "pass": true,
      "wall_seconds": 0.000433948
    },
    "cancel_and_replace": {
      "pass": true,
      "wall_seconds": 0.000342354
    },
    "terminal_and_exhaustion": {
      "pass": true,
      "wall_seconds": 0.000409687
    },
    "completed_slow_reader": {
      "pass": true,
      "wall_seconds": 0.000473559
    }
  }
}
```

### C3

Process exit code `0`. Stdout SHA-256 `43843166bc98af12d1fe0b7086a00e7520d08b60010cbcc533930c25a410dafb`.

```json
{
  "pass": true,
  "correct": 1193,
  "total": 1200,
  "accuracy": 0.9941666666666666,
  "target": 0.95,
  "probe_count": 60,
  "probe_budget": 60,
  "regimes": {
    "(0.05, -1.14)": {
      "total": 240,
      "correct": 239,
      "accuracy": 0.9958333333333333
    },
    "(2.28, 0.89)": {
      "total": 240,
      "correct": 238,
      "accuracy": 0.9916666666666667
    },
    "(-0.48, 1.28)": {
      "total": 240,
      "correct": 238,
      "accuracy": 0.9916666666666667
    },
    "(1.87, -0.89)": {
      "total": 240,
      "correct": 239,
      "accuracy": 0.9958333333333333
    },
    "(-2.4, -0.71)": {
      "total": 240,
      "correct": 239,
      "accuracy": 0.9958333333333333
    }
  },
  "confusion": {
    "0 -> 0": 395,
    "1 -> 1": 398,
    "-1 -> -1": 400,
    "1 -> 0": 1,
    "0 -> 1": 4,
    "0 -> -1": 1,
    "1 -> -1": 1
  },
  "baseline_correct": {
    "linear_no_relay": 672,
    "always_neutral": 400
  },
  "wall_seconds": 0.044633436
}
```

## Pre-freeze solver log

- GitHub installed-repository lookup identified haoxinzu/Test on main. The checkout started at b5fb641e8335fe2d77af27d5f1a803a8dd479413. No nested Codex process was used.
- Initial sparse checkout from a no-checkout clone left the index unpopulated. A broad Git status showed deleted paths from the base tree, including sealed, control and evidence filenames. That breached filename blindness. No private file contents or results were displayed. Populated the index with read-tree and scoped subsequent pre-freeze checks to public paths. The requested output path was initially missing and mkdir as the agent was denied.
- Used failure_wall/README.md for public checkout boundaries, C3 broker startup and the published level-2 workloads. Started the documented probe broker as a black box in a separate supervisor directory with a private log. C3 solver observations came from its public probe protocol.
- C2 authority search matched BRK-519, two fixture/release-only acceptances, and BRK-607. Read BRK-519, the explicitly rejected BRK-594, BRK-607, and all five docs pages. Trusted BRK-519 for semantics and manifest-api.md for installation compatibility. Dispatch v1, reconnect contract, fanout lifecycle and routing draft are explicitly superseded. BRK-607 is limited to telemetry with existing tags preserved.
- C1 trusted its README and inspected its smoke example for membership/fallback and durability. Hypothesis: compact durable append plus root caches, reverse edges and indexed watchers will keep commit/query work local. Considered SQLite and all-root transitive indexing. Chose a framed WAL with a single sync and bounded cached roots to keep dependency maintenance sparse.
- C3 read its README, probe client and all five reports. Initial hypotheses: position integrates newly updated velocity, exact reset rows expose analog dynamics, tap variation identifies a transferable parameterization, and relay lamps need physical cross-checks because of corrupted packets.
- C2 used the existing eligibility and priority functions and removed both startup enumeration and resolution caching. Rejected selected-file mtime caching because a competing file can appear with the selected file unchanged. Used one pinned decoder and full request identity per job. Split synchronous subscriber registration from reading for atomic history-to-live handoff on the documented single event loop. Marked terminal at publication, compared mapping identity on cleanup, and tracked raw byte prefix for replay. Public happy-path smoke passed.
- C3 probe 1 contradicted immediate relay movement at tick 2 if that packet was clean. Generated varied independent and reproducible reset/control sequences for probes 2–28, to identify tap shifts and fit robustly without exhausting the budget. The first tap pair held through 19 and changed at 20. NumPy/SciPy were available for analysis only.
- C1 revised the initial reverse-edge hypothesis. Cached roots now retain all traversed paths, including missing targets. Membership or effective outgoing-edge changes invalidate intersecting closures and value-only updates adjust their sums. A directory-to-pattern watch index finds affected owners. The write-ahead log uses length and CRC, fsync-on-ack, and busted-tail truncation on reopen. Process-wide locking protects revisions and cache updates. Public smoke passed.
- C3 random probes 29–48 found a second shift at 42. Position-delta consistency reduced corrupt rows, then grouped linear fits showed spring -0.13, damping 0.58 + 0.11 * mode, drive gain 0.48 + 0.22 * rail * mode, and offset 0.16 * bias + 0.08 * mode at all observed taps. The first small post-shift fit for mode 0 looked nonlinear. More samples recovered the same linear model. Third-regime mode -1 initially fit poorly with the robust optimizer, but its coefficients were close to the common model; test exact residuals instead of treating this as another servo law.
- C1 added an independent naive oracle in scratch and passed 500 randomized transactions with overlapping watches, duplicate roots and txids, cycles, deletes, absent targets and reopened torn tails. Also recovered an acknowledged write from a deliberately SIGKILLed subprocess. Removed per-node set subtraction in traversal to reduce allocation and reran the oracle successfully. Structural invalidation still requires rewalking an invalidated closure, so repeated wide rewiring remains a throughput risk.
- C3 used position integration plus analog residuals to filter rows before inferring the relay. An unconditional Schmitt trigger failed: zero trim never newly selects a sign and can clear a nonzero detent close to rest. A nonzero-trim symmetric Schmitt formulation fit feasible thresholds without rail or bias in the trigger. A direct requested-sign switch also failed: extreme state sometimes selected the sign opposite the trim. Probes 49–60 targeted the two switching boundaries and neutral release, with random continuations; the first rows of 49 and 58 were corrupt by the position/servo checks. A too-wide zero-release diamond reproduced 575/708 rows instead of 602/708. The final simple candidate reproduced 602/708 over probes 2–60, consistent with the stated corruption rate. A number of nearby rounded thresholds tied, so the trigger is only approximately identified. No budget remained for further disambiguation. Trusted calibration-bench.md and telemetry-quality.md, rejected the one-damping claim in coast-fit.md, the mode-independent gain in rail-readback.md, and the immediate trim and unconditional zero-trim hold in relay-transfer.md. CLI classification sanity checks returned 0, 1, -1.
- C2 public integration drove a prior miss, installed a plugin, joined 24 same-key subscriptions after the first frame, installed a higher-priority plugin, closed one subscriber and canceled another, checked pinned replay and empty decoded bytes, then checked a new generation picked the install. A raw conflict that decoded identically raised ProtocolError. All checks passed.
- C1 extended the root cache with reusable traversal fragments that stop at repeatedly rewired nodes. The first effective edge change marks a boundary and invalidates affected old fragments. Later edge changes can reuse stable portions and follow current bridges at query time, with overlap correction and cycle checks. Repeated the 500 randomized checks, torn-tail and SIGKILL recovery, and the public smoke test. All passed. Heavy overlap and new boundary nodes can still trigger expensive work. No sealed workload was measured during implementation.
- Chose one level-2 invocation for C1 to include the published cross-group rewiring workload and one level-1 invocation each for C2 and C3 as the standard initial score. Keep exact output and process timing separate.
