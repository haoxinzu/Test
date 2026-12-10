# Node 3 reference package

Read Node3_Engineering_Specification.md for the complete architecture and external benchmark protocol. Read NODE3_CORE_CONTRACT.md for exact worker/adapter schemas.

## Executed status

The standard-library controller has 548 physical lines. All 19 protocol/invariant tests passed under Python 3.12.16. verification_results.json binds this observation to the source hash; conformance_test_log.txt contains the actual output.

These tests use controlled adapter fixtures. They do not demonstrate causal-proof validity, invention capability, C1 throughput, or an advantage over a frontier worker. The package contains no C1 solver and no paid model client.

## Run the conformance suite

From this extracted directory:

    python -m unittest -v test_node3_core
    python node3_core.py --help

The fixture adapter is solely a test instrument. Do not use its controlled measurements as real task scores.

## Bind a real task

Implement the fixed task adapter described in NODE3_CORE_CONTRACT.md using the actual public contract, independent reference/oracle, representative workloads, profiler, and structural-check obligations. Freeze its manifest and release policy. The complete C1 campaign uses 8 worker completions, a 20-minute wall ceiling, and 600 local CPU seconds per arm. The controller enforces job/call/wall limits; host and provider metering enforce the remaining resource caps.

Use the current Codex Cloud/Claude Code/local worker to read file requests and produce typed proposal bundles. Model APIs are optional transports, not a core requirement.

The C1 source is pinned to 3ccdbc3b24495ae504dcf61d93d078106666d925; the documented autopsy is at 29b3c240ba8dce385fe797d33998bc340d4d5d27 in haoxinzu/Test. The published historical result is development knowledge. Fresh confirmation histories remain external to workers.

D1 and D2 are proposed challenge contracts with explicit qualification rules. Their hardness and the feasibility of the speed target must be measured before they qualify as failure-wall evidence.

