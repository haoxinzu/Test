# Node 3 pressure patch

Read Node3_Pressure_Patch_Report.md for the mechanism, adapter migration, and exact C1/D1 experiment plan.

The core is 596 physical lines. Run:

    python -m unittest -v test_node3_core test_pressure_gate

The 19 original test-method bodies are unchanged; shared fixtures now contain an explicit pressure policy and controlled attestations. There are 23 new release-gate tests. Fixture scores are scripted protocol data, not AI benchmark results.

node3_pressure.patch applies against the earlier 548-line reference controller (base SHA-256 b44323d249fe48804b586533e46aa9b636e07c212cc31d17ee304f18dd9376d1). Verify the hash and use git apply --check before applying it to an existing checkout. The package also contains resulting source files.

The new gate fails closed without release_policy.pressure. Start a new frozen experiment configuration; do not mutate an existing pinned task manifest. pressure_policy.example.json is only a schema example: the real trusted adapter must bind its predicates to measured bounds, controls and semantic effects. It must implement the new evaluate pressure_policy payload and return bound pressure attestations.

A forced pressure job accepts one workload bundle, which can contain all factorial cases and contrast trials. Budget exhaustion or an explicit pause is permitted but is not successful release. Complete current-artifact coverage may permit early release before job eight.

The package contains no C1 solver, no sealed evaluator and no model/API client. C1 re-run and D1 qualification are not executed here.

