# Measure a local burst and inspect its evidence

Use [the frozen profile](p20-design.md) for one narrow question. How many
Windows Security records in one burst reached searchable events and detections
within 20 seconds on this machine? The [ledger](p20-ledger.md) records observed
results and limitations. P19 Overview continues to show live observations.

## Collect

Follow [development setup](development.md) and the [local stack guide](local-stack.md).
Use the pinned JDK, uv, Docker and native images. Reserve the configured
OpenSearch loopback port, at least 7.5 GiB Docker memory and the two private
Docker subnets 10.199.0.0/24 and 10.199.1.0/24. Stop other benchmark activity.
Do not remove someone else's networks if a subnet conflicts. Set AUTH to the
private reviewed OpenSSH9 capture directory from [P12](p12-runbook.md).
The verifier checks all original files before using positions 2 and 8.
Never upload that directory, the work directory or raw private reports.

Run from a clean checkout, using a new name under the ignored cache each time.
The first two commands build images and prepare the nine-rule plan outside
timing. The collector starts and removes only its own single-host Compose
deployment. No existing runtime or archive is required.

```sh
umask 077
uv run --locked python tools/integration.py build
uv run --locked python tools/search_writer.py build
uv run --locked python tools/capacity_run.py .cache/burst-01 --auth "$AUTH"
uv run --locked python tools/capacity.py .cache/burst-01/run.json >.cache/burst-01/report.json
```

The standard profile uses 512 MiB for Kafka and 1 GiB for OpenSearch.
For the separate reduced-heap measurement add `--profile small-heap` to the
collector. This uses 256 and 512 MiB respectively and checks the running
containers against the requested settings. Keep the results separate.

The printed ID is SHA-256 over compact, sorted UTF-8 JSON without a final
newline. The offline report command rechecks the schedule, ACK sequence,
output and document totals, offsets, sample ordering, identities and
component counts. It cannot independently re-attest a removed deployment.
Only approve your own verified runs. Retain the original plan, cases, build
bundles and source revision alongside the run. A partial file records progress
and cannot be approved as a complete measurement. Preserve it on failure.
Diagnose the failed dependency and use a fresh folder for a new attempt.

When Docker is unavailable, use the same input plan and built JAR to run
just the five Java operations. This produces components.json with the
individual timings. It cannot be approved as a deployed run. For a failed
deployment, the local diagnostic shows only the reconciled prefix and the
last pending observation. It computes no highest load.

```sh
uv run --locked python tools/capacity_components.py .cache/java-only --auth "$AUTH"
uv run --locked python tools/capacity.py --diagnose-partial .cache/burst-01/partial.json
```

## Interpret

Version 1 stores warmup in bursts[0], then repeats of 2, 8 and 24 records.
Each array entry has its own UTC start, monotonic nanoseconds since start,
encoded input sizes, Kafka input offsets, cumulative verified receipts and
input and search readback hashes. The sample topics in order are tagged,
detection, processing diagnostics and writer failures. Each pair is the
partition-zero end and committed next offset for this run's writer group.
Missing entries remain unknown. One memory sample sums the five Docker stats
usage readings, converted from rounded binary units to bytes before polling
offsets. These are sequential observations. The plotted memory is the largest
observed sum, excluding the generator, host, JVM component probe and transient
helpers. It is neither heap nor a resident-set measurement.

The UI shows the highest burst that cleared in both repeats. Divide by 20
for the tested window average. An event waiting in Flink may have zero
writer lag. Check both target offsets before interpreting a zero. Sparse
polling gives an upper bound on latency and a lower bound on peak lag.
Exact document readback is a correctness gate outside the measured interval.
The ACK-to-drain interval includes checkpoint and observation time. Neither
value isolates OpenSearch service time. There is one latency per burst.
Only the 100-operation Java series support the displayed percentiles.
The two rates use the sum of measured operation times per 50 calls. Assembly
includes the fresh assembler and membership check. No archive, failure,
recovery-under-outage or production rule scale follows from this profile.

## Approve for the console

After reviewing the private report, install its raw measurement under the
printed digest. Only the local operator can change this list. Start the
[management listener](management-api.md) in the same environment.

```sh
id=$(shasum -a 256 .cache/burst-01/run.json | cut -d ' ' -f1)
mkdir -p -m 700 .cache/capacity
install -m 600 .cache/burst-01/run.json ".cache/capacity/$id.json"
export DETECTBRIDGE_CAPACITY_RUNS="$id"
```

Use at most eight space-separated IDs. The authenticated GET at
`/v1/console/capacity` accepts no arguments. Each approved file must be an
owner-only regular file of at most 256 KiB. Reads reject symlinks, duplicate
JSON keys and digest changes. Unset the variable and restart to remove all
approvals. There are no upload or execution controls.

In Capacity, select a run and use Tab and Enter on a bar or table button.
The detail below the table identifies the burst index and digest of its
canonical JSON. Compare it to the same entry in run.json. Expand the run
details for image, plan and rule identities. To verify this in Chromium,
build the admin UI and install the pinned browser as for P19, then run the
following against an isolated database.

```sh
export PATH="$PWD/.cache/node/bin:$PATH"
bash tools/management_test_postgres.sh uv run --locked python tools/capacity_browser.py .cache/burst-01/run.json
```

The browser check saves desktop and 360-pixel screenshots beneath
`.cache/capacity-browser/<run digest>/` for private review.
