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

## Interrupted deployments and independent component check

The first reduced-heap run reconciled the warmup, two and eight records.
The 24-record point observed drain at 11.979 s but Docker Desktop received
a CLI quit request during verification. No readback credit was given.
Partial artifact SHA-256
`0246331258b989e215e84a383593e27d6ef62840e96d308a9a487d4d9f433226`.
Three subsequent starts lost the daemon during initialization. The Docker
Desktop log recorded explicit quit requests at 23:09:02, 23:11:40,
23:12:45 UTC and again at 23:13:24 UTC. Each incomplete run stays outside the approved catalog.
Cleanup targets only the generated project's labeled resources.

A standalone component check on `e8ba666` with Docker off produced private
sample digest `47c6a02cf65cd742592a5bef3c0515ebd333183a0668e78233bf3f9e83a30b30`.
Run `capacity_components.measure` with a new private output directory and
the P12 reviewed capture after the integration build. These percentiles in ms
use 100 measured operations after 10 warmups for each stage.

| Work | p50 | p95 | p99 |
| --- | ---: | ---: | ---: |
| Windows XML | 0.782 | 1.579 | 2.142 |
| Six-member audit assembly | 5.716 | 8.328 | 8.759 |
| Windows compact evaluation | 0.287 | 0.358 | 0.371 |
| Recorded OpenSSH normalization | 0.279 | 0.377 | 0.616 |
| Recorded compact evaluation | 0.175 | 0.224 | 0.406 |

## Repository and browser regressions

`python3 tools/dev.py check` passed the contract, dependency, hygiene, secret,
format, typing and regression checks. Of 598 tests, 19 required separate
PostgreSQL or browser setup. With the pinned Node on PATH, the admin build
and presentation and graph tests passed. The following separate command
passed all 86 management tests, including the previously skipped cases.

```sh
DETECTBRIDGE_BROWSER_REQUIRED=1 bash tools/management_test_postgres.sh uv run --locked python -m unittest discover -s tools/tests -p 'test_management*.py'
```

A separate Chromium arithmetic exercise used independent test vectors and
a stub job listing. It exposed native select keyboard differences and a
non-unique digest locator. Using numbered options and scoping the locator
to the open details passed keyboard, chart, table, unavailable, invalid,
authorization and 360-pixel width checks. These fixture checks are separate
from actual measured-run and P19 replay qualification.

The standalone command in the operator guide was then exercised from a
fresh directory. Its independent second sample file has SHA-256
`af9c21fe9418eed685899576c4ff73ae005343152b9459ae5cfa05f049d15385`.
The local partial diagnostic reproduced five verified batches including
warmup for the failed standard run and three for the interrupted small-heap
run. None of the three aborted initialization attempts produced samples.

## Completed reduced-heap measurement

At 23:17:55–23:22:19 UTC the isolated stack completed the full schedule.
Use the operator commands with `.cache/run9` and `--profile small-heap`.
The collector ran on `e8ba666d58a8af1c53ae5553cc7af14c799c8391` against
the retained integration image and plan built at the freeze revision above.
The final-report, browser and standalone CLI refinements were in the
worktree. No measured pipeline code changed. Local copies of the plan,
cases and both build manifests remain beside the run. Kafka used 256 MiB
and OpenSearch 512 MiB heap, verified against the deployment. Host disk
free was 683,203,227,648 bytes and load averages were 4.21, 6.16 and 7.80.

| Identity | SHA-256 |
| --- | --- |
| Collector | `e936232d72ce68869822c6c3ec4a87cc1705e9ff236591502404bccb8c63e365` |
| Run | `753fa99aabbb30ac8ac1287c1a72b47c5edabe7292c0da7c88ec2cf8cc998da0` |
| Reproduced JSON report | `c69c2955c264030c40e8052c2ccb58c07da02e39bce124e067c867a31f9f6f0f` |

The one-record warmup passed in 11.296 s. All 69 distinct input offsets
including warmup produced one receipt, one tagged event and one detection
each. The independent oracle checked 207 physical outputs. Readback verified
138 searchable documents. Each event had one match, two nonmatches and
six inapplicable rules. No skipped, errored or duplicate result received
credit. Each encoded admission was 4,573 bytes including 692 bytes of XML.
Preparing 48 inputs took 3.001 ms. All offers were on time. The maximum
tested generator burst was 24. The publisher helper and broker verification
contributed to the elapsed time before ACK observation.

| Records | Repeat | Offered and admitted records/s | Completed events/s | B/s | ACK s | Drain s | Peak MiB | Peak lag | Polls |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1 | 0.1 | 0.1 | 457.3 | 4.218 | 8.758 | 1188.3 | 0 | 1 |
| 8 | 1 | 0.4 | 0.4 | 1829.2 | 4.499 | 8.109 | 1233.1 | 0 | 1 |
| 24 | 1 | 1.2 | 1.2 | 5487.6 | 4.816 | 12.270 | 1244.8 | 0 | 2 |
| 2 | 2 | 0.1 | 0.1 | 457.3 | 4.566 | 8.023 | 1381.0 | 0 | 1 |
| 8 | 2 | 0.4 | 0.4 | 1829.2 | 4.710 | 11.837 | 1539.2 | 0 | 2 |
| 24 | 2 | 1.2 | 1.2 | 5487.6 | 4.659 | 11.975 | 1315.8 | 0 | 2 |

The highest tested burst cleared both windows. Its two observations differed
by 0.296 s. The eight-record pair differed by 3.728 s. No monotonic memory
trend or resource ceiling is established. Sampled writer lag, end growth
and post-window recovery were zero throughout. In all three two-poll windows
the first observation still showed the previous output ends. Zero sampled
lag does not rule out transient queues or checkpoint delay. The schedule
does not qualify continuous 1.2 events/s, production rules, archive throughput,
a regression threshold or a comparison between heap profiles.

The completed run also produced the following Java measurements. Each pair
of rates covers 50 calls per repeat. Times are nearest-rank milliseconds.

| Operation | Ops/s 1 | Ops/s 2 | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Windows XML | 696 | 1033 | 1.124 | 1.901 | 2.250 |
| Audit group | 98 | 134 | 8.464 | 13.758 | 14.879 |
| Windows evaluation | 2679 | 3402 | 0.331 | 0.433 | 0.507 |
| Recorded OpenSSH | 2797 | 2904 | 0.336 | 0.451 | 0.514 |
| Recorded evaluation | 4274 | 4917 | 0.204 | 0.265 | 0.291 |

A second offline rendering compared byte-for-byte equal with `cmp`.
The [browser procedure](capacity.md) passed with this digest, a fresh
PostgreSQL database and Chromium. It independently calculated the displayed
rates, drain latencies, memory and writer lag for all six points. Keyboard
selection, evidence lookup, 401, missing and corrupt artifacts, and 360 px
width passed. The desktop and narrow screenshots remain in the private
browser directory. Their SHA-256 digests are
`34121cd6bebaa12b7f2fb5cfd860922ae82f9bcb2a95f499bc1c577cab2acab8` and
`8d445dd3b2735bb354cdc9236687089b0d2456ee14e8cdc527fc1bb106f13805`.

## P19 and remaining gates

After the measured browser check, the existing management console journey
passed on the same worktree at `e8ba666` with uncommitted qualification
refinements. The source manifest digest was
`ae1575a3bee422a2a4850d96dda20dcad822e6ef9a33383e823df62924fe258f`.
With the pinned Node on PATH the command was:

```sh
DETECTBRIDGE_QUALIFICATION_NETWORK_POOL=10.199.4.0/22 bash tools/management_test_postgres.sh uv run --locked python tools/management_console_verify.py
```

Attempt `4430ebad7b8e47e38afa63e3efc62c5b` completed the live two-worker
graph, original-log, historical and current replay, archive integrity and
concurrent paging checks. The owned runtime stopped. The summary SHA-256
was `987e7ad27ecc7aa079dbb8edbee00df79f5d11ff7e1ddc10af43f95fc27d1fb4`.

PR checks, owner review and explicit merge authorization remain separate
gates. After an authorized merge verify the main push before recording
closeout on #20. No release is authorized.
