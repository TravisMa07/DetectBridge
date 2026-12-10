# P19 operator console design

Base: P18 main `49d6e5e`. This is a pre-implementation contract for issue #19.
Deployment setup stays private. An operator enters the loopback console at Overview,
opens a delayed stage, inspects an event in that interval and selects its retained
inputs for an isolated replay. Browser Back restores the original list page,
selected row and filters. A refresh restores this context after credential entry.

The December 9 owner review moved the landing page to the log timeline.
Overview remains available for the delayed-stage journey. Timeline rows show
a verified log excerpt where available. Opening a row follows the original
records into their assembled event, normalized fields, recorded evaluation
and outputs. A separate retained-input listing exposes evidence awaiting a
decision. The full physical identities, processing revisions and digests
remain available in technical details. The authenticated original-content
route accepts a snapshot, an occurrence and a member ordinal. The server
checks membership and the original evidence digest before presenting a bounded
preview. Search shows its projected fields and recorded references.

The rule-evaluation review adds the original rule condition beside the event
values it tested. Resolve the rule using its recorded bundle and revision.
Show the compiled expression with its grouping, the normalized field path
and the original event value. Present a rule match as recorded. Mark a branch
result as known only when the recorded outcome and expression logically
establish it. A successful OR can leave the individual branch unknown.
The operator can expand the original Sigma source when its revision is
verified. An unavailable plan leaves the recorded detection accessible.

The interactive workflow graph scopes every node to one occurrence and its
snapshot. Physical input edges require the matching original and receipt.
An assembly edge requires the same command, manifest digest and ordered
membership. A physical detection edge requires a unique matching output
with the same event, processing identity, attributed command, plan, bundle
and rule revision. Search displays its projected references. Late dispositions
retain their own occurrence. The detailed trace remains available through
keyboard navigation and when the graph reaches its display limit.

## Which evidence can answer each question?

| Operator question | Producer, identity and time basis | Granularity and retention boundary |
| --- | --- | --- |
| Is archival falling behind? | P16 preservation status samples broker end and verified archive head for the same deployment, topic identity and partition at observation time. Backlog is end minus head in records. | One partition per point. Input and total lag overlap. A shared topic opens a topic-scoped list with its available sources. |
| How much input arrived? | Difference between consecutive broker end offsets on the same input partition and identity, over the interval between samples. | Physical input records, including control inputs where present. A reset, missing sample or changed identity breaks the series. Event volume separately counts distinct tagged processing decisions by source and event time. |
| Which decisions are searchable? | P13c tagged projection, source namespace/instance, run, event and processing IDs, original timestamp and optional searchable timestamp. Use indexed event time for range queries. | One decision per tagged document. Report time coverage separately for records without a representable timestamp. Search retention and original availability are independent. |
| Why did a rule fire? | P13c detection identity, processing ID, recorded rule ID/revision and event's processing versions. Compact evaluation supplies six counts per decision. | A matched rule row opens its recorded evidence. Aggregate nonmatch or skip counts can coexist with a match. Only expose individual decisions supported by retained rule-specific evidence. |
| Which worker and bundle produced this output? | P15b2 verified envelope binds physical output, inner key, body digest, worker/incarnation, command, revision, bundle and plan. Resolve command in the same archive prefix at closure. | P13c consumes P13b wires. A lifecycle event can be inspected directly from its verified envelope. A cross-profile link requires a proven common origin and matching content. Never join unrelated deployments by event ID or clock proximity. |
| What was assembled and what remains? | P15b2 verified original coordinates and hashes, source receipts and ordered manifest members. A late preservation diagnostic identifies its own link. | Retain physical occurrences even when content repeats. A partial archive or unverifiable object leaves the recorded pointer visible with its verification state. |
| What did a replay actually produce? | Management job UUID identifies the P15b2 run specification, numbered result and chained commit. Historical units and current schedule transitions have different progress denominators. | Browse only verified committed results in the selected workspace run. Report the last verified prefix, pending work and any integrity failure. |

The [projection contract](../contracts/search-writer/v1/projection.schema.json),
[preservation budget](../tools/lifecycle_preservation.py),
[graph verifier](../tools/lifecycle_archive_graph.py) and
[executor contract](p15b2-replay.md) define these producer boundaries.
The P19 implementation must supply the observation history, bounded readers and
archive-backed event list. A browser refresh alone cannot measure past backlog.

## Read API and navigation

All routes use the existing loopback bearer, Host and Origin checks, no-store responses
and a fixed allowlist of response fields. Configure read-only backend identities
at deployment setup. Paths, raw queries, credentials and executable names stay
server-side. The following are proposed additive routes under /v1/console.

| GET resource | Request | Result |
| --- | --- | --- |
| observations | stage, deployment and a UTC half-open window up to 24 hours | Sample time, scope, unit, series, coverage and drill-down filters |
| events | deployment, evidence profile, window, optional source, run, matched rule and outcome | One page of stable decision IDs, source/time basis, recorded counts and evidence availability |
| events/{id} | Same profile and snapshot as list | Original refs, positively verified processing edges, versions, command attribution where available and output refs |
| inputs | Worker, original run, verified archive snapshot, optional event ID | Complete selectable semantic units, ordered members and physical refs, or a reason each unit is unavailable |
| replays/{id}/results | Job UUID and bounded page | Verified input scope, policy and isolated result references with per-unit or per-transition status |
| reviewed-inputs | Kind (candidate, plan or suite) and bounded page | Human-readable source/rule/suite names, revision where recorded and full digest for the existing P18 operations |

First event page binds one evidence profile and snapshot: an OpenSearch point in
time or a verified archive prefix. Order by event time descending, then unique
processing occurrence ID ascending. Emit an opaque authenticated cursor binding
snapshot, ordering tuple, deployment, filters and expiry. Limit defaults to 25,
maximum 100. Reject duplicate/unknown parameters and filter changes (400).
Expire cursors after five minutes (410); offer an explicit fresh query retaining
filters. Never silently restart a partially consumed list. Use a digest-sorted
unit list and ordinal result order within the selected run. Archived originals
without usable event time remain discoverable by worker/run under inputs.
Bound each read to five seconds and 1 MiB of summary JSON; paginate details or
report a limit explicitly. A reader hitting a bound cannot declare completeness.

Sample at 15-second intervals; retain at most 24 hours and 5,760 observations
per configured partition. When a scope has no sample newer than 45 seconds,
show the last successful timestamp and mark it stale. Query failure (503) and
a successful covered interval with zero arrivals have distinct states. Draw
gaps across missing intervals. Keep source, window, profile, run and selected
row in shareable navigation state; keep bearer only in memory. Provide a table
with native links for every chart interval and stage action.

## Selection, publication and recovery

POST /v1/console/replay-previews accepts a verified snapshot, ordered unit IDs,
mode and, for current policy, an explicit compatible bundle and schedule.
Resolve opaque IDs within the same original worker/run. Verify receipts, exact
membership, complete outputs and limits before atomically installing the private
hash-named P17 request. Preview returns digest, source scope, original command(s)
or selected policy, schedule summary and counts. Preview creates no job. Bound
request bytes, units, occurrences, schedule and archive export at the existing
[P15b2 limits](p15b2-replay.md). Recheck prefix identity before execution; a
changed prefix invalidates that preview. An expired original blocks execution;
a missing object with unknown cause is reported as unavailable, and a bad hash
as verification failure. A failed search leaves the archive browse path usable.

Submit the preview's exact digest and mode to POST /v1/jobs. Store the exact
body and UUID key before transmission and recover them across refresh. Retry
an uncertain submission before replacing it. Changing policy requires a fresh
preview and key. Read a run specification only for a matching replay job.
P18 continues to own candidate import, samples, staging and publication. Resolve
selectors to the inspected immutable digest; keep per-case outcomes and signed
acknowledgments keyed to the selected command visible after a newer publication.

## Delivery and qualification

Implement observation sampling and archive drill-down first; then event/search
paging, recorded traces, preview/selection, result browsing and the P18 selectors.
Qualify with the [browser cases](p19-expectations.md) through production HTTP,
actual workers and retained results. Record commands, revisions, report digests,
observed failures and limits before owner review. P20 can reuse stage names
(input, normalization, assembly, evaluation, search, archive), UTC intervals and
units. Controlled throughput, latency, memory curves and benchmark artifacts
belong to its separate Capacity view.

## Analyst investigation follow-up to PR 78

Extend the existing read-only console with event-centered entity timelines, source
coverage, Sigma clause inspection, occurrence comparison and optional grouping
by rule and host. Use existing authenticated profile and occurrence boundaries.
Show the time basis, filters and limits behind aggregates or related events.
Preserve the raw timeline, graph selection and expandable technical identities.
