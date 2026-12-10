# Original occurrence retention in search traces

P13c preserves the original input Kafka cluster and topic identities, source
run, record ID and evidence digest. The projection's first input offset is the
tagged output consumed by the search writer. P14c2 can prove retirement of a
specific input partition offset from one managed archive. A configured collector
must witness that input while it is retained before assigning a retirement state
to it. Match the verified cluster, topic name, topic UUID, run, record ID and
evidence digest. Report all matching observed occurrences, including redeliveries.

## Independent expectations

Use the [P14c2 retirement boundary](p14c2-expectations.md) and the original
input captured by the fixture. Two equal source values acknowledged at distinct
offsets remain distinct occurrences. Before retirement each read must verify
its physical location, Kafka value bytes and original evidence hash. After an
authorized retirement in a disposable fixture, the reader returns
`archive_retired` below the committed floor. The unchanged search member now
shows the exact tracked occurrence as retired from that managed archive. Its previously witnessed
segment hash must also appear in a committed retirement plan verified by the
managed reader. The console records the matching retirement ID, sequence and floor. Retained duplicate locations keep their
own observations. A missing wire above the floor, permission failure, unavailable
reader, foreign archive, mismatched topic ID or merely expired cursor supplies
no retirement proof. The console retains the original projections and digests.

The [search projection](../packages/integration-writer/src/main/java/io/detectbridge/search/Projection.java)
and [managed reader](../packages/archive-maintenance/src/main/java/io/detectbridge/archive/ManagedMain.java)
own these identities. Search retention, other physical copies and registered
source objects have independent lifetimes.

## Track and refresh an occurrence

Configure the collector on the archive host with the implementation JAR and
SHA-256 from the trusted P14c2 build. Use the canonical registered archive
destination. Create a private mode-0700 directory outside the managed archive
for its receipt snapshot. Choose input partition-zero offsets from the original
broker or archive receipts. An initial invocation records these offsets while
their source bytes are still present. The collector verifies inline bytes or
the registered source object and byte range against the source evidence hash.

```sh
mkdir -m 700 "$RECEIPTS"
uv run --locked python tools/management_retention.py \
  --archive "$MANAGED_ARCHIVE" --reader "$MANAGED_JAR" \
  --reader-sha256 "$TRUSTED_MANAGED_SHA" --receipts "$RECEIPTS" \
  --offset 6 --offset 7
```

Subsequent invocations recheck every tracked offset. Omit `--offset` to refresh
existing observations. The collector can track 128 physical offsets in one
managed instance. Its native read lease follows managed archive verification.
For a newly retired occurrence, the collector checks up to 256 intervening
retirement records for its witnessed segment. It publishes one atomic private
snapshot only after both verified floor and retirement-sequence reads agree. A failed refresh preserves the timestamp of the previous successful
observation. Source bytes and private archive paths stay outside the snapshot.

Add `--retention-receipts "$RECEIPTS"` to the management `serve` command. Open
an event in the search profile and inspect each original member. The console
shows its matching physical occurrences, managed instance, verification time,
floor and retirement sequence. An untracked source or a lost provenance snapshot
leaves the search projection available. Refresh the collector after maintenance
to observe newly committed retirements.

The native regression is `uv run --locked python tools/management_retention_verify.py`
after the P14c2 maintenance build. It operates on a disposable clone of the
repository's synthetic archive fixture. To exercise the console as well, build
the admin UI, install the pinned Chromium and run the browser qualification.

```sh
export PATH="$PWD/.cache/node/bin:$PATH"
bash tools/management_test_postgres.sh uv run --locked python tools/management_retention_verify.py --browser
```
