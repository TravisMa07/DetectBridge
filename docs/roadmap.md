# Delivery roadmap and decision ownership

P01–P12 implementations are merged. The owner accepted bounded P09/P10 semantics
and completeness limits on 2026-11-17 after reviewing the [exact expectation
packet](p13-prerequisite-review.md); issues #9/#10 are closed. P11 controlled-source
completion #45 is owner-merged as 4ac31fa with exact-head and merged-main
qualification; older public Windows recordings still lack trusted host identity.
P12c #43 is owner-merged as c024497 with completed owner semantic/completeness
review and successful merged-main checks. Issues #11/#12 are closed after the
[P13 prerequisite audit](p13-acceptance.md), which preserves every earlier failure.
P13a–c are merged bounded slices; P13c merged-main integration failed. P13d adds
original source-to-search qualification and the remaining acceptance packet.
The owner accepted bounded P13 semantics and merged #49 as `07e5382`. Final-head
44202078968 and actual merged-main 44206958555 passed every applicable job and
required-checks. Issues #1–#13 are closed, project cards P01–P13 are Done and
M0–M4 are closed. P14 implementation is in progress; private recorded AMD64 qualification
remains unavailable within the accepted P13 limits. See the [implementation ledger](implementation-ledger.md)
and [P13 acceptance map](p13-acceptance.md) for exact evidence and limits.
P numbers are planning IDs, not GitHub PR numbers. Milestones require their
acceptance evidence and authorized merges; documentation alone does not complete
a milestone.

## Milestones

| Milestone | Work | Exit gate |
| --- | --- | --- |
| M0 — Repository foundation | Bootstrap, P01–P02 | Public documented repo, real checks, usable contribution/decision workflow |
| M1 — Contracts and evidence | P03–P05 | Pinned Windows/Linux evidence enters reproducibly under explicit contracts |
| M2 — Working transport | P06–P08 | Recorded events traverse local stack with accounted delivery outcomes |
| M3 — Detection proof of concept | P09–P10 | Independent expected matches pass; unsupported features fail explicitly |
| M4 — Source integrity | P11–P13 | Both sources evaluated with traceable evidence and distinct quality outcomes |
| M5 — Recovery and configuration | P14–P16 | Qualified recovery, pinned historical evidence and visible preservation limits |
| M6 — Operator experience | P17–P19 | Operator can configure, test, inspect and troubleshoot supported workflows |
| M7 — Release qualification | P20–P21 | Exact candidate meets v0.1.0 acceptance suite |

Numbering is the intended sequence; explicit dependencies govern scheduling.
Independent design work may proceed earlier. Split oversized work into coherent
PRs without losing its acceptance gate. Do not implement all milestones in the
bootstrap commit. Instrumentation, security and docs accompany each owning PR.

## Bootstrap — initial local seed

Deliver overview/status, license/content policy, accepted architecture, SDLC,
roadmap, contribution/security guidance and ignore rules. Check contents and
relative links, initialize `main`, and create the local seed commit. Present the
exact contents and commit before publication. Confirm GitHub owner/repo first.
No application scaffolding, runtime capability claims or release tag.

## M0 — Repository foundation

### P01 — Governance, CI and remote repository policies

- Depends on: reviewed/published bootstrap.
- Deliver: issue/PR templates, real hygiene checks, `required-checks` aggregate,
  milestones/issues/project board, private security reporting and branch policies.
- Resolve: check tooling and versions, trigger/applicability logic, board fields,
  repository permissions and administration limits.
- Acceptance: positive and intentional-failure checks demonstrate enforcement;
  docs-only PR avoids runtime services; protections and merge settings are read
  back from GitHub; owner retains merge authorization.
- Boundary: no passing dummy component jobs, no production service implementation.

### P02 — Language tooling and local conventions

- Depends on: P01.
- Deliver: uv, Gradle Wrapper and npm conventions, pinned compatible toolchains,
  dependency lockfiles where applicable, shared local/CI verification entrypoints.
- Resolve: exact runtime/build versions, workspace paths and formatting/type tools.
- Acceptance: clean checkout can run documented bootstrap/build commands on
  supported development architecture; toolchain incompatibilities fail clearly.
- Boundary: do not claim service behavior from toolchain smoke checks.

## M1 — Contracts and evidence

### P03 — Event/source contracts, identity and time

- Depends on: P02.
- Deliver: versioned event/source schemas, examples and validation cases.
- Resolve: ECS version/subset, required fields/namespaces, source identity,
  event/detection/replay IDs, timestamp fallback and quality, schema evolution,
  source capabilities and blocking conditions.
- Acceptance: Windows/Linux examples distinguish event code from occurrence ID,
  absent from failed extraction, and occurrence from ingestion time; incompatible
  contracts fail visibly. Document expansion hooks and consumer compatibility.

### P04 — Dataset catalog, licensing and acquisition

- Depends on: P03.
- Deliver: selective acquisition, pinned manifests, cache and provenance records.
- Resolve: initial scenarios/formats, artifact-specific terms, checksums, safe
  archive extraction/size limits, labels and conversion provenance.
- Acceptance: repeated acquisition produces identical artifacts; corruption is
  rejected; Windows/Linux selections have documented rights/context. No bulk
  downloaded corpus enters Git. Unknown labels remain unknown.

### P05 — Replay CLI and run isolation

- Depends on: P03, P04.
- Deliver: replay reader, rate control, preserved/time-shifted timestamp modes,
  explicit run identity and output isolation contract.
- Resolve: input framing, ordering, pacing, bounded buffers, interruption/resume,
  timestamp shifts and dataset-end signaling. Kafka execution is wired in P07.
- Acceptance: repeated fixture playback is attributable and reproducible; original
  evidence is unchanged; separate runs cannot collide with live output identities.

## M2 — Working transport

### P06 — Resource-limited local environment

- Depends on: P02, P03.
- Deliver: core/full Compose profiles, pinned compatible images, private networking,
  persistent volumes, health checks, credentials and start/stop documentation.
- Resolve: versions, memory/CPU/disk allocations, exposed interfaces, storage
  mounts, image architectures, readiness and clean-reset procedures.
- Acceptance: local ARM64 start/stop preserves intended state; full profile adds
  OpenSearch; optional dashboards are not required; no default shared secrets.

### P07 — Kafka/Flink transport path

- Depends on: P05, P06.
- Deliver: ingestion acknowledgment, Kafka sources/sinks, checkpoints and metrics;
  wire replay into transport.
- Resolve: topics/partitions, keying, acknowledgment policy, checkpoint cadence,
  error contracts and retention assumptions.
- Acceptance: accounted fixture counts traverse Kafka → Flink → Kafka; restart
  behavior and acceptance boundary are documented; no detection claim yet.

### P08 — OpenSearch writer

- Local status: synthetic and four-artifact recorded ARM64 qualification passed;
  see the [validation record](writer.md#local-validation-record). Native AMD64 CI
  passed on the merged commit; merge does not establish unrecorded review.
- Depends on: P07.
- Deliver: idempotent indexing, error index/quarantine, per-item retries and metrics.
- Resolve: index templates, IDs, batching, retry bounds, permanent failure classes
  and sink offset acknowledgment.
- Acceptance: partial bulk failures are handled individually; outage/recovery
  preserves accounted inputs; replay does not overwrite live results.

## M3 — Detection proof of concept

### P09 — Compiler and evaluator vertical slice

- Local status: merged #34; technical qualification passed. The owner accepted
  bounded semantics and completeness limits on 2026-11-17; issue #9 is closed.
  See the [exact expectation packet](p13-prerequisite-review.md).

- Depends on: P03, P07.
- Deliver: pySigma parser/validation integration, execution-plan compiler and
  minimal Java evaluator together, integrated into a Flink path.
- Resolve: pySigma version/license obligations, plan format/version, minimum
  constructs, type/case/null behavior, regex safety, resource limits and errors.
- Acceptance: independently reviewed normalized fixtures prove complete
  YAML → plan → Java → matches behavior. Unsupported constructs fail explicitly;
  no per-event Python calls. No native-engine comparison prerequisite.

### P10 — Compatibility matrix and mapping coverage

- Local status: P10a/P10b merged with ARM64/AMD64 qualification evidence. The
  owner declared P10 finished and authorized P11/P12. Bounded independent semantic
  review was accepted on 2026-11-17; see the [exact packet](p13-prerequisite-review.md)
  and [design notes](p10b-design.md).

- Depends on: P04, P09.
- Deliver: supported-feature matrix, semantic regressions, mapping validation and
  source-aware rule selection. Preserve candidate rule provenance.
- Resolve: added modifiers, list/boolean/negation behavior, field mapping
  capabilities, corpus compatibility and compile-time diagnostics.
- Acceptance: meaningful positive/negative/edge expectations; supplementary
  pySigma comparisons do not replace independent expectations. Optimized rule
  selection matches exhaustive supported evaluation.

## M4 — Source integrity

### P11 — Windows adapters and quality

- Local status: bounded Security/Sysmon adapter and offline runner merged in #38
  after AMD64 CI; recorded preservation accounting passes, but no recorded eligible
  coverage for the old public recordings is claimed without trusted host bindings.
  The [controlled capture completion](p11-recording-review.md) received bounded
  owner semantic acceptance and is owner-merged in #45 as 4ac31fa. Exact-head
  43884159909 and merged-main 43900545102 passed; issue #11 is closed.
  See [design](p11-design.md).

- Depends on: P04, P10.
- Deliver: source contracts/adapters for selected Security and Sysmon formats,
  ECS mappings and quality/capability diagnostics.
- Resolve: provider/event versions, XML/JSON framing, decoded fields, timestamp
  quality and source-specific eligibility; legitimate missing command-line data
  must not automatically be called parser corruption.
- Acceptance: recorded fixtures distinguish unsupported sources, missing capture
  capability, parse failure and actual nonmatches; originals remain accessible.

### P12 — Linux adapters and audit assembly

- Local status: P12a bounded offline core merged in #39 after AMD64 CI, with real
  local OpenSSH9 recording qualification. P12c adds one reviewed local eligible
  audit slice, offline evaluation and real audit/auth checkpoint recovery; bounded
  implementation/local evidence is complete. Owner semantic/completeness review
  is complete per #43; merged-main CI passed in run 43873905332. P12b #42 is merged
  with ARM64/AMD64 and merged-main evidence. Bounded P12 acceptance/integration
  is complete; see the [acceptance map](p12-acceptance.md).

- Depends on: P04, P10.
- Deliver: audit execution and selected authentication adapters, bounded keyed
  assembly state, closure metadata and membership manifests.
- Resolve: exact authentication format, grouping identity, boundaries/timeouts,
  argument/path preservation, late-key retention, conflicts and overflow behavior.
- Acceptance: interleaved hosts/runs cannot merge; repeated/out-of-order records,
  incomplete groups and multiple paths are tested. Closure is not proof of
  completeness. Known-bad evidence is retained with skipped-detection reasons.

P12b checkpointed qualification is merged in #42; final-artifact ARM64 and
final-head AMD64 and merged-main qualification passed. The owner expanded
[P12c](p12c-design.md) from opt-in authentication checkpoint qualification to a
reviewed local audit capture, atomic replay and independent source/evaluator
acceptance evidence. Its [ledger](p12c-ledger.md) tracks qualification separately
from owner semantic review and full P12 acceptance.
See the [ledger](p12b-ledger.md) for exact evidence and limits. P12 acceptance
is recorded in the acceptance map; P13 acceptance is not implied.

### P13 — Integrated enrichment and evaluation outcomes

- Local status: [P13a](p13a-design.md) implements compact evaluation and attributed
  outputs through real offline Windows/Linux consumers; [qualification](p13a-ledger.md)
  remains separate from owner review and merge. P08/P11/P12 bounded prerequisites
  are complete. P13a #46 is owner-merged as e09c271 with exact-head and merged-main
  qualification passed. [P13b runtime](p13b-design.md) is owner-merged in #47 as
  500ffc7 with ARM64 and final-head native AMD64 qualification passed.
  [P13c search](p13c-design.md) is owner-merged in #48 as 0f6d758.
  Final-head native checks passed; merged-main integration failed.
  [P13d](p13d-design.md) implements opt-in original-recording qualification and
  the [acceptance map](p13-acceptance.md). ARM64 recorded/integration/search and
  every applicable native AMD64 check passed on implementation head 1645359.
  Final-head 8581887 passed 44202078968. The owner accepted bounded semantics
  and merged #49 as 07e5382; actual merged-main 44206958555 passed. P13 is Done
  within accepted scope; historical failures and private recorded AMD64 limits remain.

- Depends on: P08, P11, P12.
- Deliver: tagged events, linked detections and quality/configuration diagnostics.
- Resolve: match metadata, diagnostics aggregation, evidence references and
  enrichment-version recording.
- Acceptance: both platforms run end-to-end; matched/unmatched/inapplicable/
  blocked/skipped/error remain distinct. Avoid per-event-per-rule output explosion.

## M5 — Recovery and configuration

### P14 — Archive and historical/current replay

- Readiness: P05 and [P13 acceptance](p13-acceptance.md) complete; the owner merged
  P14a #50 as cd6f46e. Merged-main run 44232624596 attempt 2 passed on that exact merge after an
  unchanged toolchain HTTP 429 retry; attempt 1 remains failed.
  The [owning proposal](p14-design.md), [independent matrix](p14-expectations.md)
  and [ledger](p14-ledger.md) scope P14a–c. P14a schema/vector freeze e9b6143
  precedes local archive implementation on `feat/p14a-durable-archive`; qualification
  and owner/merge gates remain separate. [P14b design/expectations](p14b-design.md)
  freeze 5922901 precedes historical replay implementation on qualified P14a main.
  P14b implements bounded [historical replay](historical-replay.md), with its own
  [qualification and owner gates](p14b-ledger.md); the owner merged #51 as 943d143
  and actual merged-main attempt 2 passed. P14c1 implements bounded explicit
  [current-policy replay](current-replay.md) after freeze b068b53, with its own
  [qualification and acceptance gates](p14c1-ledger.md). Retention/deletion, controlled
  recorded reuse, P05 import and complete milestone acceptance are owned by the final
  [P14c2 design/expectation freeze](p14c2-design.md), stacked on qualified P14c1
  head 8e4c832. Its [managed implementation](archive-maintenance.md) passed local
  ARM64 fault, approved-original P05 and controlled-recording
  [qualification](p14c2-ledger.md); native run
  44449578701 passed on 7b9520c. Owner merges #54/#52/#55 share the single
  merge object f44c9f9; actual merged-main push run 44458422172 attempt 1
  passed all applicable jobs and required-checks. The owner explicitly accepted
  bounded [milestone completion](p14-acceptance.md) in this continuation session;
  issue #14 and its project card are complete, with all recorded limits retained.
- Depends on: P05, P13.
- Deliver: durable archive segments/manifests, pinned artifacts, historical
  membership replay and current-policy reprocessing.
- Resolve: atomic segment commits, offsets, compression, retention/budgets,
  corruption handling, retrieval and preservation of enrichment inputs.
- Acceptance: commit offsets only after durable writes; recover interrupted
  archives; historical pinned results reproduce on qualified fixtures; current
  replay remains isolated. Document unsupported reproduction limits explicitly.

### Merged activation and search diagnostics

On 2026-11-27, #61 and #65 were merged at `3fe77bbf570e59521633a218288f2144e2159113`.
The [main push run 46098720010](https://github.com/TravisMa07/DetectBridge/actions/runs/46098720010) passed all 20 applicable jobs on that commit,
including activation, search, archive, both replay modes, maintenance and required-checks.
[CI-02 closed on December 9](https://github.com/TravisMa07/DetectBridge/issues/64#issuecomment-7541216216).
The native regression verified a later measured stale policy read. The original
restoration failure lacks a readback trace and its cause remains unknown.

### Historical CI integration status — 2026-11-20

CI-01 [#62](https://github.com/TravisMa07/DetectBridge/issues/62) is closed/Done
in its approved feature-integration scope. Owner-merged #63 is e2bec696; direct
native44667068167 passed all14,103 admissions,232 logical/233 physical and owned
stopped. PR61 testmerge44667000920 passed separately; no main/P15 merge follows.

CI-02 [#64](https://github.com/TravisMa07/DetectBridge/issues/64), project4,
In progress, owns separate search-policy diagnostics on e2, targeting
`feat/p15b-worker-activation`. [Design](ci-02-design.md),
[expectations](ci-02-expectations.md) and [ledger](ci-02-ledger.md) separate
observability from an unproved behavioral fix. #61 remains Draft/parked;
P15/P16 feature work is not resumed. Bounded diagnostics and component checks are
implemented; one local runtime attempt failed initialization before policy calls.
Final-artifact native/D12 qualification and cause/stabilization remain open.

Historical CI-01 snapshot (superseded by integration status above):

### CI-01 — Native activation CI diagnosis and stabilization

- [Issue #62](https://github.com/TravisMa07/DetectBridge/issues/62), In progress,
  blocks P15b #61 (Draft/parked) and dependent P15/P16 continuation.
- Owns native stage measurements, controlled authenticated finite-backlog mechanics
  and only a demonstrated CI correction. [RCA design](ci-01-design.md) and
  [evidence ledger](ci-01-ledger.md) preserve the unchanged120s/all14 gate.
- Separate PR targets frozen P15b branch `feat/p15b-worker-activation` at6e1ed1c;
  native qualification, owner acceptance/merge and merged-main remain open.
- Native diagnostic run44641731135 measured repeated drain/commit round trips
  dominating small-prefix observation. Frozen signed-backlog mechanics support
  amortizing those calls at the existing128 bound; exact native correction
  qualification remains pending. P15b stays parked.
- c42 native PR all14 passed, but the same-source dispatch failed the real30s
  open-group closure schedule. A new publication-preparation boundary is proposed
  and owner-approved in ADR 0015. Its scoped A preparation is implemented, with
  guard/focused qualification and fresh native repeatability gates tracked in the
  ledger. PR63 remains Draft, with no CI stability/readiness claim.
  Independent search failure needs a separate CI diagnostic item.

### P15 — Rule lifecycle, activation and rollback

- Readiness: P10/P13 and bounded owner-accepted P14 are complete.
  [Owning design](p15-design.md) and [independent cases](p15-expectations.md)
  precede production code. P15a owns candidate lifecycle/control preparation;
  P15b owns actual worker activation/convergence/rollback after P15a merged gates.
  P15a [candidate lifecycle](rule-lifecycle.md) is implemented with passing
  [local and native PR qualification](p15a-ledger.md). Owner-authorized regular
  merge #57 is f44403e; actual merged-main push run 44472864062 attempt 1 passed all nineteen applicable jobs and required-checks.
  [P15b design](p15b-design.md), closed contracts and
  [independent cases](p15b-expectations.md) were frozen in `0a41ee4` before
  production code. P15b1 is implemented with fourteen bounded synthetic ARM64
  runtime scenarios passed; [merged-main qualification](p15b1-ledger.md) passed on 3fe77bb.
  The [P15b2 design](p15b2-design.md) owns the lifecycle archive and replay boundary.
  The [P15b2 qualification ledger](p15b2-ledger.md) records passing ARM64 and
  native AMD64 public synthetic archive and replay runs. The [P15 acceptance
  map](p15-acceptance.md) records owner acceptance on December 8, 2026. Issue #15 and its card are Done.
- Depends on: P10, P13, P14.
- Deliver: immutable bundles, staging, worker acknowledgments, convergence state,
  rollback and version attribution. No exposed unauthenticated management endpoint.
- Resolve: config topic protocol, monotonic revisions, worker membership,
  stale/reordered updates, failure/timeouts and safe old-version retention.
- Acceptance: events record actual active bundle; failed candidates preserve
  prior valid state; joining/restarting workers converge; rollback is tested.

### P16 — Failure and preservation qualification

- Done for the bounded single-host profile. The [dated closeout](https://github.com/TravisMa07/DetectBridge/issues/16#issuecomment-7539822204)
  records 13 physical inputs accounted for on ARM64 and AMD64 and the merged-main check.

- Depends on: P14, P15.
- Deliver: recovery scenarios, backpressure, late-evidence association,
  disk-pressure/retention coordination and operator runbooks.
- Resolve: finite-outage envelope, stop-admission thresholds, retention versus
  archive lag, quarantine exhaustion and restart sequencing.
- Acceptance: fault injection accounts for accepted evidence as output, durable
  quarantine or visible backlog; no intentional silent shedding; immutable late
  events are linked for replay; laptop/disk-failure limits are explicit.

## M6 — Operator experience

### P17 — Authenticated management API

- Completed on main at `42a0a55`. [Owner closeout](https://github.com/TravisMa07/DetectBridge/issues/17#issuecomment-7563915145).
  [P17a](p17a-design.md) owns the authenticated validation workflow
  and PostgreSQL migrations. [P17b](p17b-design.md) implements signed activation,
  rollback, convergence observations and isolated historical/current replay jobs.

- Depends on: P15, P16.
- Deliver: modular versioned API, persistent metadata, authenticated administration,
  audit history and jobs for long operations.
- Resolve: API shapes, auth/session policy, secret references, pagination, job
  idempotency, database migrations, permissions and API error contracts.
- Acceptance: unauthorized mutations fail; inputs use existing validators;
  activation/replay progress and failure are inspectable; migration/recovery tested.

### P18 — Source/rule administration UI

- Implemented on the P18 branch. Local browser qualification passed for candidate
  preparation and signed two-worker activation and rollback. See the [contract](p18-design.md)
  and [qualification ledger](p18-ledger.md). Owner review and merged-main CI remain open.
- Depends on: P17.
- Deliver: source readiness, imports, validation, sample testing, staging,
  activation/convergence and rollback views.
- Resolve: UX states, accessible forms, editor behavior and error presentation.
- Acceptance: focused browser workflows use the same APIs; sample tests use the
  production Java evaluator; failures cannot appear as successful activation.

### P19 — Operations, detections and replay UI

[Operator console design](p19-design.md) and [browser expectations](p19-expectations.md).

- Depends on: P18.
- Deliver: pipeline health, evidence/detection inspection, quality gaps and replay.
- Resolve: query boundaries, pagination, retention indicators and metric displays.
- Acceptance: operator can trace evidence and versions, distinguish skip from
  nonmatch, diagnose backlog and start isolated replay; no infrastructure editor.

## M7 — Release qualification

### P20 — Capacity report

- Depends on: P19.
- Deliver: repeatable component/end-to-end benchmarks, a report and a Capacity
  view for completed measured runs. Identify hardware, versions, source mix,
  distinct rule count, load-generator limits, warm-up and duration. Link
  throughput, latency, memory and backlog curves to measurement artifacts.
- Resolve: corpus sizes/mix, supported distinct-rule counts, warm-up, duration,
  load-generation limits and performance regression thresholds.
- Acceptance: declared hardware and versions, throughput/latency/memory/backlog
  curves, real versus synthetic workloads, no unsupported capacity claims.

### P21 — Release readiness

- Depends on: P20.
- Deliver: clean-install/upgrade/backup qualification, Linux ARM64/AMD64 checks,
  release notes, licenses/SBOM, checksums, pinned artifacts and operational limits.
- Resolve: artifact publication, exact candidate, compatibility matrix and
  supported rollback procedures.
- Acceptance: all milestone gates pass on exact candidate; owner authorizes
  immutable v0.1.0 publication. Do not release merely because a deadline arrives.

## Post-v0.1.0 expansion milestones

Define detailed acceptance criteria before decomposing these into PRs:

1. Deterministic attack chains: supported standard Sigma correlation, event-time
   state bounds, evidence linkage and tested late-event/entity policies.
2. AI assistance: local and hosted providers, bounded/redacted input, evidence
   attribution, human activation and failure isolation from the core pipeline.
3. Selective forwarding: shadow measurements, policy review, confirmed archive
   availability and quality/coverage-aware routing.
4. Distributed deployment: orchestration, shared storage, scaling, replication,
   failure recovery and upgrade qualification as separate concerns.

No calendar or throughput commitment exists. Use milestone evidence and measured
implementation progress to estimate schedules later.
