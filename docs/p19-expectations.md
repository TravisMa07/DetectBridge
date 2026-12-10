# P19 independent browser expectations

These predictions precede implementation. Record the tested revisions and
sanitized browser evidence separately. Synthetic offsets and times below are
arithmetic examples for repeatable boundary tests; collect actual coordinates
for the worker run. Existing semantic fixtures retain their reviewed scope.

| Case | Setup and independent prediction |
| --- | --- |
| Archive delay and recovery | From equal end/head 40/40, pause archive drain and append six physical records. At 46/40 show 6 records pending and 6 arrivals. Resume to 46/46: 0 pending and 0 additional arrivals. Select the peak by keyboard and preserve the partition/window on drill-down. Verify both offsets independently from the broker and archive. |
| Empty, stale, failed | Two fresh samples with unchanged offsets give zero arrivals. At age 45 seconds the latest sample is still fresh; at 46 it is stale. Break the query and show unavailable. A source with no coverage has unknown volume. |
| Original policy | In lifecycle security-alice, A has one match and one inapplicable rule. B has one unmatched and one inapplicable. Open the A result after B activates and inspect the original rule revision, physical evidence and signed A command. A subsequent rollback to A has a different command. |
| Skip and evidence loss | P13c windows_skipped has 3 quality skips, 6 inapplicable, zero unmatched. auth_negative has one unmatched and 8 inapplicable. Inspect counts beside the list. Withhold an original, then corrupt a disposable copy: retain the projection and distinguish unavailable from failed verification. Show expiration only with positive retention evidence. |
| Stable page | For three occurrences at the same time with stable IDs A, B, C, limit 2 returns A/B then C. Insert AA between pages. It appears only after a fresh query. Changed source with old cursor fails; expired cursor asks for refresh. Back restores source, time, rule, run, page and selected row. |
| Replay scope and isolation | Select original security-alice under A. Historical returns the original match. Explicit B in current mode yields the B outcome. Compare original physical refs, archive heads, scope and each isolated result against executor receipts. For audit include exactly the ordered original manifest members, excluding a later member. |
| Recovery and denial | Drop the response after accepted submission. Refresh, authenticate and retry: one key, one job, one run. Wrong bearer gives 401; foreign origin with valid bearer gives 403; neither creates a job. A failed executor and a partially committed journal remain visible under their own run. |
| Browser journey | Starting at Overview, select the delayed interval, inspect the retained event, preview and launch replay, open its committed output and return to the same list. With search unavailable exercise archive inspection. Use native keyboard controls throughout. Confirm live output identity/content independently before and after. |
| Sources and rules | Select reviewed plan and suite by name, expand full digest, inspect individual passing and failing cases. In A to B to A publication, one of two durable acknowledgments is partial. Convergence requires both on the exact selected command and incarnation. |

Semantic origins are the [lifecycle expectations](../contracts/lifecycle-runtime/v1/fixtures/expectations.json),
[search expectations](../contracts/search-writer/v1/fixtures/expectations.json),
[P15b replay cases](p15b-expectations.md) and [P18 administration freeze](p18-design.md).
The [P16 preservation exercise](../tools/lifecycle_preservation_verify.py)
provides the pause, append and recovery procedure. Full browser qualification,
owner acceptance, merge authorization and merged-main CI remain open.

## Owner review — log inspection

On December 9 the owner requested an investigation view that opens on readable
logs and keeps hashes inside expandable technical details. For the retained
P16 audit example, five verified source records feed one assembled event.
Expect one match and one inapplicable rule. Select each original to inspect
its own bytes, preserving record order and the separation from normalized
fields. A separate late record has its own disposition. It must never appear
as an assembly member. A missing source or failed digest verification must
keep the reference visible and withhold the bytes. Render source text as inert
content, including angle brackets and newlines. A bounded preview must declare
its length and truncation. Binary data needs an explicitly labeled rendering.

For the P13c search profile, show the producer's indexed event, host, user and
process fields where available. The projection omits source payloads. Label
its data accordingly and preserve the separation between deployments. Opening
a timeline, reading an event, inspecting a replay or choosing a reviewed plan
should not require reading a content hash. Retain full identities on demand
and preserve the exact selected digest for every operation.

## Owner review — why a rule matched

For the retained five-record Linux audit event, show the original A rule title
and explain that its Image selection requires the executable to equal
`/usr/bin/whoami`. The event's `process.executable` is `/usr/bin/whoami`.
The separate B rule with the same title and ID selects `/bin/false`. Its
condition must never appear as the reason for the recorded A detection.
For the Windows A case the selected User is Alice; B selects Bob. Display
the actual field used by the frozen plan, independent of other user names
in the original XML. These predictions come from the
[reviewed rule fixtures](../contracts/lifecycle-runtime/v1/fixtures/rules).

Show the recorded outcome separately from conditions and values reconstructed
from the original rule and event. Preserve grouping, alternatives, negation
and match semantics wherever the explanation includes them. A missing rule,
unavailable field, compact aggregate or search projection alone cannot establish
which predicate fired. Keep the detection and identify the available evidence
in those cases. Full identities remain available in technical details.

## Owner review — detection workflow graph

From the archived audit trace, select each of the five source records and
follow its recorded membership through the timeout assembly and event to
evaluation, the original whoami rule and its detection. Selecting the rule
must reveal the A condition and verified Sigma source. Selecting the output
must reveal its own recorded identity. The sixth EOE record arrived late and
belongs on its own input/disposition graph. A shared event ID or a matching
timestamp is insufficient to link occurrences. A search projection can
identify a recorded detection while its physical archive output is unknown.
When a relationship is missing or ambiguous, show its evidence boundary.
The graph must work by keyboard and on a narrow screen. Limit large graphs
explicitly and keep the detailed trace accessible.

For each evaluated event, expose the producer's recorded eligibility, input
integrity, timestamp quality and normalization diagnostic codes when present.
In the audit example, timeout is the assembler's closure reason. It is not
a measurement of time spent by an individual worker. Missing measurements
must never appear as zero. Receiving and processing clock fields describe
their recorded observations; do not infer per-stage latency from source time.

## Analyst investigation follow-up

Within the same profile and time window, surrounding activity includes an
unmatched event with the same recorded entity. Equal timestamps alone cannot
establish a relationship. Source coverage distinguishes missing measurements
from zero and provides a path to recorded exceptions. Selecting a Sigma clause
shows the available observed value and distinguishes raw evidence from the
normalized field and reconstructed explanation. Comparing two occurrences
preserves missing versus null values and hides equal fields on request.
Group repeat matches only for a shared rule and known host in the selected
scope, preserve individual occurrence links and count a repeated occurrence
once per group. Label bounded or partial results and keep unknown identities
out of inferred relationships.
