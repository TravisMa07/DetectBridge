# P17a qualification

The freeze was 992ac4e on main base 36749f2. Local qualification ran on Apple
ARM64 with CPython 3.12.12, PostgreSQL 17.12 in a loopback Linux ARM64 container,
Psycopg 3.3.10 and the original P15 evaluator JAR
`51a984dedc04af7b368fea63a9cec88d2127c6ddf5aa019352f491a3481bad6d`.
The management fixtures use repository synthetic inputs.

| Check | Evidence |
| --- | --- |
| HTTP, PostgreSQL, lifecycle | On clean implementation ef42ff039cd55cc1a3cd56a79043b47e0944003a, 16 tests passed with both the test database and required evaluator enabled. |
| Worker interruption | The dispatch process exited at P15 record publication. PostgreSQL retained running. The normal worker CLI recovered the same ID, recorded attempt 2, and returned validated. P15 contained one import and one validation. |
| Authorization and input | Missing/invalid bearer, foreign origin, revoked credential, unsafe file permissions, unknown request fields and invalid pages rejected. Denied submissions produced zero jobs and zero audit rows. |
| Idempotency and state | Four concurrent submissions of one key created one job. Changed digest conflicted. Missing candidate failed with a bounded category. PostgreSQL job state and audit pages agreed with the real P15 journal. |
| Migrations | Fresh concurrent migration, retained v1 job/audit, rollback of failed DDL, restart against a different lifecycle UUID and rejection of later schema verified. |
| Compatibility | Rebuilding the validator packet on ef42ff0 yielded the original P15b2 SHA-256 f2a11f42978b2f609bbf0dba8246f4ba4adfb00633fff4226c2996cea424ef4d. |
| Repository | On the implementation tree, tools/dev.py check passed, including 520 tests, static contracts, Markdown, actionlint, secret scans, Ruff and mypy. The existing 27 lifecycle tests also passed with the pinned evaluator and JDK. |

The local focused command used DETECTBRIDGE_TEST_PG_DSN_FILE pointing to the
private qualification DSN and DETECTBRIDGE_LIFECYCLE_REQUIRED=1:

```sh
uv run --locked python -m unittest discover -s tools/tests -p 'test_management*.py'
```

## Failures and corrections

The initial missing-credential test returned 400 before the authorization check
was implemented. A v1 retry initially failed on the absent attempts column.
Dispatch originally propagated an injected filesystem exception after publication.
The final implementation authenticates before parsing, upgrades the schema
transactionally and treats uncertain execution as recoverable.

Independent review found that an invalid rules shape could occupy the queue
indefinitely and that empty pagination fields were accepted. The validator now
checks plan shape under the lifecycle lock. A forged expression still requires
actual recompilation. Blank page inputs fail closed. Review also identified the
need for one crash test spanning both stores, which is included above.

The first HTTP fixture used a temporary directory under a macOS symlink and
was corrected to its resolved path. Initial P15 checks required the local pinned
JDK. Hygiene initially rejected a tool-directory symlink during setup. Installing
the locked Node dependencies resolved that setup failure. No private evidence
is included. Native PR CI, owner review, authorized integration and actual
merged-main CI are separate gates. P17b owns activation and replay jobs.

## Executor lock compatibility correction

PR run 48235885883 failed the lifecycle archive offline build on its frozen
semantic executable check. Archive maintenance also stopped with a StackError.
The historical and current JAR build specifications embed the root uv.lock.
Changing that file for a management-only database client changed their identities.
The first local focused run had used retained P15 JARs. It missed this rebuild
regression. The maintenance error alone does not identify its cause.

The corrective change restores the exact root lock, manifest and compiler
packet builder. Bootstrap installs Psycopg and its binary distribution using
a separate hash-locked management requirements file. After an offline Gradle
build of historical-replay:jar, current-replay:jar and archive-maintenance:jar,
the historical JAR reproduced 32bad6f526e3208bf4b2684979a4d600c82b35070e39cbeb3a5fce6d5fccfcc4
and the current JAR reproduced ea9d47406651a686546a2514f83fe59689fa38902e76b0c2c6aa129c37a511e2.
Both executor content verifiers passed against the checked-out sources.
Native qualification on the corrected PR remains a separate gate.

The native maintenance build diagnostic recorded successful Gradle completion
before the job stopped. The corrected local maintenance build subsequently
passed its legacy artifact pins and produced its managed bundle. The full local
repository check passed all 520 tests against a dedicated PostgreSQL database.
An initial concurrent check shared another qualification's database-level
dispatcher lock. Repeating with separate databases eliminated that test interference.
