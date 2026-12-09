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
