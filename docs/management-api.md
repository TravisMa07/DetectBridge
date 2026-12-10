# Operate the local management API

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

The [P17a contract](p17a-design.md) describes candidate validation.
The [worker guide](worker-activation.md) identifies the signed acknowledgment
evidence required for convergence.

## Signed activation and rollback

Run the P17b worker with the P17a arguments above and add
`--runtime-root "$DEPLOYMENT"` for an initialized P15 controller. Use one
dedicated management database per deployment. The worker checks the candidate
store UUID and binds the controller's verified deployment, authority key, Kafka
cluster/topics and executable profile before dispatch. Restart using those same
bindings. A worker claims only the operations its local configuration supports.

Prepare and stage the candidate using the [P15 lifecycle guide](rule-lifecycle.md).
Obtain the proposal's request UUID from the preparation result and the effective
revision and command digest from the [controller](worker-activation.md). For a
fresh deployment, set expected_revision to zero and expected_command_sha256 to
null. Submit the following shape with the same authentication and idempotency
headers as validation. Substitute actual UUIDs and head values.

```json
{
  "operation": "activate",
  "arguments": {
    "deployment_id": "71500000-0000-4000-8000-000000000001",
    "proposal_id": "71500000-0000-4000-8000-000000000002",
    "expected_revision": 0,
    "expected_command_sha256": null
  }
}
```

The first activation uses provisioned worker registrations. Later activations
preserve signed membership and assigned runs. Use a P15 rollback proposal and
operation rollback to select an earlier published compatible bundle at a new
revision. Stale expected heads fail the job. Retry a timed-out POST with its
original key before requesting another action.

GET /v1/jobs/{id} returns the last durable progress observation. Check its
revision, command digest and per-worker durable and rejected flags. A queued job
has no controller proof. A running job can have a published command with
pending or partial acknowledgments. Success requires durable acknowledgments
for the intended command from every participating incarnation. A superseded
command or a rejected worker leaves a failed job. A completed job describes
the command when observed. Later activations have their own history.

## Isolated archive replay

Configure the worker with `--replay-config "$PRIVATE/replay.json"`. Use a
mode-0600 JSON file with these seven fields. Replace example paths with absolute
canonical paths on the worker and use the actual pinned reader digest.

```json
{
  "archive": "/private/deployment/archive",
  "workspace": "/private/deployment/replays",
  "requests": "/private/deployment/selections",
  "reader": "/private/artifacts/lifecycle-archive.jar",
  "reader_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "historical_jar": "/private/artifacts/historical-replay.jar",
  "current_jar": "/private/artifacts/current-replay.jar"
}
```

Keep the three data directories disjoint and the artifacts outside them. In the
mode-0700 requests directory install a private, regular file named
`<sha256>.json`. Hash the exact file bytes including any trailing newline.
Use the existing [P15b2 selection format](p15b2-replay.md) to specify original
worker/run, physical input/output references and audit membership. Current mode
also requires an explicit bundle and schedule. Submit operation replay with
arguments mode (historical or current) and request_sha256. The worker verifies
the request digest, mode and structure before starting the isolated executor.

The job UUID is the replay run UUID. Inspect committed_units and total_units
under progress and the final executor receipt under result. Current mode counts
schedule steps. Historical mode counts selected units. Result files stay in
the private workspace under runs/{job UUID}. Interrupted work can be recovered
by restarting the same configured worker. Preserve the database, archive prefix,
request, exact artifacts and workspace together. A corrupt or incompatible
prefix fails verification. The archive and live worker outputs stay separate
from the derived replay files.

## Upgrade and dispatch behavior

Stop P17a processes before starting P17b. Schema 3 retains schema 2 jobs,
idempotency keys, candidate-store binding and audit. An older binary refuses the
newer schema. A worker without optional runtime or replay configuration continues
to serve validation. Jobs for a missing capability remain queued until a worker
with that configuration runs. Pending activation observations release the
dispatcher between polls. A running replay holds the dispatcher until that
attempt ends. Uncertain infrastructure failures stop the worker and leave the
job recoverable. The job's attempts and its last confirmed progress remain
available through the API.

## Run the rule administration UI

From the bootstrapped checkout, run `npm run build -w detectbridge-admin`.
Start the listener as above and open `http://127.0.0.1:8765/`. Paste the
current bearer into **Bearer credential** and connect. The page keeps it in
memory. Refresh or rotation requires credential entry again.

Provision a private mode-0700 input directory outside the candidate store.
Place each reviewed mapped plan (up to 4 MiB) and reviewed lifecycle sample
suite (up to 16 MiB) there as a mode-0600 regular file named
`<sha256-of-exact-bytes>.json`. Retain the originals. Add
`--admin-inbox "$INBOX" --runtime-root "$DEPLOYMENT"` to the worker command.
The file digest selects the input. Import computes a separate immutable bundle
identity from the plan and its manifest.

1. Enter the reviewed plan digest and choose **Inspect source** to compare its
   source contracts and mappings with the store profile. **Import candidate**
   retains the exact plan, including its original YAML and provenance.
2. Choose **Validate**, enter the suite digest and choose **Run samples**.
   Inspect each case and expand the receipt for its expected and observed hashes.
   A mismatch clears test readiness. Supply a passing suite and choose **Stage**.
3. **Inspect candidate** reads journal flags and the deployment head. Choose
   **Prepare activation**, inspect the proposal receipt and choose **Activate**
   to publish. Track the signed revision, command digest and each participating
   worker. Convergence requires every incarnation's durable acknowledgment.
4. To roll back, enter the earlier staged bundle digest, inspect it, then
   choose **Prepare rollback** and **Publish rollback**. A successful rollback
   publishes a higher signed revision.
5. A timed-out submission can be retried with **Retry outstanding submission**.
   The tab retains the request, key and last job ID across refresh. **Load
   recent jobs** retrieves the latest 25 jobs. If work stays queued, check that
   the worker has the right inbox and runtime configuration. Reinspect the
   candidate after a stale-head rejection.

## Operate the investigation console

Schema 4 adds a rolling table of archive observations. Stop older management
processes before upgrading. Restart the listener, observer and worker against
the same deployment database. Schema 3 jobs, keys, audit and replay checkpoints
survive migration. Keep the existing worker configuration for candidate imports,
publication and replay. Rebuild the React assets before starting the listener.

Run the observer as a separate process. It reads the deployment's registered P16
preservation status, including the verified archive and broker offsets. The API
process serves the stored measurements while an inspection is in progress.

```sh
uv run --locked python tools/management_api.py --dsn-file "$PRIVATE/database" \
  observe --runtime-root "$DEPLOYMENT"
```

For event search, provision a local TLS OpenSearch endpoint and a dedicated
reader on `detectbridge-tagged-events-v1` with search and point-in-time creation
permissions. Put its settings in a user-owned mode-0600 JSON file. The required
keys are `host` (localhost or numeric loopback), `port` (integer), `ca` (trusted
CA file), `username` and `password`. The browser receives filtered summaries.
To show rule conditions for matching search detections, set the optional
`plan` key to the absolute server-side path of the trusted P13 v2 compiled
plan (user-owned mode 0600, up to 4 MiB). The reader checks the plan against the event's recorded bundle, rule
revision and processing versions. Detections from other revisions remain
inspectable with their recorded match and evidence availability. Setting up
the reader requires the deployment administrator's search credentials.

For named plan, candidate and suite selectors, install a mode-0600 JSON array
as the reviewed catalog. Each row has exactly four keys: `kind` (plan,
candidate or suite), `name`, `revision` (reviewer's revision or null) and
`digest` (64 lowercase hex characters). Use the exact reviewed inbox bytes
for a plan or suite and the lifecycle bundle identity for a candidate. Keep the
labels, full digests and original files together when reviewing changes.
The selector supports 512 rows across all three kinds. Replace the catalog
atomically after review. P18 workers verify the selected inputs during dispatch.

```sh
uv run --locked python tools/management_api.py --dsn-file "$PRIVATE/database" \
  serve --credential-file "$PRIVATE/admin" --port 8765 \
  --replay-config "$PRIVATE/replay.json" --search-config "$PRIVATE/search.json" \
  --reviewed-catalog "$PRIVATE/reviewed.json"
```

For a P13c installation with a registered P14c2 managed archive, the optional
`--retention-receipts` directory supplies occurrence-specific read and retirement
observations. A tracked copy can retire in that archive while a different copy
of the same record remains readable. See [original occurrence retention](p19-retention.md).

The listener's replay configuration must match its worker. Use the same seven
private paths and reader digest described under isolated archive replay. The
listener builds a bounded projection of the verified archive in the background.
Startup can show an unavailable archive until the first verification completes.
Optional readers can be omitted for deployments that use a subset of the views.

1. Connect on the log timeline. In the archive profile, select a log excerpt
   to inspect its original records, normalized fields, rule evaluation and
   outputs. Expand the technical details to inspect full identifiers, hashes
   and archive coordinates. Each original opens a verified preview of up to
   16 KiB. The preview shows its byte count and identifies truncated or
   base64 content. Choose the search profile for indexed event, host, user
   and process fields. P13c retains references to its original input.
   On a matched event, choose **Inspect matched rule**. Read the condition from
   the original rule alongside the value recorded for this event. Grouped
   conditions retain their AND, OR or NOT structure. Expand **View original
   Sigma rule** to inspect the verified YAML and authored selection. A recorded detection can
   remain visible even when the condition or an individual result is unavailable.
   Use **Detection workflow** to follow the recorded inputs, assembly, event,
   evaluation and outputs. Select a node to inspect its evidence. Arrow keys
   move between steps, Enter opens one, and Escape returns to the diagram.
   Open **Connections** for a text list of relationships. The graph retains
   occurrence boundaries and shows when its display limit is reached.
   **Pipeline diagnostics** shows recorded input integrity, evaluation
   eligibility, timestamp quality and the assembly closure reason where
   available. A quality finding names its affected field. UTC clocks retain
   their recorded precision and purpose. The search writer retains source
   and first-observed times and omits receipt and processing clocks.
   Open **Show surrounding activity** and select a recorded host, account,
   host and PID, or executable path. Choose a window around event time to
   include nearby events with zero matches. Select **Compare with another
   event** to pin the current occurrence, then open another timeline row.
   Comparison puts fields referenced by available rule conditions first.
   **Show identical fields** expands values shared by both occurrences.
   **Group detections by rule and host** uses the current timeline scope and
   preserves individual links. Both investigations scan up to 500 occurrences
   and indicate when more pages exist. Narrow the window for a smaller scope.
   In rule evaluation, expand **Inspect clause evidence** to see the normalized
   value. Where the archived mapping and a verified original establish a
   unique source field, the inspector can highlight its literal source value.
2. Open Overview for pipeline observations. Select the scope and interval in the chart or
   equivalent table. Archive lag is a count of physical records pending at
   observation time. The chart retains up to 24 hours of 15-second samples;
   longer intervals show the peak and its original offset range. Zero arrivals
   requires adjacent observed offsets. Stale, unavailable and uncovered periods
   have separate states. Event volume uses tagged decisions by event time.
   Under **Source coverage**, choose an archive source and UTC window. Compare
   the latest physical input arrival with publication of the latest tagged
   decision, inspect a recorded processing issue, or open a measured backlog
   range. The producer processing timestamp appears only when available.
   A partition measurement includes all sources using that partition.
3. Open a delayed interval. The archive timeline filters physical occurrences
   by the selected partition and half-open offset range. Selecting a retained
   row opens its original members, processing versions, actual command and
   available outputs. Choose the search profile for P13c projections. Its
   six counts can contain multiple outcomes on the same event. Original
   availability and signed worker attribution require archive evidence.
4. Open Replays to inspect retained inputs. An input without a verified decision
   shows its physical reference and any linked receipt or disposition. Replay
   selection requires a verified decision and complete original membership.
   Check the worker, original run and scope of the selected inputs. Historical
   mode uses the recorded command of each unit. Current mode requires a
   compatible published policy and an explicit schedule. Review the preview
   before submitting. A changed archive prefix requires a fresh preview.
5. After an uncertain POST, recover the original submission using the same tab.
   Re-enter the bearer after refresh and inspect the same job UUID. Open results
   to compare committed input and output references with that run. A missing
   or unverifiable original, incomplete run or failed dispatch remains visible.
6. Sources & rules retains the existing P18 workflow. Choose a reviewed entry,
   inspect its full digest, open the sample receipt and compare acknowledgment
   by incarnation against the selected signed command.

The [console design](p19-design.md) records query scope, units, time bases and
retention boundaries. A five-minute snapshot expires explicitly. Refresh its
query to retrieve newly arrived events. The [browser expectations](p19-expectations.md)
describe the qualification cases.

The preview writer reserves 128 MiB of free space. It stops admitting new
digests when the private requests directory reaches 4,096 entries or 128 MiB.
At that boundary, existing requests can still run and retry. Retain the files
needed by unfinished jobs when backing up or changing the deployment.
