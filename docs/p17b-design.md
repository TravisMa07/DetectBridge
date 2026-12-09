# P17b signed activation and isolated replay

Stack on P17a a248349 with owner authorization on December 9. This is the
remaining P17 delivery. P18 and P19 own UI and its source/detection workflows.
P15 owns prepared proposals, participant registrations, broker publication,
verified worker acknowledgments and archive selection. PostgreSQL owns dispatch,
durable progress and the administrative audit. Use the existing P17a session,
credential, body-size, pagination, idempotency and loopback policies.

## Operations

POST /v1/jobs accepts activate or rollback with deployment_id, proposal_id,
expected_revision (0 through 4095) and expected_command_sha256 (null at zero,
otherwise lowercase SHA-256). Both IDs are canonical UUIDs. Select the exact
immutable P15 preparation by ID and action. Use the configured local controller
and its trusted registrations. The caller cannot supply worker keys, membership
or command bytes. Reject stale expected heads, incompatible/unstaged candidates,
or rollback outside verified history. Retrying an uncertain publication reuses
the original adopt-and-publish identity and registration vector. A changed
command cannot satisfy a job awaiting the earlier one.

Use the existing observe and status methods. Return bounded command and worker
identities and acknowledgment states, with separate pending, partial, failed
and converged outcomes. Controller receipt plus durable proofs for every current
obligation on the exact command permits success. Rejection and supersession
are inspectable terminal failures. Withheld acknowledgments keep the job running.
The progress snapshot describes the most recent observation and survives restart.

Replay accepts operation replay, mode historical or current and request_sha256.
The operator installs an immutable digest-named private request containing the
existing P15b2 physical selection and (for current mode) bundle and schedule.
The worker alone configures archive, workspace, request directory, pinned reader
digest, and historical/current artifacts. Validate exact bytes and mode and use
the actual isolated executor. PostgreSQL binds replay configuration across worker
restarts. The job UUID names the isolated run. Resume the same verified prefix
after uncertain execution. Expose only run ID, mode and bounded unit counts.
Reject changed immutable bindings, invalid selection and corrupt results with
bounded errors. Preserve authoritative evidence and the original replay executable.

## Metadata and independent expectations

Schema 3 upgrades P17a schema 2 with retained IDs, attempts, audit and store
binding. An incomplete observation persists progress and releases the dispatcher.
Redispatch fairly across runnable jobs, with a delay for repeated pending checks.
Record meaningful progress or state changes once. Preserve the last durable
snapshot after a process loss. Verify all claims at the existing management
entry points, against the same deployment's controller or isolated result files.

| Case and origin | Expected observation |
| --- | --- |
| P17a authorization, digest and retry contracts | A denied mutation causes zero jobs and zero controller/replay work. An identical retry reuses one job. Extra keys, paths and wrong argument types fail before persistence. |
| P15 signed publication | Prepared A on a fresh deployment yields one signed command; before all proofs the job stays running. One durable worker and one missing worker produce visible partial progress. After restart, both durable workers converge on the same command and job. |
| P15 forward rollback and CAS | A stale expected head fails without publication. Rollback to a previously published bundle uses a newer signed revision. Another command's acknowledgment cannot satisfy the target. |
| P15b2 isolated historical/current | A digest-bound selection reproduces original membership historically. Explicit current mode uses its named bundle and schedule. Receipts and verified isolated output agree on run, mode and count. |
| P15b2 recovery and integrity | Interrupted publication retains a contiguous checked prefix. Retry reuses the run, revalidates bindings and bytes, and completes once. Invalid selection or corrupt prefix fails visibly without exposing raw results. |
| P17a database migration and fairness | Old jobs remain readable/executable, an unfinished job permits a later ready operation, and identical observations do not grow the audit on every poll. |

Qualify on the real PostgreSQL, authenticated listener, normal worker entry point,
signed runtime and pinned archive executors. Keep the existing P15 native gates.
Preserve separate evidence for local execution, native PR checks, owner review,
authorized integration and merged-main CI.

## Recovery details settled during review

The worker binds activation to the controller's verified runtime binding digest,
which includes the signing authority, broker, topics and executables. Replay
also binds its configured archive, workspace, request location and pinned
artifacts. A verified run specification digest, contiguous result count and
commit-chain head are stored privately with observed replay progress. Recovery
revalidates those values before executing the child. An absent, truncated or
replaced published prefix fails the job, even when the replacement has the same
job UUID. Public job and audit records expose counts and bounded outcomes.
