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
