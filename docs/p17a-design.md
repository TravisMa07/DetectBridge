# P17a authenticated candidate validation

Base 36749f2. P15 and P16 have closed after owner acceptance and merged-main
qualification. P17a delivers the first complete operator workflow in issue 17.
P17b owns durable signed activation, rollback, convergence and isolated replay.
The split allows review of the new authorization and retry boundary first.

## Authority and versioned contract

Run one local HTTP/1.0 administration listener on IPv4 loopback. Every request
authenticates the single administrator by a generated 256-bit bearer credential
in a private file. Re-read it on each request so atomic replacement revokes
prior access. There are no cookies or server sessions. Reject cross-origin
browser requests. Local startup supplies the database connection secret by
private file and binds one existing candidate store, authority and evaluator.
Clients can select only an imported bundle by digest.

POST /v1/jobs accepts application/json up to 4096 bytes, a canonical UUID
Idempotency-Key and a closed object with operation validate_candidate and
arguments containing only bundle_sha256 (64 lowercase hex). A first submission
returns 202 and its job. An exact retry returns 200 and the original current job.
Different content for a used key returns 409. Authentication precedes parsing
and all database writes. GET /v1/jobs/{uuid} returns the job or 404.
GET /v1/jobs and /v1/audit return items newest first by integer sequence.
The exclusive before cursor and limit (default 25, maximum 100) bound reads.
Errors use an error object with a fixed code. No request logging, source bodies,
secret paths, connection strings or exception text appear in responses or audit.

## Durable execution and trust boundaries

PostgreSQL owns job identity, canonical request agreement, attempt count and
transactional state/audit transitions. Migrations are serialized, atomic and
version checked. A single advisory-locked worker picks unfinished work.
Commit running before execution. Retry uncertain running work using the same
job UUID as P15 request ID. Terminal state follows the actual operation result.
Transient failures keep the request recoverable. Worker restarts must use the
same private lifecycle store and database. Audit records identify the action,
principal, job, time and transition. A job exposes its sequence, id, operation,
arguments, state, attempts, result, error and creation time.

The lifecycle store owns candidate import, compiler validation, Java sample tests,
staging and preparation. P17a calls its validate operation. The controller owns
signed forward publication including rollback, verified Kafka acknowledgments and
current participant obligations. The archive replay executor owns the sealed
selection, executor versions and resumable isolated output. Acceptance of P17b
requires comparing API state to these authorities during partial and failed runs.

## Independent acceptance cases

- Denied or cross-origin submissions leave job, audit and lifecycle counts intact.
- Valid submission for an imported bundle first produces queued work. Dispatch
  produces validated with one lifecycle journal entry and ordered job history.
- Simultaneous and post-restart retries select one logical job. A different digest
  with the same key conflicts, preserving the original request.
- Stop after enqueue and restart. Stop after the P15 journal write but before
  terminal database commit. Recovery uses the same ID and adds no second action.
- Missing and invalid candidates fail without staging or preparing. Only a
  bounded category reaches the caller. Malformed input fails before persistence.
- An existing v1 row and audit survive migration to v2 with zero prior attempts.
  Unknown later schemas block startup. Descending keyset pages exclude the cursor.

These cases derive from A05–A08, issue 17 and the P15 journal contract.

## Implementation details

The first worker records its lifecycle store UUID in PostgreSQL. Restart against
a different UUID stops before dispatch. The P15 compiler packet includes its
original lockfile bytes and remains pinned by historical replay. The packet
builder reads that lock from deploy/lifecycle-validator while still checking
the shared compiler dependency export. It prunes the management-only database
client. The original expected packet digest is recorded in the
[P15b2 expectations](p15b2-expectations.md).
