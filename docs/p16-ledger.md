# P16 preservation evidence

The [design](p16-design.md) defines the opted-in deployment. The
[runbook](p16-preservation.md) documents the stop and resume procedure.
The complete ARM64 profile passed. [PR #71](https://github.com/TravisMa07/DetectBridge/pull/71)
carries the required native AMD64 qualification. Issue #16 remains open pending
native qualification, owner review, authorized merge and verification of the
resulting main push.

## ARM64 qualification

Attempt `d35d47c00cbc48f0ad917cd7c37eca06` passed on an isolated two-worker
deployment. Its source manifest SHA-256 is
`45c0c5b95a343e8e033df965cce9f0e3794ac9c357fb02d7d807972480fa493d`.
The run used base `cd2a2bf` plus the temporary-directory fix. The publisher,
verifier, replay and ordered input fixture hashes match the final implementation.

| Requirement | Observed result |
| --- | --- |
| Fail-closed admission and retention | Five inputs exactly consumed the 335544320-byte admission margin. The ordinary archive cap was 364604353 bytes. The publisher refused an oversized batch, a seventh outstanding input, a paused broker and a disabled required sink. Archive retirement was refused. |
| Broker outage and interrupted drain | Kafka was paused for 2.51 seconds. The stopped worker had six recoverable input offsets. At the admission stop, total unarchived lag was 13. A reader crash after durable publication left a prefix ahead of its consumer commit. Repeated drain reconciled the two. Independent Kafka reads matched all 88 archived records across six partitions at that boundary. |
| Quarantine and restart | The required sink rejected output with `RecordTooLargeException`. Restore from completed checkpoint 26 produced two separate quarantine records for identical input bytes and the expected decisions for all four Windows neighbors. The resumed input produced its own decision. |
| Late member and replay | Five audit members closed on timeout. The sixth carried a distinct preservation link to the original event and manifest. Historical replay in fresh run `5dfb1a97-6d2b-4f52-84b7-ce516798589b` reproduced the decision and original member set. Original archive bytes were unchanged. |
| Final accounting | All 13 journaled acknowledgments matched their independently specified original hashes at distinct physical coordinates. The owned runtime stopped. The repository check also passed with 504 tests, lint, formatting and type checking. |

## Earlier attempts

| Development attempt on ARM64 | Evidence |
| --- | --- |
| `8a2a072cfbfb4d80a566aecf1d4099a3` | Docker had exhausted its automatic network address pool. The broker never started. Subsequent runs use a dedicated private /22. |
| `49eeff307e134193bf73e18a2705413d` | Four accepted physical offsets, including identical bytes. Input-limit and space refusals preceded sending. The broker pause lasted 2.50 seconds. Independent Kafka reads matched the captured originals after a forced archive interruption. Retirement was refused and a fresh admission succeeded. |
| `ee442e2633724495a3742472bd0fdfd0` | Five records closed on timeout. The sixth produced its own late link. An isolated historical run reproduced the original event and expected match counts. During the subsequent pressure test the guard refused a four-record batch as shared-topic lag accumulated. The revised procedure drains before establishing the stopped-worker backlog. |
| `db841921899440358d0267798e7e7ad3` | The first five inputs exactly consumed the 320 MiB margin. Six Windows offsets survived the combined outage. Both invalid offsets produced distinct quarantine records after checkpoint restore, four neighbors produced their expected decisions, and the resumed input produced a fifth. The final inspection stopped because macOS exposed its temporary directory through a symlink. Resolving the private staging root fixed the inspection. On this same stopped deployment all 13 originals matched their independent hashes. |

The [ordered input hashes](../contracts/lifecycle-runtime/v1/fixtures/preservation-inputs.json)
derive from the existing public source cases, fixed assigned runs, and two
identical inputs with an invalid schema. Inputs 1–5 belong to the timed-out audit
decision, 6 is the late member, 7–8 require separate physical quarantines,
9–12 require the four Windows decisions and 13 is the first resumed admission.
Full attempt summaries and revision manifests are retained by the native
lifecycle archive CI job. The private deployment directories retain original
bytes and diagnostics.
