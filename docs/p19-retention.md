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
shows the exact tracked occurrence as retired from that managed archive, its
confirmed floor and retirement sequence. Retained duplicate locations keep their
own observations. A missing wire above the floor, permission failure, unavailable
reader, foreign archive, mismatched topic ID or merely expired cursor supplies
no retirement proof. The console retains the original projections and digests.

The [search projection](../packages/integration-writer/src/main/java/io/detectbridge/search/Projection.java)
and [managed reader](../packages/archive-maintenance/src/main/java/io/detectbridge/archive/ManagedMain.java)
own these identities. Search retention, other physical copies and registered
source objects have independent lifetimes.
