# Operate the P17a local management API

Install the management client with the project bootstrap. For an existing
checkout, run the following after syncing the root environment. The root
lockfile is part of the historical and current executor identities.

```sh
uv sync --locked
uv pip install --python .venv/bin/python --require-hashes -r deploy/management/requirements.txt
```

Import an immutable candidate using the [candidate lifecycle guide](rule-lifecycle.md).
The API can queue validation of that bundle. Use a dedicated local PostgreSQL 17
database and a login that owns its schema. Restrict database access to a private
Unix socket or loopback. In a mode-0700 directory outside Git, put the libpq
connection string in a mode-0600 file named database. Point PRIVATE to this
directory. Generate a bearer credential and start the listener from the checkout.

```sh
(umask 077 && openssl rand -hex 32 > "$PRIVATE/admin.new") &&
  mv "$PRIVATE/admin.new" "$PRIVATE/admin"
uv run --locked python tools/management_api.py --dsn-file "$PRIVATE/database" \
  serve --credential-file "$PRIVATE/admin" --port 8765
```

Repeat the atomic credential replacement to revoke prior access. Use the numeric
loopback address 127.0.0.1 and the configured port. The worker and API apply
outstanding transactional migrations at startup. In another terminal, run the
worker with the store, authority and evaluator used for P15 import. The first
worker binds its store UUID to the database. Later workers verify that identity.

```sh
uv run --locked python tools/management_api.py --dsn-file "$PRIVATE/database" worker \
  --root "$STORE" --authority "$AUTHORITY" --evaluator-jar "$EVALUATOR_JAR"
```

## Submit and inspect validation

Use a local client that reads the bearer file and sets the Authorization header
using the Bearer scheme. Keep credentials out of shell arguments and request logs.
POST JSON to /v1/jobs with Content-Type application/json and a new canonical UUID
in Idempotency-Key. Replace the example digest with the imported bundle identity.

```json
{
  "operation": "validate_candidate",
  "arguments": {"bundle_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"}
}
```

HTTP 202 returns the new job ID. After an uncertain response, repeat the same
body and key. HTTP 200 returns the original job in its current state. Reusing
the key for another bundle returns 409. Inspect GET /v1/jobs/{id} and GET /v1/audit.
List endpoints accept limit (1–100) and before (last sequence from the preceding page).
The worker returns the lifecycle journal's validation result on success. A failed
job exposes a fixed error category.

An interruption can leave a running job. Restore the original database and lifecycle
store together and restart the worker. It selects the oldest unfinished job,
reuses the job UUID in the lifecycle journal, and records the new attempt.
An unavailable validator or journal stops the worker with a generic error. Repair
the private deployment and restart. Stop both processes for a coordinated backup.
Release-grade backup and restore qualification is due at P21.

The [frozen cases](p17a-design.md) describe the P17b activation and replay scope.
The [worker guide](worker-activation.md) identifies the signed acknowledgment
evidence required for convergence.
