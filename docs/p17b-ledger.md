# P17b qualification and acceptance gates

P17b is stacked on [P17a PR 73](https://github.com/TravisMa07/DetectBridge/pull/73).
The expectation freeze was 18df1f9 against a248349. Merge a33e27e brought the
corrected P17a lockfile boundary a05bc6d into the stack and preserved the original
freeze. The implementation and test revision is 995a592. Each PR requires its
own owner authorization and merged-main qualification.

## Authenticated activation and rollback

Local ARM64 attempt 738e49436d4f4630ae5d4d1ae29970d4 passed with actual signed
Kafka publication, two Flink workers, PostgreSQL 17.12, loopback HTTP and fresh
CLI dispatch processes. The summary SHA-256 was
cc4b0822d53af2e70e4c2320aa98cecee0e465edb808a9eeac11343ac6bf9640.
The report attributes source by hash on the precommit implementation worktree.
The activation adapter, qualifier, API, store, SQL migrations and harness match
the implementation commit. It used the retained compiler packet and verified
runtime and probe artifacts. Checkout-wide final-head attribution belongs to CI.

| Signed revision | Result observed through the API and the controller |
| --- | --- |
| 1 | A progressed from zero durable workers to one and then two. The idempotent retry returned the same job. The audit retained the partial observation. Command SHA-256 553bbac1bedc7536e4fbd50720ddfc02c168fc9f44e1d0c97c94942c83c9556e. |
| 2 | B converged on both workers. A prior stale predecessor and rollback to never-published B failed without an additional publication. Command SHA-256 99ba980978f8c1d0c7b05652b3c448c5a098eba85c0b769479266bdbc9f44298. |
| 3 | Forward rollback restored A with a distinct signed command and both workers durable. Command SHA-256 344a904513d4307434b199709e3fedfd59bb3e68b18a86a438026cdce5bdcd38. |

The initial setup rejected a parent-relative private artifact path. Docker
then exhausted its automatic address pool. The passing run used canonical
paths and attempt-owned private subnets. An intervening run stopped during
polling while the unpublished schema and worker configuration changed. The
worker returned a generic error, so its exact exception was unconfirmed.

## Authorization, migration and recovery

The focused suite on the implementation tree passed 40 tests against real
PostgreSQL. The full repository check on 995a592 passed 544 tests, all
static contracts, hygiene, Ruff and mypy. It covers denied side effects, closed input shapes, idempotency,
schema 2 migration with retained jobs, fair redispatch, bounded audit snapshots,
worker configuration identity and changed or corrupt replay prefixes.
Independent review led to terminal handling of invalid worker registrations
and archive selections, verification of the last observed replay specification
and commit-chain head, and explicit retention of the native replay summary.

The first workflow wiring check caught the original activation timeout and P15
summary upload moving from their expected positions. Both original gates were
preserved. Concurrent local test processes initially shared a database-wide
advisory lock despite using different schemas. Dedicated databases isolated
the repository checks from each other and from the actual runtime qualification.

## Isolated replay

The original archive gate passed on the fresh ARM64 two-worker capture
34b4f90615934dc9ae880cb1eaed2383. Its summary SHA-256 was
4f587e0f8af27e30984f0b0f005e072298c5b0bbd06e98bc55f8ebec15f81943.
Managed replay attempt 93f3d36385d743ee95b44003aac42a02 passed on exact
implementation 995a5926fffb1b53e0f182d16538f0c6b185dfbc. Its summary
SHA-256 was be0edb4bc6fc20d11b1bfb2efe47f6c40ff644da78c61669a346e9c424adcfb4.
An earlier attempt against a retained P15b2 capture could not verify that
capture's exact validator image locally. The fresh run bound its own verified
image and reproduced the original fixture expectations.

- Historical replay stopped immediately after publishing its first unit. Its
  authenticated job reported running with one of two units committed.
  The normal worker resumed that UUID, verified the private checkpoint and
  preserved the first result and commit bytes. Both original audit membership
  groups reproduced. The job finished after two attempts.
- Current-mode replay ran all 13 explicit schedule transitions on bundle B in
  one attempt. The independent oracle confirmed the changed decisions across
  the same two events and the expected end-of-run state.
- A selection with a different original run failed with replay_selection_invalid,
  zero committed units and no derived run. The audit recorded the failure.
  The source archive bytes were unchanged across the three jobs.

The corresponding native checks run in the signed activation and lifecycle
archive jobs on Linux AMD64. P17 acceptance remains open through native checks,
separate owner-authorized merges and merged-main qualification.

## Operating limits

Single-admin loopback deployment and compatible P15 stores only. An active replay
holds the single dispatcher. Withheld worker acknowledgments can keep activation
pending. The operator must retain configured artifacts, verified archive bytes
and the isolated workspace for recovery. P16's finite local storage limits
continue to apply. Host loss, throughput, browser workflows and release-grade
upgrade or restore remain beyond this evidence.
