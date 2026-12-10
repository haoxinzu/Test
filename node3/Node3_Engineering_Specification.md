# Node 3 — Structural invention through representation competition

## 1. Executive core and evidence status

**Node 3 makes the unit of search an executable structural bet: a program, the representation commitments causing its work, an invariant permitting different work, and an experiment capable of disproving the claimed advantage.** Measurements change which commitments remain admissible. The next proposal must escape a rejected commitment, demonstrate a different work structure, and survive adversarial workloads that attack its new assumptions.

The capability hypothesis is specific: spending a bounded search budget on experimentally distinguished representations will find robust algorithms more reliably than spending that budget on unrestricted frontier-agent retries. This is **PROPOSED**, not a demonstrated capability phase transition. The accompanying standard-library reference controller is **548 physical lines**, including comments and blank lines. **OBSERVED: 19/19 protocol/invariant tests passed** under Python 3.12.16. Those tests use controlled protocol fixtures; they are not invention, timing, or C1 benchmark results. No Node 3 frontier-worker comparison was executed.

### Verified grounding

The GitHub connection now resolves vanilla-frontier to **29b3c240ba8dce385fe797d33998bc340d4d5d27**, whose parent is frozen solver **3ccdbc3b24495ae504dcf61d93d078106666d925**. Both the autopsy and the frozen C1 implementation were accessed. The repository's own first-run record reports:

| Challenge | Documented outcome | Interpretation for Node 3 |
|---|---:|---|
| C1, level 2 | 0.7184926712× reference throughput; 17.110581797 s candidate versus 12.293827621 s reference median | Correctness survived; the representation's intended reuse did not deliver the target |
| C1 correctness | 528 crash episodes, 160 concurrent writes, 192 concurrent snapshots, 1,600-node cycle passed | Preserve these obligations while changing computation |
| C2, level 1 | 12/12; evaluator invocation 0.202920086 s | Do not rebuild a large provenance framework to address an already-passed task |
| C3, level 1 | 1193/1200; 60/60 probes; evaluator invocation 0.160606906 s | Do not replace the current mission with another synthetic discovery simulator |

Sources: [pinned autopsy](https://github.com/haoxinzu/Test/blob/29b3c240ba8dce385fe797d33998bc340d4d5d27/failure_wall/VANILLA_AUTOPSY.md) and [frozen implementation](https://github.com/haoxinzu/Test/blob/3ccdbc3b24495ae504dcf61d93d078106666d925/failure_wall/c1/engine.py). These are **DOCUMENTED external results, not rerun measurements in this work**.

Two qualifications preserve the meaning of the evidence. The autopsy reports a pre-freeze filename-listing deviation, so that historical run is not certified strictly blind. Its 740/50,000 cache hits are a replay of recency alone with invalidation disabled, not an instrumented hit count from the scored process. Exact timing attribution is explicitly unmeasured. The source does confirm a 128-entry limit, exact-start-path keys in both root and fragment caches, traversal-set assembly, overlap correction, and invalidation on structural changes.

This makes the missing mechanism concrete: the solver checked correctness but did not run a representative experiment that could falsify its reuse assumption before freezing.

### What is substantively different from a retry loop

Node 3 enforces four operational rules:

1. An applicable checked cost exclusion removes a class of proposals from further budget allocation; a weaker empirical quarantine can be reopened by contrary evidence.
2. Renaming a data structure does not count as a new paradigm. The exact artifact must demonstrate its claimed structural difference.
3. A newly validated counterexample immediately revokes affected acceptance and updates the frontier.
4. A remembered primitive counts as transferred knowledge only when its executable operator is actually invoked and validated on an excluded consumer.

A generic programmable harness can implement these rules. There is no computability-level non-reduction theorem, and claiming one would be false. The claim is an algorithmic difference from unrestricted retry: the search space, admissibility rules, experiment selection, and transferable operators change. If an equally resourced conventional agent implements the same behavior or matches the results, Node 3 has no demonstrated advantage.

## 2. Three competing architectures

| Architecture | Search object and update rule | Best property | Structural weakness |
|---|---|---|---|
| **A. Profiler-driven paradigm exit** | Causal cost model; reject representations whose obligations exceed the target | Stops spending on demonstrably insufficient changes | A profile can be misread as a proof; uncertain cost models can exclude good directions |
| **B. Quality-diversity representation search** | A portfolio indexed by observed sharing, ownership, amortization, and materialization behavior | Preserves alternatives that initially lose but have different scaling | Labels can masquerade as diversity; many niches can still contain the same algorithmic idea |
| **C. Program–workload co-evolution** | Candidate programs and legal workloads that expose their particular cliffs | Finds failures absent from an easy public test suite | Can optimize pathological but unavoidable work, or alternate between brittle specialists |

**Selection: use C's adversarial loop, constrained by A's conditional exits and B's measured structural diversity.** These are three relations on the same structural-bet object, rather than three separate agents with competing objectives. A bet's invariant generates its adversary; the adversary's counterexample generates an escape obligation; a replacement bet must discharge that obligation.

This composition must be compared with serious prior art. AlphaEvolve already performs evaluator-guided evolutionary code modification; FunSearch already combines executable proposals with evaluators; MAP-Elites maintains diverse high-performing solutions; POET co-evolves challenges and solutions. None of those basic ingredients is claimed as newly invented here. The testable addition is the explicit coupling of causal commitments, checked or revocable exclusions, artifact-bound structural discriminators, and executed transfer operators.

Primary sources accessed: [AlphaEvolve](https://arxiv.org/abs/2506.13131), [MAP-Elites](https://arxiv.org/abs/1504.04909), [POET](https://arxiv.org/abs/1901.01753), and the [FunSearch authors' system description](https://deepmind.google/blog/funsearch-making-new-discoveries-in-mathematical-sciences-using-large-language-models/).

## 3. Complete lean architecture

### 3.1 One state, six objects

The target state is:

    S = (K, F, X, W, P, b)

| Object | Required contents | Purpose |
|---|---|---|
| K: contract | Observable semantics, target, resource domain, pinned instruments, permitted actions | Prevent an optimization from changing the problem |
| F: structural bets | Source artifact, parent, commitments, invariant, saved/introduced work, cost prediction, falsifier, real receipts | Compete over representations rather than prose |
| X: exits | Scope, causal restrictions, lower-bound argument or empirical evidence, checker, reopening condition | Turn failure into a constraint on subsequent search |
| W: witnesses | Legal operation history or generator, independent oracle, minimized mechanism witness, cost signature | Attack assumptions and retain learned cliffs |
| P: primitives | Executable recognizer/operator, applicability obligations, cost prediction, positive and negative tests | Make previous invention change future computation |
| b: budget | Worker usage, tool calls, local CPU/wall/RSS, stop state | Bound initiative and make comparisons auditable |

Persistence is one state file plus source/workload artifacts and measurement receipts. No SQLite service, embedding index, generalized knowledge vault, persona file, or distributed orchestration service is required. Source files and JSON are transport and storage formats, not the architectural ontology.

A structural bet is:

    B = (program, commitments, invariant, removed_work,
         introduced_work, predicted_scaling, discriminator, falsifier)

Every candidate must identify both the work it removes and the maintenance debt it introduces. “Use a better cache” is incomplete. “Share this computation across these consumers, under this equality condition, with this invalidation obligation” is testable.

### 3.2 Telemetry → obligation → conditional exit

The controller requests real experiments; a worker proposes explanations. A task adapter supplies trusted contract checks, reference answers, timing, and instrumentation. It does not contain the intended winning algorithm.

**Step 1 — Establish the deficit.** Freeze source, workload, environment, and timer scope. Check correctness. Measure uninstrumented end-to-end performance separately from profiling. Count preprocessing, updates, maintenance, queries, and I/O according to the public contract.

**Step 2 — Observe work, not just hot functions.** Collect quantities such as traversed objects, duplicate computations, invalidated entries, bytes allocated/moved, dependency span, and serial I/O. Associate events with request owner, reuse key, dependency version, and affected output where instrumentation permits. Candidate-supplied counters are hypotheses unless checked by independent instrumentation.

**Step 3 — Perturb the suspected cause.** Vary consumer multiplicity, overlap, churn, locality, lifetime, and update/query ratio independently. Hold semantic output size and unrelated costs fixed where possible. An ablation asks whether removing the alleged cause removes the measured cost. A scaling fit is evidence for a model, not a theorem.

**Step 4 — State the obligation.** Separate required observable work, repeated equivalent work, maintenance amplification, and unavoidable output. Propose an invariant that would allow some repeated work to disappear while preserving the contract.

**Step 5 — Issue one of three statuses.**

| Status | Meaning | Scheduler consequence |
|---|---|---|
| MEASURED_FAILURE | This artifact misses the target on this workload | Diagnose or replace |
| EMPIRICAL_QUARANTINE | Controlled evidence makes more local tuning unattractive under the remaining budget | Suspend ordinary retries; allow scoped reopening/retest |
| CHECKED_CONDITIONAL_EXCLUSION | A precise class restriction and checked argument imply a bound incompatible with the target | Require a verified escape from at least one causal premise |

A full class certificate names the class's retained information, allowed sharing, update semantics, amortization horizon, workload family, operation model, proof/checker, and membership evidence. A generic Python controller cannot derive arbitrary program lower bounds. The reference implementation checks structured certificates and arithmetic; semantic membership and any proof of a general lower bound remain explicit checker obligations.

**C1 gives an immediate, useful change-set bound.** Using the exact documented score:

    required acceleration over incumbent = 10 / 0.7184926711934179
                                         = 13.9180264475
    allowed unchanged fraction = 0.7184926711934179 / 10
                               = 0.0718492671

Thus a proposed edit leaving a stable lower-bound floor above **7.1849% of incumbent time** cannot reach 10× reference, even if all affected work becomes free. This excludes that edit scope under the floor assumptions. It does not prove every implementation called “per-root caching” impossible.

A stronger abstract argument is conditional: if a representation independently revisits s necessary elements for each of r consumers, forbids sharing across consumers, and an invalidation forces fresh examination, it incurs at least r·s element obligations for that sweep. Escaping the bound requires breaking a premise. The law is about duplicated obligations, not graphs specifically.

For timing, avoid summing overlapping costs. A defensible model is a maximum of resource floors—work/rate, bytes/bandwidth, critical path, required output—not an unchecked sum of profiler percentages. A measured rate is an empirical estimate, not a physical upper bound.

### 3.3 Orthogonal generation as executable escape obligations

Each rejected class produces a clause:

    escape = negate at least one named causal commitment

The scheduler enumerates small minimal hitting sets across applicable clauses. A hitting set is an **escape contract**, not a solution. For example, one branch must remove consumer-specific ownership; another must eliminate eager intermediate materialization; a third must move maintenance to an amortization unit whose validity survives the witnessed change.

The worker realizes that contract in unrestricted native code. It may introduce a new representation coordinate. No answer DSL or named C1 algorithm is supplied.

Generic moves include:

| Move | Question it forces | Counterexample to seek |
|---|---|---|
| Change equivalence | What requests/states are indistinguishable for the required observable? | A merged pair requiring different answers |
| Transpose an index | Should dependencies be owned by producers, consumers, changes, or outputs? | Opposite skew that makes maintenance explode |
| Factor invariant and residual | Which expensive part survives a change? | A legal change making the residual as large as the whole |
| Move amortization boundary | Can work be shared across queries, transactions, versions, or phases? | Ordering that destroys reuse or violates latency |
| Change algebra or layout | Can a law or physical representation eliminate repeated operations or movement? | A violated law or conversion cost dominating the gain |
| Search certificates | Can a smaller witness establish the required answer? | A case where the witness is insufficient |
| Select by regime | Can a cheap observable choose between complementary representations? | Selector error, oscillation, or switching overhead |

**The novelty gate is mechanical but scoped.** A proposed family remains UNCONFIRMED_DIVERSITY until an external instrument confirms a discriminator on the exact source artifact and workload scope. A causal escape additionally requires the checker to attest the negation of the named commitment. Different labels, a different runtime, or a different hash alone do not satisfy that obligation.

The controller can prevent cosmetic variants from being credited as orthogonal discoveries. It cannot guarantee that a worker invents a useful new paradigm. Failure to produce an admissible alternative is recorded as a search failure.

A fresh branch receives the contract, measured obstruction, and counterexamples without incumbent source; a repair branch may inspect the incumbent. Both consume the same campaign budget. This reduces anchoring without depriving the baseline of information or artificially forbidding ordinary optimization.

This source-filtered branch is target campaign policy. The reference controller currently emits all candidate artifact records; its packet builder must be filtered to run the source-withheld variant. The mandatory escape-parent gate is implemented: a worker cannot bypass an outstanding frozen obstruction by declaring a new root candidate. Here parent denotes the comparison incumbent, not an obligation to inherit its code.

### 3.4 Adversarial workload co-evolution

A worker or executable mutator proposes legal histories. The trusted adapter validates the history, obtains reference answers, checks correctness, and only then times the candidate. Workload generation never contributes imagined results to the measurement archive.

The adversary's objective is comparative regret and a distinct cost mechanism, not maximum raw slowness:

    regret(program, workload) =
      log(time(program, workload) / best_correct_comparator_time(workload))

Two timeouts or a wrong comparator provide no usable regret estimate. Fixed bounds on input size, output size, memory, and permitted operations prevent an adversary from “winning” by demanding unavoidable enormous output.

The loop:

1. Select a disputed structural commitment.
2. Generate valid inputs on which competing cost models predict different observable work.
3. Run both the candidate and the independent reference.
4. Retain a correctness failure, resource cliff, or repeated measured work inflation.
5. Reduce the input while preserving validity and the same failure mechanism.
6. Perturb its neighborhood and scale independent dimensions to reject timer accidents.
7. Immediately refresh affected candidate acceptance and escape obligations.
8. Test every contender against witnesses discovered against other contenders.

The active selection corpus can be small. All saved legal regression witnesses remain eligible for mandatory pre-release replay; an active-corpus cap must not erase known failures. Frozen external confirmation uses fresh cases that were never used to select a candidate.

### 3.5 Executable structural memory

A primitive contains:

    recognizer(contract, telemetry) -> bindings or inapplicable
    operator(bindings, source_interface) -> executable transformation/module
    obligations(bindings) -> tests or proof checks
    cost_prediction(bindings, workload_shape) -> falsifiable relation
    adversary(seed, scale) -> legal challenge
    scope, version, artifact identities, successful and failed applications

It may be a native reusable component, code-generation pass, verified rewrite, or workload generator. It is not counted as executable memory when it is merely a paragraph added to a prompt.

Admission requires an excluded consumer that actually invokes the operator and passes correctness plus fresh performance checks. Transfer is measured against Node 3 with that primitive disabled, under equal budgets. Mining and validation costs are charged or reported separately as amortized and unamortized costs. Failed reuse narrows applicability or retires the primitive.

This is how memory improves invention without becoming a general-purpose archive project.

### 3.6 Proactivity, stopping, and release

State changes trigger work: a missed target triggers diagnosis; a new contradiction triggers immediate revalidation; an excluded class triggers an escape contract; uncertain structural claims trigger a discriminating experiment. No persona instruction is required to keep these transitions active.

Quiesce when the target is validated, the authorized budget is exhausted, no admissible experiment remains, or the operator pauses. Budget exhaustion returns the best validated artifact with an explicit unmet target; it does not fabricate a proof or continue indefinitely.

Release requires correct contract behavior, resource compliance, all retained regression witnesses, an artifact-matched measurement record, and a frozen external evaluation. Passing internal development tests is never relabelled as passing a held-out evaluator.

### 3.7 Universal worker and instrument boundary

Workers propose candidates, workloads, and primitives. They cannot submit accepted scores or select arbitrary trusted commands. The controller issues a versioned file packet; a worker returns a typed response with the request identity, source-file hashes, structural commitments, and predictions. A fixed operator-owned adapter receives a nonce-bound request and returns measured outcomes.

The reference controller exposes:

    python node3_core.py init TASK.json RUN
    python node3_core.py next RUN
    python node3_core.py submit RUN RESPONSE.json
    python node3_core.py evaluate RUN CANDIDATE_ID WORKLOAD_ID
    python node3_core.py status RUN
    python node3_core.py quiesce RUN

The supplied protocol document describes the additional quarantine/release commands and exact payloads. In Codex Cloud, the existing worker reads the emitted request and writes its response; no nested paid model call is necessary. Claude Code, a local model, or ChatGPT file-drop can use the same files. Optional API adapters are transport changes only.

A task adapter provides public semantics/oracles, lawful workload execution, profiling, structural inspection, and validation. It must not hide a hand-specified winning representation. The task's existing compiler, fuzzer, profiler, and grader are external instruments; their source is not included in the under-600-line invention-core claim.

The core directly enforces its file-worker dispatch count, adapter-call ceiling, wall deadline, artifact limits, and stop state. Exact local CPU, descendant-process memory, token usage, and hidden grader isolation require the host runner. A same-UID Python process is not a non-bypassable security sandbox. Instruments and authoritative state must be protected from candidate writes for adversarial guarantees.

**Executed bridge boundaries.** The core enumerates escape commitment sets, enforces scoped discharge, invalidates stale jobs, retains a Pareto frontier and structural niches, supports executed primitive validation/reuse, replays all known witnesses, and delegates the declared release aggregation to a pinned trusted adapter. It does not synthesize causal proofs or provide C1's instrument adapter. Its initial workload heuristic is target deficit (target × best-frontier-time / reference-time − 1), rather than the Tier A log-comparator regret above. Outside mandatory escape jobs it uses a small fixed proposal-kind cycle. Automatic stopping on target/no-useful-experiment and source-filtered branches are target policy hooks; the implemented hard stops are explicit pause and budget exhaustion. These limits are exposed rather than counted as completed capability mechanisms.

### 3.8 Tier A, Tier B, and decision provenance

Tier A is a semantic contract over program artifacts, causal commitments, independent experiments, conditional exclusions, and executable transformations. It assumes no particular physical substrate or model vendor. No universal optimum substrate is asserted.

Tier B is the supplied Python/standard-library controller, as requested for Codex Cloud. Python is a bridge constraint, not the claimed optimal representation medium. Generated candidate implementations may use whatever the task contract equally permits both arms.

| Consequential decision | Functional reason | Rejected default / observable tradeoff |
|---|---|---|
| Structural bet as search unit | Couples an implementation with a causal claim and falsifier | Code-only evolution can keep selecting variants of the same failed assumption |
| Conditional exclusions | Converts a target deficit into restricted future allocation | Blanket bans on named algorithms are unsound |
| Minimal escape sets | Generates distinct obligations from the actual failures | A fixed menu of popular algorithms preloads answers |
| Measured structural niches | Preserves different work-sharing mechanisms | Self-reported paradigm names invite cosmetic diversity |
| Relative-regret adversaries | Exposes avoidable cliffs under fixed task bounds | Absolute slowness rewards impossible or output-dominated cases |
| Executable transfer | Makes retained knowledge change later computation | Text memory alone does not demonstrate transferred capability |
| Small state plus artifacts | Preserves experiments and reproducibility | A generalized database is not required for this search loop |
| File protocol, pinned adapter | Works across workers with no API dependency | Vendor-specific tool APIs do not define the invention semantics |

Numerical budgets and acceptance margins below are preregistered experimental policy, not facts about absolute optimality. Consequential choices are tied to tests; popularity is not their justification.

## 4. Exact verification protocol

### 4.1 C1: pin the implementation and preserve the contract

Use the frozen solver commit, not a moving branch, as the starting artifact in both arms. Pin the public API/contract and the evaluator separately. Do not place evaluator source, old private evidence, or hidden seeds in either solver workspace.

The [public C1 contract](https://github.com/haoxinzu/Test/blob/3ccdbc3b24495ae504dcf61d93d078106666d925/failure_wall/c1/README.md) requires atomic idempotent transactions, fsync-on-ack durability, snapshot consistency, distinct-node reachability through cycles, absent-target behavior, and wildcard/negative-watch semantics. These remain hard gates.

There are two evaluation lanes:

- **Historical replay:** rerun the pinned solver and Node 3's frozen candidate under the original level-2 evaluator. This tests compatibility with the documented wall; its published workload is now development knowledge.
- **Fresh confirmation:** use the same public semantics with reserved legal histories, sizes, update schedules, alias/overlap structures, and topology changes. Historical replay alone is not a blinded generalization result.

Node 3's first diagnostic experiment should separate four possible causes: exact-key reuse failure, repeated equivalent traversal, invalidation amplification, and overlap/maintenance overhead. Vary request aliases and sharing separately; change pivot reuse versus fresh pivots; distinguish value changes from structural changes; measure unprofiled time and work counts. These experiments test the causal explanation without supplying the solution.

For the supplied frozen artifact, an instrumented adapter can observe cache lookups/evictions, calls and visited-set sizes from _walk, fragment assembly/overlap work, invalidation counts, and fsync latency. Keep this instrumentation separate from release timing. Future candidates expose equivalent observable work through their own checked instrumentation; function names are not a core schema. A structural claim with no reliable discriminator remains unconfirmed rather than being converted into a theorem.

For the next generation, require at least three observed work structures that break the diagnosed commitment. An illustrative set of escape obligations is changing who owns reusable work, changing what equivalence shares it, and changing when invalidation/maintenance is paid. The worker must invent and implement the actual algorithm.

The success gate remains **at least 10× the original durable reference**, with all correctness, crash, concurrency, and watcher semantics intact. Also compare with the best equal-budget multi-retry vanilla result. A win over a weak naive reference alone does not establish invention superiority.

### 4.2 Two additional algorithmic/systems challenges

These are complete proposed contracts, not claims that vanilla has already failed. They are independent of graph reachability.

#### D1: Retroactive temporal reconciliation

**State and API.** Sales are tuples (id, key, event_time, integer_quantity); prices are (id, key, effective_time, integer_price). IDs are unsigned 64-bit, keys unsigned 32-bit, times in [0, 2^31), quantity/price in [-10^6, 10^6]. Arithmetic is exact. An upsert replaces an ID including key/time; retracting a missing ID is a no-op. Sales and prices have separate namespaces.

commit(base_snapshot, operations) executes 1–8 ordered operations and creates an immutable snapshot. Any retained snapshot can be a branch base; at most 16 are retained. A retired/missing handle is an error with no mutation.

summary(snapshot, lo, hi, keys) returns exact revenue, live sale count, and unpriced count over [lo, hi), either all keys or a sorted unique list of at most 16. A sale uses the latest live price at or before its event time, breaking equal-time ties by largest price ID. No price means zero revenue and one unpriced sale, even for zero quantity.

**Stress.** Retroactive correction/deletion, restoration of an earlier effective price, late arrivals, hot-key skew, overlapping/narrow/empty intervals, alternating phases, and independently corrected branches. Output is three integers, so materializing all rows is not mandatory output work.

**Reference.** Direct immutable snapshot replay, per-sale price lookup, full query scan. Independently cross-check small cases with a second implementation. Precompute large expected results outside candidate timing.

**Initial scale grid.** 4,096; 16,384; 65,536; 262,144 sales; prices = sales/8; keys = sales/32. Each history has 384 commits, one summary per commit, and 32 historical queries. Four strata cover stable prices, 90% sales on 1% hot keys with retroactive deletion, 32-commit alternating phases, and branch-specific corrections. Boundary cases are public.

#### D2: Persistent editable record-stream analysis

**State and grammar.** A byte document contains zero or more records: quoted field, comma, canonical integer, LF. Quotes within fields are doubled; all other bytes including LF and NUL may occur in a field. Integer syntax is 0 or optional minus followed by nonzero digit and digits; magnitude at most 10^9. Plus signs, negative zero, leading zeros, and missing terminal LF are invalid. Empty document is valid.

commit(base_snapshot, splices) applies 1–4 ordered in-bounds splices with offsets relative to the current intermediate result, returning an immutable snapshot. At most 16 snapshots are retained. Documents may be invalid: summary must return the deterministic first grammar error and byte offset, or EOF/unfinished state. Valid summary returns record count and exact integer sum.

row returns decoded payload length, first/last at most 64 bytes, and integer. locate maps a byte offset to record index, row start, and offset within row; EOF has a specified terminal mapping. read_range returns exact bounded bytes. Timed reads are at most 128 bytes, with a public API maximum of 64 KiB. On invalid documents row/locate return the same parser error; raw read_range remains defined.

**Stress.** One-byte and large splices; quote runs spanning fragment boundaries; distant edits changing parsing context; invalid-to-repaired documents; repeated fragments; old snapshots; prefix/middle/suffix phase changes. Initial sizes are 1, 4, 16, 64 MiB, mixed short and up-to-64-KiB payloads, 128 commits/history, a summary plus four bounded queries per commit, and 16 historical queries.

**Reference.** Full-rescan deterministic parser and direct immutable byte snapshots; independently cross-check valid cases with a standard parser plus canonical-integer checks. Use zero-based row indices and byte offsets. Validate API arguments before parsing. An out-of-range splice rejects the entire transaction; the base snapshot remains unchanged. Insertions are capped at 64 KiB per splice; workloads must respect the frozen document-size ceiling. read_range permits zero length, never reads past EOF, and remains available on malformed documents.

The exact reference scanner has START, FIELD, AFTER_QUOTE, INT_START, INT_SIGN, INT_ZERO, and INT_DIGITS states. START accepts EOF or a quote; FIELD accepts any payload byte and moves to AFTER_QUOTE at a quote; AFTER_QUOTE accepts another quote as one payload quote or a comma to INT_START. INT_START accepts zero, minus, or a nonzero digit. INT_SIGN requires a nonzero digit. INT_ZERO accepts only LF. INT_DIGITS accepts digits within the magnitude limit or LF. LF in INT_ZERO or INT_DIGITS completes a record and returns to START. Any other byte is the first error at that byte's offset; a digit exceeding the magnitude bound errors at that digit. EOF outside START is an unfinished-state error at document length. Report errors as (state, byte_offset, kind), with kind unexpected, range, or unfinished. A valid row occupies the half-open byte interval through its terminating LF; an offset at the next row start belongs to that next row. EOF maps to (record_count, document_length, 0). For a frozen initial size N, legal histories cap each document at 2N bytes. These states define the oracle, not a required candidate representation.

**Design repair.** The initial draft asked for a fresh whole-document SHA-256 after every splice. That would add unrelated mandatory cryptographic work after prefix changes. It was removed before any run or freeze. Complete reconstruction can be an explicitly untimed, equal-cost correctness audit; the timed task measures parsing/state organization rather than compulsory full-document hashing.

### 4.3 Qualification and holdouts

For each new task, use two public pilot histories per size/stratum. Select the largest grid size whose direct reference finishes within a published calibration ceiling; start with 2 CPU seconds median over three repetitions and 768 MiB RSS, reducing size by factors of four if necessary. Log changes. This is an executable initial policy, not a claim those sizes or targets have been measured feasible.

Run a full-budget multi-retry vanilla pilot. A task qualifies for the requested failure-wall study only if vanilla fails correctness or remains below 2× on the preregistered pilot aggregate, and an independent feasible witness or calibration establishes the target is attainable under the same contract. A 2–10× result does not meet the requested qualification. If no task qualifies, report that failure rather than assert a wall.

Freeze task semantics, scale, resource ceilings, scoring, and algorithm before confirmation. Reserve fresh contents and entire combinations of known stress factors, not merely different random seeds. The initial final matrix is three sizes (N/4, N/2, N) by four strata, with a separately implemented legal-history generator and oracle checks.

Challenge selection against a baseline must be disclosed. Once frozen, a conventional success is a valid result; it is not permission to increase difficulty.

### 4.4 Equal-budget controls

**Mandatory arms:**

1. Multi-retry vanilla frontier worker, allowed to profile, fuzz, retain alternatives, and rewrite the entire solution.
2. Node 3 using the same worker identity, reasoning configuration, source access, tools, and initial evidence.

Add an evaluator-guided evolutionary portfolio control if resources permit. It retains diverse candidates and mutates/recombines using the same measurements, without Node 3's conditional escape mechanism. This is a specified evolutionary control, not a claimed reproduction of proprietary AlphaEvolve.

Initial per-arm campaign budget:

| Resource | Ceiling |
|---|---:|
| Worker proposal completions | 8 |
| Total input tokens, if provider metering exists | 128,000 |
| Total output tokens, if provider metering exists | 64,000 |
| Campaign wall time | 20 minutes |
| Local CPU, including profiling/fuzzing/compilation/controller | 600 seconds |
| Candidate RSS for D1/D2 | 768 MiB |
| Development concurrency | One measured candidate execution at a time |
| New workload proposals | At most four per worker round |

All helper and adversarial model calls count. Count accumulated conversation input on every invocation; it is not free because it is remembered. Use the same context/effort caps. Native worker reasoning compute may be unavailable: report UNKNOWN and do not call equal turns exact equal FLOPs. The core's counters are not a replacement for host process/CPU/provider metering.

At each development round, freeze each arm's proposed workloads, share the validated union with both arms, then evaluate both incumbents on that corpus. Share raw task evidence and oracle feedback, not rival source. Both arms can use the same instruments. This conservative comparison separates structural search from an information-access advantage. A separate unsynchronized study can measure each architecture's own experiment acquisition.

Final grading happens after artifact freeze, identically for both arms, and is reported separately from search compute. Time the exact same scopes. Do not parallelize timed runs on the same host. Host CPU/RSS ceilings apply to the complete descendant process tree, not merely the controller process.

### 4.5 Primary endpoints and falsification

An immediate one-pair C1 run is an artifact demonstration. For repeatability, run **six independent paired campaigns per task**, each with a fresh worker context, paired initial evidence, and randomized execution order.

For every frozen pair, use seven paired timing repetitions per reserved history, equal warmups, and a preregistered aggregation. C1 preserves the official primary score. D1/D2 require **at least 10× equal-stratum geometric-mean speedup** after hard correctness/RSS/timeout gates, plus **at least 0.8× direct-reference throughput on every stratum**. Report all per-stratum ratios. These margins are explicit acceptance policies, not measured results.

Claim a capability transition on the studied task only when Node 3 reaches the absolute target, passes every semantic/resource gate, and reliably exceeds matched multi-retry vanilla. Predeclare a practical relative margin of 1.25×. A paired win requires Node 3 to meet all its gates and either vanilla to fail a semantic/resource gate or both to be valid with Node 3 at least 1.25× faster. A Node 3 correctness/timeout/RSS failure is never a win; both invalid is also not a win. Numeric speed ratios are reported only for valid pairs. If all six independent campaigns are paired wins, the one-sided probability under a null win probability of at most one-half is 1/64 = 0.015625, below 0.05/3 for three prespecified families. Timing repetitions are not independent invention samples. This rule retains failures instead of silently dropping them from the performance analysis.

Also run targeted ablations, with equal budgets:

- Disable conditional exits while preserving the instruments and portfolio.
- Replace adversarial selection with random legal workload generation.
- Disable executed transfer capsules on a held-out consumer.

Log:

    task, campaign, arm, worker/version/config, source_hash, workload_hash,
    correctness, reference_seconds, candidate_seconds, speedup, peak_RSS,
    worker_turns, input/output/reasoning_tokens_or_UNKNOWN,
    local_CPU, wall_seconds, first_correct_time, first_target_time,
    confirmed_structural_changes, exit_receipts, capsule_invocations

The hypothesis fails or remains unsupported if multi-retry vanilla matches Node 3, apparent diversity is only descriptive, a cost certificate is invalid, the winner violates contract semantics, a hidden family breaks the target, or the budget advantage disappears after full accounting. C1 success alone cannot establish domain-general invention.

## 5. Adversarial audit and immediate build order

### Audit findings and repairs

| Risk found | Concrete repair / boundary |
|---|---|
| Calling a profile an impossibility proof | Separate measured failure, revocable quarantine, and conditional checked exclusion |
| Different signature strings being treated as different algorithms | Require artifact/scoped discriminator and causal-commitment discharge |
| Hitting sets over arbitrary labels | Use named causal restrictions; escaping a label is not escaping a premise |
| Retired active workload silently removing a known failure | Replay all retained legal witnesses before release |
| Claiming fair compute from turn counts | Report host CPU/provider usage; keep unavailable model compute explicit |
| Treating the tiny Python core as a security sandbox | Require host protection of instruments/state and isolated candidate execution |
| New challenge made impossible by output/scan obligations | Remove unrelated whole-document hash requirement before calibration |
| Claiming the prior run was fully blind | Preserve the autopsy's disclosed filename exposure |
| Claiming Node 3 already beats the recorded solver | Keep architecture capability PROPOSED until frozen external comparison |

### Small build sequence

1. **Run the supplied controller conformance tests.** They check protocol and transition invariants, not invention quality. Inspect the actual line count and result artifact.
2. **Bind C1's public contract to an instrument adapter.** Import the frozen candidate, public reference, legal development workload generator, profiler, and scoped structural checker. Keep evaluator-private material outside worker access. This adapter must not contain a prescribed winning algorithm.
3. **Run one equal-budget pair immediately.** Vanilla receives ordinary optimization freedom; Node 3 receives enforced escape contracts and measured structural competition. Freeze both. Execute historical replay and fresh held-out confirmation.
4. **Qualify D1/D2 and run the six-pair study plus ablations.** If either challenge is easy for vanilla or the target is infeasible, record that and redesign only before a new freeze.

The highest-leverage next step is the paired C1 campaign with representative development profiling and fresh confirmation. Additional database infrastructure is not on the critical path.

