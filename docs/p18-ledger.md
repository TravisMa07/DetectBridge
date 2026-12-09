# P18 browser qualification

The [browser contract and independent expectations](p18-design.md) were frozen
on P17 main `42a0a55` in `1b6df0b`. The clean implementation tested on
macOS 26.5.1 ARM64 was `ad9fba63aa8a96a605b6a4f9ed12eba1bbe4e229`.
The tests use first-party reviewed synthetic fixtures. The preparation job
takes the signed head from candidate inspection as explicit input so an
interrupted job retains the original publication precondition.

## Candidate and authentication workflow

The focused PostgreSQL harness ran all 44 management tests with
`DETECTBRIDGE_BROWSER_REQUIRED=1` and `DETECTBRIDGE_LIFECYCLE_REQUIRED=1`.
Chromium headless shell 159.0.8154.6 (Playwright build 1255) used the real
loopback listener and separate worker CLI. The P15 suite selected eligible
positive and negative cases. The browser displayed the failed report for a
deliberately mismatched event and staging failed. The original suite passed
using Java evaluator SHA-256 `51a984dedc04af7b368fea63a9cec88d2127c6ddf5aa019352f491a3481bad6d`.
Staging then succeeded and the preparation revision remained zero.

The browser identified a missing mapping and incompatible profile. Import
retained the original plan bytes and expected bundle identity. A dropped
accepted POST response, reload, credential re-entry and retry returned the
original job UUID with one import job. A wrong bearer and a rotated bearer
denied mutation. Keyboard submission, error focus and recovery of the same
staged job after refresh passed. Separate boundary cases covered size, digest,
permissions, symlinks and recovery after journal publication.

## Signed publication

Attempt `ed156f91457e41c687ff0e3f3a100e00` passed through the browser, PostgreSQL, real
Kafka publication and two Flink workers. The management activation qualifier
used the retained hash-verified runtime, probe and validator packet. The local
browser bundle SHA-256 was `604b40df3ec2c70b17ac97305a513bf332c3ca532c7bb5c3dfa4c1f00c43dd04`.
The qualification summary SHA-256 was `b00de35543bfcdac336357e27343cb6ab63cb83cd239c5420f52307c478f8388`.

| Signed revision | Operator action | Command SHA-256 |
| --- | --- | --- |
| 1 | Activate A | `09f59efa8242fba0b62f0f3e8c4428bc00beb8f74f4205425bb20acfb8c12311` |
| 2 | Activate B | `7aba5eb6b7631c92b53c35e7d4f8f32471dd55f5d281de6ceb1c2168f34ecf06` |
| 3 | Roll back to A | `90ad62c1a116e248bda9f942f2eed376fabf5257279a681a95ac408168d6a736` |

The browser showed queued, pending, one acknowledged incarnation and then both
durable. The displayed command and worker vector matched controller observations.
Retry returned the original activation job. A stale head and an attempted
rollback to an unpublished bundle produced visible failures and preserved the
signed head. Rejected-worker and superseded presentation also passed component
checks. The native signed scenario exercised precondition rejection.

## Reproduction and remaining gates

Use the project bootstrap, build and test workspace `detectbridge-admin`, and
install the locked Playwright Chromium. Run the following with
`DETECTBRIDGE_BROWSER_REQUIRED=1`. CI builds the pinned runtime artifacts.

```sh
bash tools/management_test_postgres.sh uv run --locked python -m unittest discover -s tools/tests -p 'test_management*.py'
bash tools/management_test_postgres.sh uv run --locked python tools/lifecycle_runtime_verify.py --management-activation
```

The initial behavioral red was a rejected stage job on the freeze revision.
An early harness invocation used an environment missing psycopg. The first
native setup exhausted Docker's automatic subnet pool before publication.
Local qualification used attempt-owned internal subnets and retained the
original networks. A precommit development run also passed with system Chrome.

The TypeScript build, terminal-state component checks and `tools/dev.py check`
passed. The general suite ran 550 tests with 16 environment-dependent skips.
The focused management and signed browser runs above qualified their own
runtime paths. Owner review, explicit merge authorization and qualification
of the actual merged main revision remain open.

## P18 merged-main closeout · December 9, 2026

The owner merged PR #76 at `49d6e5e`. Main push run 48404958146 attempt 1
passed all applicable jobs and required-checks. The focused PostgreSQL and
evaluator suite passed all 44 tests. The clean merged-revision browser report
recorded partial and full convergence and signed revisions 1, 2 and 3.
Issue #18 is closed as completed and the roadmap card is Done. [P18 closeout](https://github.com/TravisMa07/DetectBridge/issues/18#issuecomment-7566718884).
