# Operating the single-host preservation profile

Register one initialized P15 lifecycle controller with its own permanently held
P15b2 archive. Finish worker registration first. Keep direct Kafka access private
to the deployment. The profile counts both ordinary and qualification publishers.
A registered controller checks the preserved inventory on every batch. Worker
replacement with the same input topic is supported. Adding topics requires a new
qualified deployment. Existing deployments opt in explicitly.

Use the pinned tools from the same checkout as the deployment. Set `DEPLOYMENT`
and `ARCHIVE` to their absolute directories. Build the reader with
`./gradlew --offline :lifecycle-archive:shadowJar` using the project JDK.
Initialize and drain the six-topic archive following the [archive procedure](p15b2-storage.md).
The combined synthetic qualification sets the ordinary archive budget to the
freshly drained archive size plus 320 MiB. Five inputs exactly fit this margin.
The report records the resulting byte limit. The command below illustrates a
384 MiB ordinary budget, six input slots and 64 total slots.
These are per-deployment admission limits. The archive retains its separate
2 GiB hard limit for recovery. Profile registration is permanent.

```sh
uv run --locked python tools/lifecycle_runtime.py register-preservation \
  --root "$DEPLOYMENT" --archive "$ARCHIVE" \
  --input-slots 6 --total-slots 64 --archive-cap 402653184
uv run --locked python tools/lifecycle_runtime.py preservation-status \
  --root "$DEPLOYMENT" --proposed 1
```

## When admission stops

1. Pause incoming work at the source. Keep producer acknowledgments, the
   controller journal, Kafka volumes, checkpoints and archive segments. The
   status command samples the durable heads and broker offsets for the proposed
   batch. It reports input lag, total lag, required bytes, available bytes and
   refusal reasons. A failed inspection also closes admission. Use the actual
   batch length for planning. Each publisher checks again under the writer lock.
2. Restore the same broker, cluster and topic IDs. Confirm each earliest offset
   is at or below the verified archive head. A gap, changed ID, corrupt segment,
   altered retention policy or missing original stops recovery for investigation.
   Preserve the permanent archive hold. Never truncate a topic, reset a cursor
   or remove a segment to make the budget pass.
3. Repair capacity on the affected volumes. The measured broker path is
   `/var/lib/kafka/data` inside the owned broker. The archive reserve is measured
   on its actual filesystem. Both must retain 128 MiB after the projected charge.
   Each outstanding record costs 8 MiB of margin and each proposed input costs
   eight such slots. Status uses the smaller of the two volume margins and the
   remaining ordinary archive budget. Worker output can still grow during a stop.
4. Drain with the pinned reader and the same archive identity. Follow
   [P15b2 recovery](p15b2-storage.md). After an interruption the durable archive
   may be ahead of its Kafka group commit. Repeat the drain and inspect all six
   partitions. Restore the required output topic's normal 4 MiB message limit
   before restarting a failed worker. Save its exception and verify a completed
   checkpoint, register the replacement, publish signed membership and restore
   from that checkpoint using the [worker procedure](worker-activation.md).
5. After catch-up, match all journaled input receipts to the original archived
   bytes. An extra physical input is an unresolved send even when its bytes
   match another acknowledged input. Preserve the deployment for reconciliation.
   Use the worker's physical receipt or quarantine coordinate, original size and
   hash, and the expected output or late-member link for the terminal disposition.
   A successful original-byte inventory alone says nothing about processing.

```sh
uv run --locked python tools/lifecycle_runtime.py preservation-originals --root "$DEPLOYMENT"
uv run --locked python tools/lifecycle_runtime.py preservation-status --root "$DEPLOYMENT" --proposed 1
```

Resume the source only after the original-byte comparison, worker recovery and
headroom checks pass. Keep the run's observation set with the incident. For a
late audit member, retain the original timeout manifest and its exact member
list, the late preservation link, and a fresh historical replay run ID. Replaying
the original decision uses only the members accepted at closure.

## Reproducing the qualification

Run `uv run --locked python tools/lifecycle_preservation_verify.py` on a host with
the project's locked dependencies, built images and Docker resources. If local
automatic Docker address pools are exhausted, assign an unused private /22 via
`DETECTBRIDGE_QUALIFICATION_NETWORK_POOL`. The verifier stops its own deployment
and retains its volumes. Source hashes and the exportable attempt summary go in
`.cache/lifecycle-preservation-qualification/attempts/`. Keep deployment keys,
source originals and diagnostic logs under the private work directory.

This profile covers an isolated laptop deployment with available durable storage.
Disk loss, host loss, distributed writers, arbitrary outage duration, throughput
and automatic deletion require separate qualification.
