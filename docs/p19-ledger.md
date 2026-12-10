# P19 operator console qualification

Issue #19 started from P18 main `49d6e5e`. Commit `d24e95f` froze the
[design](p19-design.md) and [independent browser expectations](p19-expectations.md).
The [operator guide](management-api.md#operate-the-investigation-console)
covers the listener, observer, search reader, archive verifier and job worker.

## Checks and evidence boundaries

| Check | Evidence and scope |
| --- | --- |
| Replay progress regression | Before the presentation fix, rendering P17 replay progress raised TypeError on participants.map. The production component now distinguishes historical units, current schedule steps and activation acknowledgments. |
| Named administration | Local Chromium exercised reviewed plan/candidate/suite selection through authenticated HTTP, PostgreSQL and the P18 worker. The operator selected digests by label, inspected failed and passing cases and recovered the original job after a dropped response. Initial setup lacked the pinned logging dependency; the first selector run also exposed an ambiguous accessible name. The corrected browser run passed. |
| Observation semantics | Independent 40/40, 46/40, 46/46 offset cases exercise the six-record peak, zero arrivals on recovery, physical drill-down and 45-second freshness boundary. Separate cases cover query denial, unavailable measurements and unknown scope. |
| Timeline, search and result qualification | The search gate exercises actual P13c indexing. The management gates own console access and verified archive selection. Attribute each native result to the actual run and revision before milestone completion. |

## Local native checks before the first implementation push

On macOS ARM64, the P16 retained-prefix exercise reconstructed a private copy
of the earlier synthetic capture, verified the prefix against its original
executor receipt, and followed its five-member audit event through Chromium,
the loopback API, PostgreSQL 17 and the actual JVM executors. Both replay modes
used policy A in this capture. The historical run committed one unit. The
explicit current run recovered after the first of six schedule steps committed.
The browser resolved all result digests, recovered the same job/key after a
dropped POST, observed denial and a withheld result, and returned to its pinned
timeline. Appending the next verified archive segment to the disposable copy
after preview produced `replay_preview_changed` and zero derived outputs.

The first run exposed a race in how the browser test saved the timeline URL.
The corrected command passed on attempt `ecbb5528551a4cc29e92cbd75890705e`.
Its sanitized report SHA-256 is
`1c8eebf0977ff3f4ef5244991d4d383ef68ee9b283ff8ee5c8c64f98e1c2c287`.
The report records the tested worktree's source and browser bundle digests.
The P16 run supplies replay evidence. The fresh P19 workflow owns the measured
lag drill-down and the current-B comparison on the same deployment.

```sh
PATH="$PWD/.cache/jdk/bin:$PATH" bash tools/management_test_postgres.sh \
  .venv/bin/python tools/management_replay_retained_verify.py \
  --qualification-root ../DetectBridge-p16
```

A separate Chromium regression used production HTTP, PostgreSQL and the real
cursor implementation with injected samples and prepared snapshots. It checked
failed, stale and quiet intervals and filter restoration across a concurrent
arrival. These controlled states supplement the live producer qualification.

## Pinned OpenSearch reader

A disposable ARM64 OpenSearch 3.9.0 node using the pinned image and TLS
reproduced a 400 on the first PIT search at `4c246e1`: its field sort rejects
an explicit format. Removing that option lets OpenSearch return its native
numeric sort token. The corrected reader returned timestamps ending in
.123456789Z and .123456787Z on consecutive pages, held a two-decision snapshot
across an insert and returned all three decisions on a fresh query. It also
returned three events in the selected interval and one event without a
searchable timestamp. The dedicated role denied writes and foreign-index reads.
These checks used synthetic indexed documents; the P13c producer-to-search
workflow supplies separate writer evidence. Local sanitized summary SHA-256:
`fb1c669663e436a2f7480c3ff48c450c315f3edc2c47c8c7324cfa81e9ff9d2f`.

## Retained inputs and retirement

With inputs-only discovery enabled, the native P16 browser/replay journey
passed again on attempt `6acfd026627b48ad9a8c72b179764181`. Report SHA-256:
`7b922ce8416ca25e2f53a8186dcd4daa9ff4a92b89637456d40c93a214feca71`. A separate catalog inspection of the retained P16
prefix found one tagged decision and one further input with a recorded receipt
and late-evidence disposition. The latter is inspectable in Replays and excluded
from replay selection and decision counts.

The [retirement exercise](p19-retention.md) used a disposable P14c2 archive.
Chromium opened a synthetic P13c projection through the production search
adapter, authenticated management API and PostgreSQL. The real managed reader
witnessed offset 6, then verified its retirement at floor 7, sequence 1.
A later occurrence of the same bytes at offset 7 remained independently
retained. With the receipt snapshot withheld, the browser still displayed
the original search projection and evidence digest. This exercise injected
the OpenSearch response transport and used actual managed archive operations.
A rejected collector refresh preserved the prior successful observation times.
The five-stage Chromium run passed on macOS ARM64, attempt
`dd1aa3dbc56041f49ddc875a8cda6e7b`. Its sanitized summary SHA-256 is
`9c5c549ab3d60741ac03287108ba4c542c43c86dc0bfeed9babdabecb8da3fb8`.
The management suite passed all 70 tests locally with PostgreSQL and Chromium
enabled. The Linux gates qualify their own pinned environments.

## Owner review — log explorer

The owner requested a readable log timeline, an event-level flow tree and
technical identifiers behind disclosures after reviewing the first console.
Commit `d50c6ea` records the expectations before this review revision.
Chromium checked the real archive-backed listener at 1440×900 and 390×844.
Selecting the audit row showed the original SYSCALL text and normalized
process fields. The five input records matched the independent synthetic
fixture. Opening the separate EOE input showed its late-evidence disposition.
The matched rule title was readable before opening its identifiers.

In the first browser run, a test still expected Overview on login. Another
run exposed contention between two native archive readers. The management
listener and replay worker now coordinate their access, and a background
refresh can retry one temporary native reader failure. The CLI regression
checks that the listener preserves reader-specific errors on direct startup.
The pinned P17 executor remains byte-identical, preserving existing resume
bindings. Binary and truncated content, object byte ranges, missing and
corrupt inputs, and disclosure controls have additional regression coverage.

The final retained-prefix run on macOS ARM64 explicitly verified five original
log strings in Chromium and all committed results after interruption. Attempt
`e5d2083adbb249a29ac5e8fc0ecc41f0` produced sanitized report SHA-256
`8d3b88dea0b99f5142e721f88b0af1a8558ea1c99ec2c8fa7e8f90e059c37aca`.
All 75 management tests passed with PostgreSQL and Chromium enabled. The
repository check ran 581 tests with 19 opt-in skips, and passed static checks.
The five-phase managed-retirement browser case also passed on the revised UI.

## Owner review — rule explanations

Commit `e6c3efc` freezes the original Linux A rule's executable selection
and the Windows A rule's user selection. The authenticated audit demo matched
the normalized field `process.executable` against `/usr/bin/whoami`. The
actual value was `/usr/bin/whoami`. Desktop and narrow-screen Chromium
checks activated the matched-rule shortcut and opened the original A YAML.
The distinct B selection `/bin/false` did not appear in the A explanation.
Compound conditions preserve grouping. The recorded result does not establish
which alternative in a successful multi-branch OR was visited. Such branch
results remain explicitly unproven. Technical identities stay collapsed.
The retained native Chromium journey verified the authored rule byte for
byte, checked the expected and observed executable, and completed both replay
modes. Its sanitized report SHA-256 is
`c9b4af0c69efa4e77f17b1777b5bb0afdf6ba991ecd267a13ac74b9805ca5cf5`
(attempt `588b610b02b848968de48795e4282a0f`). All 84 management tests
passed with PostgreSQL and Chromium enabled. The repository check ran 590
tests with 19 opt-in skips and passed lint, formatting and type checks.

In a separate ARM64 check, the production P13c Java writer projected a retained
P13b broker record. The production search detail adapter consumed that document
through an injected search response and verified the original rule, scope and
executable. A different plan or detection identity could not supply a condition.
When a projected field was missing, the verified original Sigma remained
accessible. Sanitized report SHA-256:
`7e17540ab9cdd854fceb43557344d71252a56faf88a077eacf9a176595096a69`.
An additional local OpenSearch node timed out during startup. The hosted
P13c gate exercises the real TLS transport and production writer together.

## Owner review — detection workflow and pipeline diagnostics

Commit `196ecc8` froze the graph relationships for the retained audit case.
The verified P16 occurrence produced 11 nodes and 10 edges. The five inputs
were SYSCALL, EXECVE, CWD, PATH and PATH at offsets 0 through 4. They linked
to one ordered manifest, then to the normalized event and its evaluation.
The evaluation had a tagged output and one matched rule with a linked
physical detection. The separate late EOE input linked to a receipt and a
preservation diagnostic. Its graph contained three nodes and two edges.

Desktop and narrow-screen Chromium checks exercised graph selection, raw
evidence, rule and Sigma inspection, focus restoration and browser Back.
The diagnostics reported sufficient integrity, eligible evaluation and
timeout closure. The source timestamp was 2026-01-01T00:00:00.001Z; first
observation was 2026-01-01T00:00:01Z. This occurrence supplied no received
or processed timestamp. The model regressions cover ambiguous outputs,
partial evidence, indexed references and bounded node and edge counts.
All 85 management tests passed locally with PostgreSQL and Chromium enabled.
The repository check ran 591 tests with 19 opt-in skips and passed lint,
formatting and static type checks. An initial graph run stopped at the final
worker dispatch. The complete rerun verified five original previews on
desktop and mobile, exact detection identity, late disposition, historical
replay and interrupted current replay recovery. Attempt
`4c3f00f658bc4993aad8ac5ee2098420` produced sanitized report SHA-256
`e4c69b1142e43a6aee5a77cb81d47e2d36c785f6da2481c379f7fce9862b40cf`.

## Reproduction

The native journey uses an isolated PostgreSQL database, freshly provisioned
two-worker deployment, bounded P16 archive and a real browser. Prepare the
repository toolchain, management dependencies, pinned Chromium, images and
compiled assets as for the existing management gates. Run:

```sh
export PATH="$PWD/.cache/node/bin:$PATH"
bash tools/management_test_postgres.sh uv run --locked python tools/management_console_verify.py
```

Inspect the sanitized summary in
`.cache/management-console-qualification/latest.json`. The attempt directory
contains source hashes. Local capture data, bearer tokens, deployment keys and
raw results stay private. A complete browser run requires observed backlog
growth and recovery, a trace under A after publication of B, independently
predicted historical/current decisions, unchanged archived bytes and receipt
agreement for both isolated results.

## Open gates

Native browser-journey evidence, final-head CI, owner acceptance, per-PR merge
authorization and successful checks on the actual merge commit must be recorded
before closing P19. P20 owns controlled capacity measurements.

## Analyst investigation stack

Based on the PR 78 activation qualification fix at `2c33d14`. Commit
`6df2b74` froze the five investigation expectations before implementation.
The event comparison regression initially produced no rule-field rows.
The source-field regression on the parent revision lacked the mapped field.
Both passed with the implementation.

The local repository check ran 593 tests with 19 opt-in skips and passed
lint, formatting, and mypy over 178 source files. The operator UI build,
presentation, evidence graph, activity, comparison, and source-span suites
passed. Both opt-in PostgreSQL and Chromium management browser cases passed.

The integrated Chromium walkthrough used the authenticated loopback console,
a real TLS OpenSearch training index, and the retained P16 audit archive.
Four synthetic search occurrences gave two same-host matches in one rule
group. Opening the host from the selected event found two neighbors,
including one with zero matches. Comparing distinct occurrences displayed
differences and restored shared values when requested. On the audit event,
the rule inspector highlighted the mapped executable in the verified
original. Source coverage counted six physical admissions and one tagged
publication, identified the missing processing clock, and opened that
specific decision. The mobile viewport check passed at 390 pixels.
These checks exercise read-side investigation. Hosted qualification,
owner review, and merge authorization are separate gates for the stack.
