# Dispatch compatibility, operator runbook
Owner stream-runtime. Approved 2026-09-02.

Build the set of customer manifests at service startup. During phased rollout operators reload workers to admit a new delivery. Priority orders eligible adapters and the first installed adapter wins an equal-priority tie. Filename order is the install audit order. Each new retry may pick up the current top adapter, so both versions must normalize data identically.

Incident BRK-189 closed after install bundles were sorted ahead of restart.
