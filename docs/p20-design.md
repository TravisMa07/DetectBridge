# P20 measurement contract

Base `7b454b44778bbed58bfb2d32d6899e1f8e180ce8`, issue #20. A04 and A08
remain in force. This is a bounded single-host burst experiment. It cannot
establish continuous capacity, an outage budget or a production ceiling.

## Work and boundaries

Use the P13 combined fixture compiler once before starting Java. Record plan,
JAR, source revision, rule IDs and YAML SHA-256 revisions. Nine distinct
Apache-2.0 project test rules cover equality, string matching and mapping
capability. No replicated rules, upstream production corpus or generated rule
variants. Count every outcome against the P13 literal packet. Never use source
time to time execution.

Measure single-thread Java Windows Security XML adaptation, P12 six-member
audit assembly (fresh assembler per group), and compact matching with enrichment
on a prepared Windows event separately. Also measure OpenSSH normalization and
compact evaluation on the two reviewed password rows in catalog order, after
verification of the entire local openssh9-password-lab-v1 capture. Local terms
only. Keep these repeated real bytes separate from synthetic throughput.
Use 10 untimed warmups then two series of 50 operations per case. Include
per-operation monotonic nanoseconds. Compilation, JVM launch and plan load
are outside those intervals. Do not add isolated component rates together.

Deploy a fresh randomly named P13 integration and P13c full stack under its
project lock. Single input partition, existing checkpoint and writer settings.
Archive and lifecycle workers disabled. No P16 head or archive guarantees.
Use only the synthetic Windows Security fixture with sequential distinct
native cursors and recomputed record IDs, unchanged XML, no randomization.
After a one-record correctness warmup send one burst per 20-second window
at sizes 2, 8 and 24 in ascending order, repeat the series twice. Wait for
drain and validation between windows. Stop on the first broken invariant,
failed dependency, 60-second drain timeout or under 2 GiB free host disk.
Retain partial samples privately. No retry of a failed point as a success.

## Calculations

Use a host monotonic clock with UTC anchors. Offer at handoff of prepared
bytes to the publisher, admit at return of all Kafka ACKs. Independently
time preparation of twice the largest batch. A missed handoff (>100 ms),
preparation over one second or incomplete offer is generator limited.
Include helper startup and ACK wait. Sample writer group end and committed
next offsets for each partition-zero topic until both tagged and detection
reach target and all four lags are zero. Confirm exact P13 outputs and
OpenSearch documents by readback outside timing. A failure acknowledgment
is never a successful document. Measure sink catch-up from ACK observation,
clamped to zero for already drained work. Poll as fast as the administrative
CLI allows. Report observed maxima only. Sample container memory in bytes
via Docker stats at each poll, separately from Java heap or RSS.

Credit the entire batch only at the first verified drain observation.
Divide counts and encoded input bytes by 20 for rates within [0,20).
End-to-end latency is an upper bound from offer to observed drain, one
sample per burst. Use nearest rank ceil(p*N) on sorted samples for p50,
p95 and p99. Report peak summed writer lag, last in-window lag, growth
from drained baseline and time past window to observed recovery. Missing
observations stay unknown. A point passes with exact accounting, no missing
observations, adequate generator and drain strictly before 20 seconds.
Late drain fails the schedule. Missing data or generator limits are
inconclusive. Require both repeats to pass before reporting a tested load.

Compare only identical profiles, host limits, workload, rules and sampling
policy. First passing paired run is exploratory. Require five paired series
per revision and baseline relative median absolute deviation at most 10%
before flagging a >20% median slowdown or memory increase, or >10% throughput
loss. These provisional investigation thresholds need calibration. Correctness
failures always block. Record host CPU, RAM, architecture, disk, OS, runtime,
limits, parallelism, competing load and exact artifacts.

## Evidence and access

Keep version 1 JSON with configuration, component samples, individual burst
observations and evidence digests in ignored private storage. Derive a
deterministic report from that file. SHA-256 identifies the run and each
point. Only explicitly approved completed artifacts are readable through
authenticated bounded console GETs. No caller filesystem paths, arbitrary
payloads, credentials, execution controls or Overview changes. Offer run and
point selection, equivalent keyboard table and charts, expandable identities
and explicit unavailable or invalid evidence states.

## Additional small-heap profile, frozen after the first timeout

The first deployed run stopped during repeat two. Preserve that failure.
For a separate run on the shared Docker VM use fixed 256 MiB Kafka and
512 MiB OpenSearch initial and maximum heaps in the private Compose project.
Keep the container limits, writer, checkpoint, schedule, oracle, reporting
and 60-second stop unchanged. Do not pool the two runs or infer that heap
pressure caused the timeout. Record the profile and Docker VM resources
with each completed measurement.
