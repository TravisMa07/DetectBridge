# P20 qualification record

Issue #20 started from refreshed main
`7b454b44778bbed58bfb2d32d6899e1f8e180ce8`. The [measurement contract](p20-design.md)
and [independent checks](p20-expectations.md) were committed as `2272ae5`
before implementation. The original checkout and existing deployments are
outside this worktree. No PR #79 features are included.

## Local profile

December 15, 2026. Apple M5 Pro, 15 logical CPUs, 24 GiB RAM, macOS 26.5.1
ARM64. Docker Desktop engine 29.8.0, Linux ARM64, 8,318,844,928 bytes VM
memory. Other local activity included three existing control-plane containers.
The run records host load averages and available disk. This is a shared
development machine. The deployment owns independent Kafka, Flink and
OpenSearch resources. CPU limits in cores and memory limits in MiB were
Kafka 1/1024, JobManager 0.5/1024, TaskManager 1.5/2048, writer 0.5/512
and OpenSearch 1.5/2048. Flink parallelism one, five-second checkpoints,
one partition per topic. No archive, replay or lifecycle consumers in timing.

The measured P13 source and rule provenance revision was
`2272ae55d0420c1a1bf1167ee565eeb2c0628c93`. The harness and UI were local
worktree additions. The compiler and Java evaluator were 2.0.0 with pySigma
2.1.0, host JDK 17.0.21 and Python 3.12.12. The deployment used these SHA-256
identities, with individual image and rule identities in the run.

| Artifact | SHA-256 |
| --- | --- |
| Integration JAR | `51a984dedc04af7b368fea63a9cec88d2127c6ddf5aa019352f491a3481bad6d` |
| Search writer JAR | `7d7572906de98db871b4600fea61d288434fd883ea2570fb0ad27175db3c236c` |
| Compiled plan file | `e269b23832444bf8f2d1f5c7fbd17b8d79cbc9c82e40da88586e4ce672648e2f` |

## Reproduction and failed attempts

After `python3 tools/dev.py bootstrap`, use the [operator commands](capacity.md)
with the reviewed P12 authentication directory and local work name
`.cache/run4`. The integration and writer builds run their Java tests.
The first writer build lost the Docker socket. Restarting Docker Desktop
and rebuilding succeeded. A project name outside the P13 namespace was
rejected. Two initialization attempts then hit exhausted Docker address
pools. A diagnostic Compose invocation confirmed the cause. Explicit private
IPAM on the two isolated networks avoided removing existing resources.
The component probe initially lacked the SLF4J API excluded from the Flink
JAR. It now uses the checksum-pinned Gradle dependency. A Windows assertion
also compared different Jackson numeric node types. JSON round-trip before
comparison preserved literal values and resolved the false failure.

## Standard heap attempt

The initial deployment used 512 MiB Kafka and 1 GiB OpenSearch heaps.
One warmup cleared in 11.384 s. The first 2, 8 and 24 records cleared in
13.995, 13.472 and 12.261 s. The second two-record point cleared in
18.942 s. Each passed source, output and search reconciliation. The next
eight were acknowledged at 36.170 s. The first offset observation returned
at 69.318 s with end 45 and commit 37 for each of tagged and detection.
The two other topics were empty. The collector stopped at the first
observation beyond the 60 s deadline. This is a failed run. No capacity
or second 24-record result can be inferred. Partial artifact SHA-256
`69870291cc2c38eef5055e9f18bc34d5db70a2ae1f5c7a91061f5c2c5b0720dd`.

Host load rose from 8.68 to 19.63 over one minute. The three unrelated
control-plane containers used roughly 3.8 GiB combined after teardown.
These observations motivate a separately declared smaller heap run.
They do not identify a causal bottleneck. The freeze addendum keeps all
timing and correctness gates unchanged.
