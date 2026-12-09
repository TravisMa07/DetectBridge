# Start P19 — the DetectBridge operator console

Start [issue #19](https://github.com/TravisMa07/DetectBridge/issues/19) from a
clean short-lived branch on current main. Fetch main, check the board and open
PRs, and preserve existing checkouts, stashes and private evidence. Read
AGENTS.md, the README, architecture decisions A05–A08, the SDLC and the
[P19/P20 roadmap](roadmap.md#p19--operations-detections-and-replay-ui).

P18 closed on main at `49d6e5e7efef7884dd271afa15b630c4ed046b44`. Its loopback
React/TypeScript UI, bearer authentication, job polling and idempotent retry are
the starting point. The main push passed on attempt 1, including 44 management
tests and signed A → B → A publication with two durable workers. The P18 card
is Done. [Owner closeout](https://github.com/TravisMa07/DetectBridge/issues/18#issuecomment-7566718884)
and [merged-main CI](https://github.com/TravisMa07/DetectBridge/actions/runs/48404958146).

## What an operator must be able to do

After deployment setup, start at Overview, identify a delayed stage, open a
retained event, explain its observed outcome and processing version, launch an
isolated replay and find its resulting evidence. Qualify this journey entirely
in the browser. Preserve the selected source, time window and run as the
operator moves between views or returns to a result list.

| View | Interaction and evidence |
| --- | --- |
| Overview | Show a clickable pipeline diagram with stage observations, event volume and backlog over time. Give each metric its unit, scope and observation time. A delayed stage opens the affected source and time window. Show the difference between a quiet source, stale observations and a failed query. |
| Events & detections | Filter a paginated timeline by source, time, run, rule or recorded outcome where supported. Selecting a row opens a processing trace beside the list. Follow the retained record through normalization or assembly, evaluation and available outputs. Show the original evidence reference, processing versions and actual rule bundle, including after a newer bundle activates. |
| Replays | Select available retained inputs in the UI. Preview scope, mode and applicable policy, then submit through the authenticated API. Recover the same job after a refresh or uncertain submission. Browse retained inputs and isolated outputs for the selected run, with visible failures, incomplete evidence and retention limits. |
| Sources & rules | Carry forward P18 import, sample reports, staging and signed publication. Present reviewed candidates and suites with human-readable selectors, revisions and inspectable digests. Show which cases passed, what failed and which workers acknowledged the exact command. |

Use familiar SIEM/XDR interactions such as selectable graphs, timelines,
filters and evidence details. Every chart or trace should support a concrete
operator decision. Provide keyboard-accessible alternatives for graph nodes
and chart selections. Processing edges must correspond to recorded
relationships. Future attack-chain correlations can link related events, and
future AI explanations can cite those records when their owning milestones
deliver those capabilities.

## Trace the backend before freezing the design

- Walk the [management API](management-api.md), `tools/management_api.py`,
  `tools/management_replay.py` and `packages/admin-ui/`. P17 accepts a replay
  request digest and mode. P19 needs bounded input discovery and selection
  through the API. Keep private paths, credentials and executor selection on
  the server. Preserve the original request identity on retry.
- Inspect the [search projection](search-writer.md), its versioned contracts
  and [preservation evidence](p16-preservation.md). For each proposed metric,
  field and graph edge, record its producer, identity, time basis, retention
  and available granularity. Compact outcome counts support aggregate views.
  An individual rule explanation requires evidence for that rule and event.
- Follow the [replay contract](p15b2-replay.md) and
  `tools/lifecycle_archive_graph.py` from original membership and physical
  references to the run specification and isolated results. Define what can
  be browsed when search is delayed, an original has expired or an archive
  reference fails verification.
- Freeze bounded query shapes, authorization, cursor ordering, retention and
  error states in the owning P19 design before implementation. Preserve
  independent expected results for reviewed fixtures in a separate freeze
  commit. A live infrastructure editor remains outside the P19 scope.

## Browser acceptance cases to freeze

1. Delay a known downstream consumer. Identify the affected stage and its
   growing backlog, release it and observe recovery. Exercise a healthy empty
   window, stale measurements and an unavailable backend separately.
2. Trace a known detection to its physical evidence and original versions.
   Exercise matched, unmatched and quality-skipped outcomes. Check an expired
   reference and verify that the UI explains which evidence remains available.
3. Page through a bounded window while newer events arrive. Verify the agreed
   cursor boundary, stable identities, filter preservation and completeness.
4. Launch historical and current-policy replays from browser-selected inputs.
   Verify exact input scope, policy, durable progress and isolated output
   against the archive and executor receipts. Exercise denial, uncertain
   submission, refresh and failure. Confirm the original live data is preserved.
5. Run the cross-view journey through the production HTTP API and actual
   workers. Keep a sanitized qualification record with exact revisions,
   commands and limitations. Require owner merge authorization and successful
   CI on the actual main merge commit before closeout.

## P20 — measured capacity in the same console

[Issue #20](https://github.com/TravisMa07/DetectBridge/issues/20) follows P19.
P20 owns reproducible component and end-to-end benchmarks, the capacity report,
and a Capacity view for completed runs. An operator selects a measured run,
sees the hardware, software versions, source mix, distinct rule count, load
generator limits, warm-up and duration, then explores throughput, latency,
memory and backlog curves as load increases. Identify real and synthetic
workloads and link each chart to its measurement artifact.

Agree on stage names, units and chart conventions during P19. P19 operational
views use observations for the selected time window. P20 qualifies capacity
claims against controlled benchmark runs with declared conditions. Each
milestone has its own acceptance evidence.
