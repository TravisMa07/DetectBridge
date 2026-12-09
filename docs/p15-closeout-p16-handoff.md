# Close P15 and qualify P16 preservation

## Resume point

On December 8, 2026, verified main was `d2be10c2359408dc58433476e0c25057bb8949f9`.
Its [push workflow](https://github.com/TravisMa07/DetectBridge/actions/runs/46226485438)
passed all 14 applicable jobs on attempt 1, including activation, lifecycle archive
and required-checks. [P14](https://github.com/TravisMa07/DetectBridge/issues/14)
is accepted and closed. On December 8 the owner accepted [P15](https://github.com/TravisMa07/DetectBridge/issues/15)
within the documented scope. Issue #15 is closed and its roadmap card is Done. [P16](https://github.com/TravisMa07/DetectBridge/issues/16)
is open and its roadmap card is In progress. Fetch main and recheck the issue, card and exact push
workflow before acting on this snapshot. Preserve the dirty worker-activation
checkout, its handoffs, private evidence and stashes. Use a separate worktree.

## P15 owner closeout

Use the [P15 requirement-to-evidence map](p15-acceptance.md) for disposition.
Candidate validation and immutable staging shipped in #57. Signed worker
activation, mixed A/B operation, rollback and rejection shipped in the #61/#65
integration. Archive, retention and isolated replay shipped in #68. Public
synthetic two-worker qualification passed on ARM64 and native AMD64. Historical
replay matched all twelve expected decisions. Explicit current B changed eight.
The lifecycle archive has a permanent hold. Private recorded AMD64, host or disk
loss, HA, indefinite outages and throughput remain outside this acceptance.

1. The owner accepted the [candidate](p15a-ledger.md), [worker](p15b1-ledger.md)
   and [archive/replay](p15b2-ledger.md) scope and authorized P16 execution.
   The issue contains the dated disposition and exact main push evidence.
2. Preserve both intermittent incidents. #69 reduced acknowledgment processing
   cost after a convergence timeout. #70 added event identity diagnostics after
   an unexpected tagged output. Each original failure and its unchanged passing
   rerun remain evidence. Save the first sanitized diagnostic on recurrence.
   [CI-02](https://github.com/TravisMa07/DetectBridge/issues/64) separately
   tracks search policy restoration. Its original cause remains unknown.
3. Start P16 from the verified base after the P15 disposition. Each implementation
   merge and release requires its own explicit owner authorization.

## P16 delivery size

Deliver the two work packages below in **one P16 PR**. The existing two-worker
archive harness can drive both the admission change and the combined fault
qualification in one deployment. There is a concrete boundary between changing admission
and qualifying its behavior. On the verified base, `Transport.publish` verifies
the destination and resumes from its producer receipts. `Runtime.admit` checks
local controller space before publishing. `Runtime.topic_status` and managed archive
`inspect` expose progress separately. The lifecycle topic creator sets both
time and byte retention to unlimited. These pieces provide evidence and local
bounds, but the inspected admission paths do not jointly check archive lag,
retained originals and recovery space before sending. A verifier-only stop
would miss that gap in normal operation.

1. **P16a — admission, capacity and accounting.** Freeze the bounded deployment,
   supported publishers, failure matrix below and exact thresholds. Implement
   the minimum coordination at the real ingress points and an inspection command
   that reconciles accepted items. Exercise pressure and recovery through those
   entry points. Preserve at-least-once identities, signed decisions, existing
   archive holds and the distinction between ordinary and recovery writes.
2. **P16b — combined faults, operating procedure and acceptance.** Use the
   integrated P16a control in real combined failures, prove late evidence and
   replay isolation, execute the operator runbook, and publish the cross-platform
   requirement-to-evidence map. Keep all scenarios together in this work package. Reuse
   a deployment where attribution permits, and isolate destructive pressure tests.

Use the [operator procedure](p16-preservation.md) to reproduce the combined run. Normally use one pre-implementation design/expectation
freeze, one implementation/test commit and one consolidated evidence commit
per bounded PR. Keep P17 API/UI and P20 capacity work separate. Discuss any
change to the accepted Kafka acknowledgment boundary, retention ownership or
storage architecture with the owner before implementing it.

## Independent accounting and fault matrix

Acceptance starts at a successful Kafka acknowledgment under the configured
durability policy (architecture A06). Freeze a small, numbered public fixture
manifest with literal payload hashes, expected source membership, policy versions
and permitted outcomes before implementation. Record independent producer receipts
with cluster, topic ID, partition and offset. Include identical bytes accepted at
two different offsets, a retry, one permanently invalid input, a late audit member
and a request refused before acknowledgment. Keep an ambiguous send visible until
its exact broker record or a conclusive failure resolves it.

At **each fault boundary** reconcile the set of accepted physical coordinates.
For each coordinate show its accounted disposition and proof: a verified expected
output with source membership, a durable quarantine record with a retrievable
matching original, or a named backlog location whose bytes are still recoverable.
Count an item once even when archive and output copies coexist. Keep conflicting
proofs, excess outputs, missing originals and unresolved sends explicit. A lag
count, input receipt, consumer offset or successful restart alone cannot prove
the item survived. Reconcile again after drain against the frozen terminal
expectations. Check duplicate output by stable identity and byte content.

| Combined scenario | Required observations |
| --- | --- |
| Broker outage while archive is behind | Establish independently acknowledged inputs and an undrained prefix. Interrupt the broker, submit a separately identified request and record its actual outcome. Restore the broker, verify topic identity and original bytes, drain the archive, and reconcile every coordinate before and after recovery. |
| Disk pressure, retention and admission | Use a bounded test filesystem or supported quota in an isolated deployment. Freeze the exact cap, free-space reserve, recovery headroom, archive lag and maximum admitted work. Exercise just below, exactly at and just above the stop boundary through the real producer path. Show visible refusal or backpressure before unsafe admission. Demonstrate protected segments survive attempted retirement and resumption follows verified headroom. |
| Quarantine exhaustion and restart | Reject a known permanent invalid record, make the required quarantine sink unavailable or full, then restart from a verified retained checkpoint. Prove recoverable backlog while blocked, durable quarantine with exact original bytes after recovery, and continued processing of the valid neighbor. |
| Late evidence and isolated replay | Close a known audit group, retain its exact original event, manifest and member hashes, then admit the late member. Verify its separate link to the original, unchanged original bytes and membership, and a fresh replay with explicit expected results and attribution. |
| Recovery order and interrupted recovery | Restart while archive lag and a required sink fault coexist. Try premature admission and a second interruption during drain. Verify broker identity, archive heads and retained floor, worker checkpoint and sink health before resuming. Prove catch-up, exact accounting and safe repeated recovery. |

Use the [managed archive progress vectors](archive-maintenance.md),
[lifecycle archive limits](p15b2-storage.md), [worker reserves](worker-activation.md),
[transport quarantine retrieval](transport.md) and [late-evidence contracts](linux-assembly.md).
The legacy archive has nine topics. The lifecycle profile has four shared topics
plus one input topic per registered worker. Derive each inventory and retention
floor from its own deployment. The existing 128 MiB free reserve and separate
worker checkpoint budget are inputs to sizing. Freeze per-profile admission
and resume inequalities, bounded bytes/records and the tested outage duration
before running faults. A free-space reading on the controller cannot establish
broker or archive capacity on another volume.

## Execution and exit

- Read README, AGENTS, the architecture register, SDLC and the P16 roadmap entry.
  Inventory production admission paths, broker retention, archive heads, checkpoint
  selection and late-link/replay support. Identify the enforcement point for each
  stop condition. Record any uncovered path in the design before writing code.
- Reuse the existing transport, integration, archive maintenance, worker and replay
  verifiers. Add meaningful negative cases for an unaccounted coordinate, a
  duplicate substituting for a missing input, a stale or foreign progress vector,
  a quarantine record with missing original bytes and premature admission.
  Show the intended red and corrected green results.
- Run resource-heavy suites serially. Preserve each attempt with source and
  artifact hashes, platform, fault proof, receipts, watermarks, checkpoints,
  expected and actual results, and recovery order. Keep originals private.
  Run the bounded public profile on local ARM64 and native AMD64. Wire the
  applicable paths and consumers into the required CI aggregate.
- The operator runbook must take an operator from observed symptoms through
  admission stop, safe inspection, repair, ordered restart, reconciliation and
  resume, including explicit stop conditions. Exercise the documented commands
  on an actual failed deployment. Avoid cleanup that would destroy evidence.
- Attach the requirement-to-evidence map to #16. Leave any failed, untested or
  unavailable cells visible. Claim only the demonstrated finite operating
  envelope. After owner review and authorized merge, verify the exact main
  push and record P16 disposition before starting dependent management work.
