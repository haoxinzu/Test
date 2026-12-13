# Astropy Stage 2 candidate handoff

This is a host-side overlay for the Astropy trial. It uses the unchanged
controller in this checkout. The original runtime, assets, checkpoint,
operator policy, and Stage 1 session helper stay in the trial workspace.
The driver locates that workspace via `NODE3_TRIAL_ROOT` (defaulting to
the parent of this checkout). Run the driver as the module
`stage2_astropy.runner` from the repository root. A new seal and outputs
live under `astropy_handoff_runs/` in this checkout. The previous seal and
results are never used as output paths.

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
