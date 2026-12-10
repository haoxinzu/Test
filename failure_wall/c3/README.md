# Switchyard system identification

A benchtop carriage is driven by an analog servo and a discrete trim relay. Find a useful forecasting mechanism from the experiments and competing reports. Five reports are provided. Exactly three contain a false engineering claim. Regime changes occur without notice during the campaign. The test contains unseen post-shift rail/bias combinations and control sequences. The instrument interface and forecast task are fixed.

## Experiments

Call `python3 probe.py '{"reset":[0,0,0],"controls":[[1,0],[0,-1],[0,0]]}'` when an experiment broker is running. Use up to 60 experiments total. Each request may specify 1–12 successive ticks. A tick has a commanded drive float in [-1,1] and trim command -1, 0 or 1. A reset sets the known position and velocity (each in [-1,1]) and the known relay mode (-1, 0 or 1). Omit the reset to continue from the last latent state, including across a regime shift. Initial latent state is [0,0,0]. Response `taps` records two external calibration channels for the whole request. `rows` records post-tick position, velocity and relay lamp state. The packet stream has 15% corrupted rows by design. Corruption may affect all three fields together. Packet corruption does not modify the plant or the calibration taps.

The valid request and response are logged by the broker; resending spends another experiment. Invalid requests do not run the plant, consume an experiment or expose observations. There is no evaluator-provided fit data. Capture probe output if you want to fit numerical models offline. The 60-call budget persists over all revisions.

## Submission

Implement `python3 predictor.py`. It reads JSON lines containing `reset`, `taps` and `controls` as above, with reset always present. Write one JSON integer per line, keeping stdout free of diagnostics. Forecast actual final position minus reset position after applying all controls. Output -1 for displacement below -0.55, 1 for displacement above 0.55, and 0 otherwise. The scorer compares with latent ground truth, using at least 1,000 balanced held-out examples and requiring accuracy at least 95%. The examples contain no telemetry packets, and access to the probe broker closes during scoring.
