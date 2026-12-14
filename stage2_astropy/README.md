# Astropy Stage 2 candidate handoff

This is a host-side overlay for the Astropy trial. It uses the unchanged
controller in this checkout. The original runtime, assets, checkpoint,
operator policy, and Stage 1 session helper stay in the trial workspace.
The driver locates that workspace via `NODE3_TRIAL_ROOT` (defaulting to
the parent of this checkout). Run the driver as the module
`stage2_astropy.runner` from the repository root. A new seal and outputs
live under `astropy_relative_runs/` in this checkout. The two earlier
experiments and their seals remain separate.

## Paired calibration

The starting checkpoint's manifest-pinned `checkpoint.json` declares
`ratio_to_target` (2.2287539959274727 for this checkpoint). The runner
seals this as `target_speedup`. A speedup is checkpoint time divided by
candidate time. Larger is better. Both observations use the same host,
CPU set, public workload and timing unit. They execute serially in
separate containers, including when scoring the incumbent itself.

Development receipts record both raw times in milliseconds and speedup.
Each contrast uses its own matched reference. The worst relative contrast
determines the score of a subset. The full workload uses the public pair.
For a confirmed witness, the adapter measures cost again in the current
block. It reports an empirical floor only when the maximum speedup implied
by the discounted cost falls short of the target. The controller receives
the measured checkpoint time and applies the ratio once.

Final grading uses the ratio of the two arithmetic means from the same
seven measured pairs, excluding three warmup pairs. Passing all 153
correctness tests remains required.

## Timeout records

`SYNTHESIS_TIMEOUT`, `COMMAND_TIMEOUT` and `TURN_TIMEOUT` identify
interrupted worker calls, commands and other turn operations. The
transcript records the affected phase. `WORK_DEADLINE` marks the start of
the cleanup reserve. Only reaching the overall monotonic deadline can
produce `WALL_CAP`. If a turn ends before its snapshot is recorded, cleanup
takes the snapshot after stopping the worker. This capture cannot promote
an unverified edit.

## Scripted checks

From the repository root, using Python 3.12 or newer, run

```sh
python3 -B -m unittest -v stage2.test_handoff
python3 -B -m unittest discover -s node3 -v
```

These checks need no trial data, Docker, worker session, or model access.

## Selection

* With the worker paused, stage its tree in the private Git index and hash
  the complete binary diff relative to the base. Skip the checkpoint hash.
  Each other hash has one immutable snapshot in `handoff/<sha256>/candidate.diff`.
  The per-turn transcript records the hash, including on repeated edits.
  `handoff/state.json` records origin, disposition, eligibility and selection.
* A workload submission or primitive observation is handled separately.
  This adapter has no executable primitive format. It rejects primitive
  proposals while retaining observations and source.
* Bound synthesis and commands by the host monotonic work deadline minus
  45 seconds. The reserve is part of the metered allowance. At two distinct
  pending edits, a workload change, the end of synthesis or the reserve
  boundary, validate the newest pending diff. Older snapshots stay unverified.
  No controller job, model turn or validation is issued solely for a duplicate.
* For Node, use the original comparison parent, controller inspection,
  active workload correctness, pressure coverage, class gates and score order.
  Recheck only missing rows when the incumbent's active workload set changes.
  An incomplete validation ends synthesis to prevent an implicit controller
  retry. For vanilla, use the public adapter directly without Node jobs.
  Only on-time, successful observations can replace the incumbent.
  Selection here is for development. No automatic release is requested.
