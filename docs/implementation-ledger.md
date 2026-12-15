# P10–P17 implementation ledger

## P15 closeout and P16 ownership

P15 was accepted on December 8, 2026. [Disposition](p15-acceptance.md) and
[P16 handoff](p15-closeout-p16-handoff.md) identify the exact base, scope
and remaining operating limits. The [P16 evidence ledger](p16-ledger.md) records combined faults and accounting.

## Merged-main reconciliation

On 2026-11-27, #61 and #65 were merged at `3fe77bbf570e59521633a218288f2144e2159113`.
The [main push run 46098720010](https://github.com/TravisMa07/DetectBridge/actions/runs/46098720010) passed all 20 applicable jobs on that commit,
including activation, search, archive, both replay modes, maintenance and required-checks.
[CI-02 closed on December 9](https://github.com/TravisMa07/DetectBridge/issues/64#issuecomment-7541216216)
after regression and native qualification of the measured stale read. The original
failure lacked a readback trace and its cause remains unknown.

The [P15b2 qualification ledger](p15b2-ledger.md) tracks the lifecycle archive
and replay work on the independently frozen design and expectations.

## Earlier checkpoints

Current CI integration: owner-merged CI-01 #63 is exact e2bec696; native44667068167
passed all14/103 admissions/232 logical/233 physical, owned stopped. Issue62 is
closed/Done only in approved feature-integration scope. CI-02 implementation agent
owns search helper diagnostics/tests and status on `t3/ci02-failure-diagnostics`,
base e2 and target `feat/p15b-worker-activation`; read-only native agents own
independent expectations/review. [Design](ci-02-design.md) and
[ledger](ci-02-ledger.md) retain separate open gates. Heavy qualification is
serialized. Bounded diagnostics/component checks are implemented; the single local
runtime attempt failed initialization before policy calls. Native/D12 and actual
cause/stabilization remain open. #61 remains Draft/parked/unmerged; no P15/P16
feature continuation.

Earlier entries below retain historical checkpoint claims.

P15b implementation checkpoint: owner-authorized merge #57 is f44403e; actual
merged-main push run 44472864062 attempt 1 passed all nineteen applicable jobs and required-checks. Primary owns integration/contracts/CI
on `feat/p15b-worker-activation` from that merge. The exact merged-main CI and
pre-implementation freeze `0a41ee4` prerequisites passed. Runtime, controller and
independent qualification agents implemented and reviewed disjoint file sets.
All fourteen bounded synthetic ARM64 runtime scenarios passed on the recorded
artifacts; [native PR CI and owner review](p15b1-ledger.md) remain open. The frozen
[design](p15b-design.md), [matrix](p15b-expectations.md) and
[prerequisites](p15b-prerequisites.md) establish scope, not qualification claims.
Native P15a completion edits are preserved in the original stash and local copy;
all older handoffs remain uncommitted. P15b1 runtime/control and P15b2 archive/replay
must both pass before complete P15 acceptance/P16 dependent implementation.

Historical P15a coordination checkpoint (2026-11-19), superseded by its
[merged-main ledger](p15a-ledger.md): the owner explicitly accepted bounded P14
completion after exact merged-main audit on f44c9f9. Issue #14/project are Done;
M5 remains open. Primary owns integration/contracts/CI/status on
`feat/p15-rule-lifecycle`, based on qualified f44c9f9. Interface/design,
independent expectations and completion/compatibility audit agents performed
bounded parallel discovery. [P15 design](p15-design.md) and
[independent cases](p15-expectations.md) precede production code. P15a candidate
lifecycle/control preparation is implemented and [locally qualified](p15a-ledger.md),
with native PR qualification/review/owner merge still open. The interface agent
implemented the store, expectation agent authored independent black-box tests,
and audit agent independently reviewed actual production code and corrections.
Primary integrated the bounded Java runner, qualification and fail-closed CI.
No P15 worker runtime or P16 qualification is claimed. Original worktree documentation/handoffs remain intact.

## Historical P14 coordination checkpoints

The completion and [merged audit](p14-merged-main-audit.md) supersede pending
merge/acceptance statements below without erasing historical evidence.

Current completion (2026-11-18 UTC): bounded P13 owner acceptance, regular merge
PR #49 as 07e5382 and actual merged-main 44206958555 passed; issue #13 is closed.
See [P13 acceptance](p13-acceptance.md) for exact evidence and preserved limits.
P14a #50 and P14b #51 are owner-merged and independently qualified on their actual
merged commits. P14b main 44326278636 attempt 2 passed on 943d143; its earlier
setup failure remains failed. The owner merged CI bootstrap repair #53 as b495c2b;
actual main 44339557684 attempt 3 passed on that exact merge after two retained
setup failures. [P14c1](p14c1-ledger.md) implements explicit current-policy replay
from qualified b495c2b with the independently frozen expectations in b068b53.
Native P14c1 run 44408227593 passed every applicable job on 8e4c832. Owner
acceptance/merge and actual merged qualification remain separate.
The untracked P14 handoff remains uncommitted.

P14c1 coordination: the primary agent owns contracts, core, shared tooling/CI and
status integration. Independent agents own the runtime qualification harness,
core review/operator guide and recurring CI failure investigation; heavy suites
are serialized and feature changes are isolated in the P14c1 worktree. The owner
authorized starting P14c2 stacked on P14c1 after its acceptance checks pass without
waiting for P14c1 merge. This does not authorize merging either PR. Remaining P14
scope includes retention/deletion, controlled recorded reuse, P05 archive import
and the explicit milestone acceptance map; no completed P14 claim follows here.

Current P14c2 owner: primary agent, branch
`feat/p14c2-retention-qualification`, stack base 8e4c832 and PR target
`feat/p14c1-current-replay`. The owner authorized this stack after P14c1 acceptance
checks; native run 44408227593 supplies that check gate. The
[owning design](p14c2-design.md), [independent cases](p14c2-expectations.md) and
[ledger](p14c2-ledger.md) freeze retention/import/recorded/final acceptance before
production code. Managed retention, P05 import/restore and recorded qualification
are implemented. Final managed artifact 95982890 passed 53 Java tests, 44 actual
ARM64 synthetic cases, approved-original P05 import/restore and fresh controlled
recording source/archive/historical/current qualification (49 admissions, 160
wires, two 62-output historical runs and 49-output current replay). Exact source,
artifacts, failed attempts and private/native limits are in the owning ledger.
Native implementation run 44449578701 passed every applicable job on 7b9520c
(PR test merge cbbc63c). The owner merged the stack as the single merge object
f44c9f9, whose actual push run 44458422172 attempt 1 passed all eighteen applicable
jobs and required-checks. [Reconciliation](p14-merged-main-audit.md) preserves the
separate pending milestone semantic/completeness acceptance gate.
The [milestone map](p14-acceptance.md) keeps exact artifact/platform evidence and
remaining owner/native/merged gates separate. Primary agent owns core/CI/status;
independent agents own fault qualification, recorded-source qualification and
retention safety review. Heavy runs are serialized. No parent merge or completed
P14 claim follows.

Current P13d audit (2026-11-17): P13a–c are owner-merged; #49 adds recorded
qualification and the [acceptance map](p13-acceptance.md). Earlier progress entries
below are historical. The owner explicitly accepted bounded P09/P10 semantics and
completeness limits on 2026-11-17 after reviewing the [exact expectation
packet](p13-prerequisite-review.md); issues #9/#10 are closed. This supplies the
formerly missing review separately from earlier authorization to proceed. P11/P12 bounded
acceptance and issues #11/#12 are complete. This paragraph records the pre-merge
checkpoint; subsequent completion below supersedes its status.

The owner instructed implementation after reviewing the
[consolidated plan](p10-p12-plan.md), and selected a reviewed OpenSSH recording for
P12. Merge/release authorization remains separate for every PR/release. Planning
children first completed P11/P12 design read-only; their later implementation
and integration history is recorded below.

| Unit | Owner | Base / branch / worktree | Dependencies | Status and blockers |
| --- | --- | --- | --- | --- |
| P10a | Main orchestrator | `4d7d685`; `feat/p10-mapping-contracts`; `/Users/travisma/GitHub_Projects/DetectBridge-p10a` | P04/P09 merged | Merged in [PR #36](https://github.com/TravisMa07/DetectBridge/pull/36) as `b45fba4`; bounded owner semantic acceptance completed 2026-11-17 |
| P10b | Main orchestrator | `b45fba4`; `feat/p10-source-selection`; `/Users/travisma/GitHub_Projects/DetectBridge-p10b` | P10a merged; merged-main checks recorded separately | Merged in [PR #37](https://github.com/TravisMa07/DetectBridge/pull/37) as `df31448`; merged-main checks passed; owner authorized P11/P12 |
| P11 | Windows child; orchestrator integration | `df31448`; `feat/p11-windows-adapters`; `/Users/travisma/.t3/worktrees/DetectBridge/t3-689cf405-5fa25cc439f21f05` | P10 merged; owner authorized dependent work | Merged in #38 as `46fb080`; bounded recorded completion and owner acceptance completed by #45 |
| P11 completion | Main orchestrator | `c024497` + `641923a`; `feat/p11-controlled-windows-recording` | P11 #38 merged; owner requested blocker implementation | Owner accepted bounded semantics and merged #45 as `4ac31fa`; exact-head and merged-main CI passed; two recorded ARM64 offline runs retained |
| P12a | Linux child | `df31448`; isolated P12a worktree; merged branch | P10 merged; owner authorized dependent work | Merged in #39 as `9ea1c68`; reviewed local OpenSSH9 slice passed; later audit provenance and owner review completed by P12c #43 |
| P12b | Main orchestrator | `9ea1c68`; `feat/p12b-linux-qualification` | P12a merged | Merged in #42 as `e2d06c3`; final ARM64/AMD64 and merged-main qualification passed |
| P12c | Main orchestrator | `e2d06c3`; `feat/p12c-recorded-source-evidence` | P12b merged + reviewed local auth originals | Merged #43 as `c024497`; ARM64 recorded/recovery and final-head AMD64 attempt 2 passed; owner semantic/completeness review recorded in #43; merged-main CI passed |
| P13 | Main orchestrator | `e09c271`; `feat/p13-integrated-runtime` | P08/P11/P12 bounded prerequisites complete; P13a #46 merged | P13a–c owner-merged in #46/#47/#48; P13d #49 recorded qualification and [acceptance map](p13-acceptance.md); full milestone, review and merged-check gates remain |

Shared ownership: orchestrator owns contracts/readers, Gradle registration,
root locks/inventories, CI/gates, dev commands and status docs. P10 owns generic
compiler/mapping/selection; Windows child owns Windows code/tests/profile proposals;
Linux child owns Linux code/tests/assembly manifests/profile proposals. Separate
worktrees isolate implementation; serialize shared integration edits and heavy
Docker qualification. Update remaining branches and rerun affected consumers after
each authorized merge. Implementation, qualification, semantic review and merged
status are separate states; no row implies an unrecorded pass or authorization.

P10a implementation revision: `62c3e5a731a5ea2908fe7cac4917292962441e40`.
Local locked check: 108 Python tests, contracts/catalog/replay/deployment checks,
hygiene/secrets, Ruff and mypy passed. Locked Java verification: 13 evaluator,
5 transport-contract and 15 writer tests passed, affected JARs packaged, 20 legacy
and 12 P10 YAML-to-Java semantic cases passed. Independent code review found two
issues (analysis timeout handling and generated fixture provenance); both were
fixed before this revision. Owner semantic acceptance remains pending.

ARM64 legacy P09 regression qualification passed on that implementation revision:
11 valid and 2 invalid inputs accounted for across replay isolation, TaskManager
restart, unavailable quarantine sink, explicit checkpoint restore, JobManager
restore, metrics and value-free logs. Exclusive project
`detectbridge-p09-test-423072d74a5a` was cleaned. Runtime JAR SHA-256:
`e869254779f90b6b7c6229c81b4f1b498cb29b4acf5949f3f426081fc8372218`.
This qualifies legacy deployment preservation, not P10b's future v2 runtime or
production source adapters. Initial build failed while Docker was stopped; it was
started and the successful build/qualification was rerun. AMD64 checks are reported
on the PR against each pushed head; they are not inferred from the local run.

P10a merged-main [AMD64 CI](https://github.com/TravisMa07/DetectBridge/actions/runs/43673156008)
succeeded on `b45fba48b57eb360087521bc9ba06113cb34ef88`, including detection,
writer, transport, local-stack and required-checks. Optional recorded jobs were
skipped; independent semantic review is not inferred from this result.

## P10b validation record

Runtime implementation revision: `111151a745bf32cba840f406bb7b0b1ab50ee9f4`. Final
locked verification, including the test-only follow-up, passed with 116 Python tests, hygiene/secrets, contracts/catalog/replay/
deployment checks, dependency inventory, Ruff and mypy. Locked Java verification
passed with 19 evaluator, 5 transport-contract and 15 writer tests and affected
JAR packaging. Independently expected YAML-to-Java cases: 20 legacy, 20 mapped
predicate and 12 mapped capability cases; all 32 mapped cases additionally compare
complete optimized/exhaustive outputs.

Final strengthened ARM64 mapped qualification passed with 16 valid and 2 invalid
inputs accounted for across all six outcomes, seven explicit run IDs, TaskManager
recovery, unavailable quarantine output, checkpoint restore, actual changed-group
restore rejection, JobManager restore, metrics and value-free logs. Project
`detectbridge-p10-test-e4692c6d6170` was cleaned. Runtime JAR SHA-256:
`59a3bca0f6ff994ffb687485b9b2fffd0a7657085a36f5493b3e9ecec54c4c39`.
Earlier mapped qualification preceded the stronger attribution checks and is not
used as the final acceptance evidence. Final legacy regression passed as recorded below. PR AMD64 CI and owner semantic acceptance remain separate gates.

Final ARM64 legacy v1 regression passed with 11 valid and 2 invalid inputs,
including TaskManager restart, unavailable quarantine sink, checkpoint and
JobManager restore, independent attribution, metrics and value-free logs. Project
`detectbridge-p09-test-73bc018a6fca` was cleaned. It used the same runtime JAR hash
as the mapped run, with a separate legacy bundle/plan and v1 project/topics.
The final follow-up adds a literal independently hashed legacy binding vector and
a wrong-Kafka-key regression; production runtime code is unchanged from 111151a.
No source eligibility or throughput claim follows. AMD64 CI, owner semantic
acceptance and separate merge authorization remain gates.

PR #37 AMD64 run 43675094807 failed on 8e561ec during the legacy
JobManager-restore phase, before the mapped run. The required-checks failure was
its expected fail-closed aggregate result. Root cause is not yet established:
the existing CLI logged only a generic failure. A diagnostic follow-up adds
redacted failure categories and narrower recovery phases, with nonzero-exit and
redaction regressions. Existing local ARM64 passes do not override this CI failure.

[Diagnostic AMD64 run 43676210039](https://github.com/TravisMa07/DetectBridge/actions/runs/43676210039)
qualified legacy v1 recovery on 2d60c2c (11 valid, 2 invalid inputs), then failed at
the mapped incompatible-restore probe with command_failed_job_submission_exit_1.
The probe assumed the CLI would return a JobID before asynchronous failure. The
follow-up handles a synchronous CLI failure only by verifying one newly submitted
FAILED job and the exact binding-rejection marker through REST. No unrelated
submission failure is accepted, and no mutation is retried. Local locked checks
pass with 121 Python tests; fresh mapped ARM64 qualification and AMD64 confirmation
remain separate from that unit/check evidence.

The follow-up's fresh ARM64 mapped qualification passed with 16 valid and 2
invalid inputs, including the strict incompatible-restore proof and subsequent
checkpoint/JobManager recovery, attribution, metrics and value-free logs. Project
`detectbridge-p10-test-65b32a68c093` was cleaned. Runtime JAR remains
`59a3bca0f6ff994ffb687485b9b2fffd0a7657085a36f5493b3e9ecec54c4c39`;
this change affects qualification, not evaluator semantics or production bindings.
AMD64 confirmation remains pending; unrelated CLI failures remain failures.

## P11/P12 authorization and current integration

The owner declared P10 finished and requested the agreed P11/P12 planning and
implementation. P10b merged as df3144822ddd5694b9244ae29eb4a3c9e2815376;
[merged-main CI](https://github.com/TravisMa07/DetectBridge/actions/runs/43679437257)
passed. This records authorization to proceed, not an invented semantic-review
approval. P11 and P12a run in separate worktrees from that same base; P12b remains
dependent on P12a's authorized merge and complete P12 acceptance remains separate.

P11 child commits f78e221/f764907/eb44769/f82e83b provide design/expectations,
isolated Gradle integration, adapters and qualification. Orchestrator-owned CI/dev
gates, inventories, source-signature verifier and System/Data attribution fix are
being integrated for a draft PR. See [subsystem ledger](p11-ledger.md). Recorded
Windows accounting is preservation/skip evidence; no eligible recording claim
is made without trusted host bindings. No services, P13 pipeline, release or
authorized merge is implied.

P11 draft PR #38 at 4f741c2 passed all required AMD64 jobs in run 43684323177,
including Windows, shared Java, legacy/mapped detection and existing transport/
writer gates. It remains unmerged with trusted recorded Windows host bindings
missing and owner review outstanding.

P12a's isolated offline core is now integrated for review on
feat/p12a-linux-adapters, stacked above P11 only to serialize shared changes. The
real local OpenSSH9 capture has 11 original messages, two eligible success/failure
events and nine unsupported diagnostics, with immutable byte/context/terms review
and independent adapter/evaluator accounting. No P12b checkpoint qualification or
recorded eligible audit claim is made. See the P12 ledger for exact heads/evidence.

## P12b planning after adapter merges

P11 #38 and P12a #39 merged as 46fb080 and 9ea1c68 respectively. P12a PR CI passed;
merged-main run 43750911904 was still in progress when the next plan was written.
The [P12b implementation plan](p12b-plan.md) covers checkpointed Linux assembly,
bounded output intents, timers, real Kafka/Flink failure qualification and exact
accepted-input accounting. It is a proposal, not implemented recovery evidence.
Recorded audit eligibility, Windows host binding and independent owner semantic
review remain separate acceptance items; no P13 readiness is inferred from merges.

## P12b implementation and qualification

The owner authorized the P12b plan and implementation. The initial P12a
merged-main run 43750911904 failed P10 incompatible restore with an unclassified
cause; one unchanged failed-job rerun passed. No acceptance was relaxed. P11 #38
and P12a #39 are merged; earlier unmerged/AMD64-pending entries above describe
historical checkpoints rather than their current integration status.

The checkpointed Linux implementation, prepared transition model, source/binding
contracts, local evidence registration and real conditional CI/dev gate are now
on feat/p12b-linux-qualification. The [P12b ledger](p12b-ledger.md) records exact
artifact/runtime results, failed attempts, final-head evidence and remaining gates.
No P13 production wiring, recorded audit eligibility, owner semantic approval,
merge authorization or release is inferred from these checks.

Final P12b ARM64 qualification passed on the artifact recorded in its ledger:
52 default inputs, 83 logical documents, 93 physical rows including 10 stable
recovery duplicates, all five actual required-sink failures, real broker pause,
TaskManager/JobManager/checkpoint recovery and both pressure profiles. Local locked
checks passed with 133 Python regressions and combined Java/semantic consumers.
Draft PR #42 targets main; actual linux-assembly-verification and shared AMD64
jobs were created. Final-head AMD64 CI, owner review and merge remain pending.

## P12c inspection and next slice

PR #42 is observed merged as e2d06c3. Its final-head AMD64 run 43768117676
passed; merged-main repository qualification 43804124770 was still in progress
at inspection (successful dependency-automation runs do not establish that gate).
It subsequently passed all required jobs. Earlier pending/unmerged P12b entries
describe historical checkpoints.
[Next-PR design](p12c-design.md): qualify the already reviewed local OpenSSH9
recording through P12b checkpoint recovery and an isolated replay, preserving all
11 originals and independent per-record expectations. No audit recording or Windows
host binding is invented, and no owner semantic approval or P13 readiness follows.

The owner expanded P12c to sustained roadmap work. A separate-kernel audit capture
now has pinned local-use provenance, trusted guest/boot bindings and independently
reviewed membership. Atomic audit replay and three real compiler/evaluator cases
passed on all 30 original rows. The [P12c ledger](p12c-ledger.md) preserves exact
artifacts, failures, runtime qualification and remaining owner/Windows gates.

P12c final local evidence passed: corrected audit context/1.1.0 across all three
frozen rule cases, 146 Python regressions, combined Java/semantic consumers, full
ARM64 assembly/five-sink/broker/recovery and both resource profiles, plus final-
artifact real auth checkpoint restore and isolated replay. Draft #43 remains
unmerged. Exact artifact IDs, failed attempts and remaining gates are in its ledger.

The final P12 technical evidence gap is now qualified: real recorded audit group
checkpoint/TaskManager/deadline recovery and eligible-event sink failure/restore,
with both complete isolated runs and all 63 record/control admissions accounted for.
[Acceptance map](p12-acceptance.md) distinguishes bounded implementation completion
from pending owner semantic review, actual PR-head CI and authorized integration.

## P13 prerequisite refresh — 2026-11-16

Main/origin-main remain c024497. P12c #43 explicitly records owner completed
semantic/completeness review and merge authorization; historical pending entries
above do not reopen that review. Exact final-head AMD64 run 43812450381 attempt 2
passed on adf71f8 after unchanged rerun of the pre-test Maven HTTP 429 failure.
Merged-main run 43873905332 subsequently passed, including actual
linux-assembly-verification and required-checks. Optional recorded jobs and
unaffected Windows verification were skipped.

P08 merged-main run 43652317692 passed actual writer and required-checks jobs;
its metadata-only writer needs explicit P13 projections/configuration/permissions.
Rehashed Windows payloads and metadata still provide no trusted recorded bindings.
The owner reports no additional authoritative evidence. P11 semantic acceptance
remains unresolved. [P13 design](p13-design.md) records exact missing evidence and
bounded delivery/acceptance slices. No runtime implementation, handoff-only PR,
merge or release was performed.

## P13a compact outputs and actual offline consumers

Refreshed origin/main is 4ac31fa. P11 #45 is owner-merged after explicit bounded
semantic acceptance; actual merged-main 43900545102 passed applicable jobs.
P08/P11/P12 bounded prerequisites are complete; historical pending text above is
not a reopened blocker or invented older review history.

[P13a decisions](p13a-design.md) freeze wire shapes, bounds and domain-separated
identities. Compact mapped evaluation accumulates three fixed bit sets rather
than materializing legacy per-rule diagnostics. Separately versioned tagged-event,
detection and diagnostic outputs have actual Windows, authentication and audit
offline producers/verification consumers. Legacy result APIs remain compatible.
[P13a ledger](p13a-ledger.md) records actual checks and limits. Production P13b
wiring, P13c search, complete source-to-search/recovery qualification, owner review,
merge and release remain separate. No checkpoint or P08 index is adopted/changed.

## P13b integrated runtime

P13a #46 is owner-merged as e09c271; exact PR-head and merged-main 43954609201
passed every applicable job. The [P13b design](p13b-design.md) and literal counts
were committed before implementation. The isolated Kafka/Flink job uses actual
Windows/Linux adapters, P12 prepared transitions and compact attributed evaluation
before committing bounded output intents. New topics/groups/checkpoint bindings
and the explicit runtime output profile preserve existing P07–P12 deployments.
[Qualification](p13b-ledger.md) records actual source, restart, producer rejection,
checkpoint and replay evidence, failures and exact artifacts. P13c search/full P13
recorded source-to-search acceptance, owner merge and release remain separate.

## P13c search writer

Owner-merged P13b #47 (500ffc7) is the base. Owning search decisions and independent
literal vectors preceded implementation. The separate writer mode preserves P08
and P13b state/contracts; [design](p13c-design.md) and [ledger](p13c-ledger.md) record
actual projection, permission, delivery/failure and qualification boundaries.
Recorded source-to-search/full P13 acceptance and owner merge remain separate.

## CI-01 activation qualification diagnosis

CI-01 owns only the separate [RCA diagnostic delivery](ci-01-design.md), based on
frozen P15b6e1ed1c with PR base `feat/p15b-worker-activation`. The CI-01
implementation agent owns controller instrumentation, qualifier, CI/cache wiring
and status integration; a read-only independent agent reviewed expectations and
the actual diagnostic diff. Heavy runtime qualification remains serialized.
[Evidence and pending gates](ci-01-ledger.md) are separate from P15/#15/#61,
which remain parked/dependent. No production contracts, artifacts or architecture
decisions are changed and no owner acceptance, merge or release is inferred.

CI-01 continuation uses native44641731135 stage evidence and independently
checked101-wire ACK-only mechanics to select the existing128 qualification bound.
The optional native diagnostic job serializes both mechanics cases and actual
production faults; default all14 and strict120s/exact-checkpoint proofs remain.
Local mechanics and review are attributed in the owning ledger; native improvement
is unclaimed until the corrected exact source is qualified.

The owner approved CI-01 option A after freeze4339ff4; ADR 0015 owns the accepted
qualification preparation boundary. Integration owns runtime/helper/qualifier/CI
edits. A separate agent authored independent guard tests; read-only implementation
review found token/intent/early-error gaps that were fixed. Heavy actual worker
qualification remains serialized and private evidence stays outside upload globs.
The same-head search failure remains a separate diagnostic concern, not a P13
semantic change in this PR. CI-01/PR63 stay gated on fresh native/repeatability.

## P17a management API

Base 36749f2 and [expectations](p17a-design.md) at 992ac4e. The metadata owner
implemented PostgreSQL migration, concurrency and recovery. The lifecycle owner
implemented the candidate-validation adapter. Integration owns HTTP, operator
qualification, CI and status. Independent review covered authorization, malformed
candidates, pagination and restart across the PostgreSQL/P15 boundary.
[Operator guide](management-api.md).

The [P17a ledger](p17a-ledger.md) records local results, failures and open gates.

## P17b management jobs

Stacked on P17a a248349 with owner authorization. The [design and expectations](p17b-design.md)
were frozen at 18df1f9 before implementation. Activation and archive replay
owners implemented their operation adapters and actual runtime qualifications.
The storage owner implemented schema 3 and fair redispatch. Integration owns
the authenticated routes, worker configuration, CI and qualification harness.
The independent reviewer inspected authorization, retries and authority boundaries.

The [P17b ledger](p17b-ledger.md) attributes runtime and repository checks and
records the owner and integration gates.

## P18 operator administration

Based on P17 main at `42a0a55`. The [contract and browser expectations](p18-design.md)
were frozen at `1b6df0b`. The [operator guide](management-api.md#run-the-rule-administration-ui)
describes the loopback browser and worker configuration.
The [qualification ledger](p18-ledger.md) records the tested implementation,
signed commands, browser evidence and open gates.

## P19 operator console

Started on P18 main at `49d6e5e`. The [design](p19-design.md) records producer
boundaries and bounded queries. The [browser expectations](p19-expectations.md)
were frozen at `d24e95f`. The [P19 ledger](p19-ledger.md) tracks local checks,
native qualification and owner review.

## P20 capacity measurement

Base `7b454b4`. [Design](p20-design.md) and [independent expectations](p20-expectations.md)
were frozen in `2272ae5`. The [operator guide](capacity.md) describes the
isolated Java and P13 source-to-search measurements, offline report and
authenticated completed-run viewer. The [qualification ledger](p20-ledger.md)
separates local burst evidence from continuous capacity and release gates.
