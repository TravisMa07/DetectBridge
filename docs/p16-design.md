# P16 bounded preservation profile

## Decision and deployment

The owner selected a single-host opt-in deployment on December 8, 2026.
P16a registers a P15 lifecycle controller and its existing verified lifecycle
archive. Both must be owned by the operator. Kafka and Flink retain their own
volume and namespace boundaries. Ordinary input publication goes through the
registered controller. Restrict access to the isolated Docker network and
operator account. Privileged direct Kafka writers defeat this envelope. Other
deployments and the legacy nine-topic archive retain their existing behavior.

Registration is a durable controller journal fact binding an absolute archive
path, a verified archive manifest hash and the supported finite policy. The
archive reader must match the qualified P15b2 reader SHA-256. Bind the archive
to the actual authority, deployment, runtime, inventory and Kafka cluster/topic
identities. Repeat registration is idempotent for the identical binding. Refuse
replacement and new input while any required observation fails. Recovery and
archive drain can proceed when ordinary admission is stopped. The lifecycle
archive retains its permanent hold and Kafka keeps the isolated topics with
unlimited age and size retention. An externally changed retention configuration
invalidates the supported profile. Record and verify it in qualification.

## Freeze for admission

Sample fresh verified archive heads and all actual broker earliest/end positions
under the controller's existing exclusive writer lock before sending an input
batch. Serialize the production and qualification publishers. Permit a whole
batch only if its maximum potential first sends fit. A failed or uncertain
partial batch still uses its existing recovery rules. Treat ordinary input lag
as the sum of the input end positions minus their verified durable archive
heads. The opt-in maximum is 1–128 outstanding input slots. A hard cap on total
lag bounds the shared output, control, artifact and ACK topics together with
inputs. Exceeding either cap stops input while drain remains available.

For this bounded pilot, require available broker data-volume space and archive
space after reserving 8 MiB per outstanding physical slot plus eight slots per
proposed input. Withhold the archive's 128 MiB reserve on both volumes. Enforce
the operator's ordinary archive cap (128 MiB through 2 GiB) as well.
The combined qualification uses the drained initial archive size plus 320 MiB,
six input slots and 64 total slots. This puts the first five inputs exactly at
the byte boundary. A separate four-slot development run used a 384 MiB cap. This is an admission margin for a finite tested
workload. Worker-generated records can continue while producers are stopped.
Pin the tested rate/record count, outage duration and resulting high-water marks
in the ledger. Always recheck the physical evidence before resuming. A source
offset below the broker's earliest position is recoverable only if verified
archive bytes cover it. An earliest position beyond the durable head is a gap.

| Case | Frozen observation |
| --- | --- |
| Input cap four, two unarchived, batch two | Both fit. A further single input is refused until at least one slot is drained. A batch of three is refused before its first send. |
| Stale cluster, substituted topic ID, omitted partition, negative lag or earliest beyond durable | Fail closed before send. Changed reader or archive binding also fails. |
| Two physical coordinates with identical bytes | Two accepted items. A duplicate proof for either cannot substitute for the other. |
| Missing volume, below free-space reserve or archive cap, including one byte below the calculated margin | Refuse new input. At equality allow when all other checks pass. A missing archive after controller restart keeps its registration and blocks sending. |
| Broker unavailable during archive lag | Acknowledged pre-outage coordinates remain on the ledger. A failed preflight produces no new producer receipt. Restore the same cluster and independently read original bytes. |
| Required sink unavailable with malformed input | Show physical retained backlog before recovery. Require a durable quarantine reference with matching original length/hash after recovery and the expected valid-neighbor output. |
| Late member after closure | Original output/manifest hash stays fixed. Require a new preservation link to the original group and exact late member, retrievable for isolated replay. |
| Archive interrupted after publication before Kafka commit | After restart the archive can be ahead of its group commit. Preserve the durable prefix, reconcile offsets, drain and compare all accepted coordinates. |

The [operator runbook](p16-preservation.md) covers registration and recovery.
The [handoff](p15-closeout-p16-handoff.md) owns P16b combined qualification and
operator acceptance. The [P15 scope](p15-acceptance.md) fixes the retained
platform limits. The design adds no automatic retention deletion or distributed
management service.
