# P16 preservation evidence

The [design](p16-design.md) defines the opted-in deployment. The
[runbook](p16-preservation.md) documents the stop and resume procedure.
P16 remains open pending the combined run on both architectures, review,
authorized merge and verification of the resulting main push.

| Development attempt on ARM64 | Evidence |
| --- | --- |
| `8a2a072cfbfb4d80a566aecf1d4099a3` | Docker had exhausted its automatic network address pool. The broker never started. Subsequent runs use a dedicated private /22. |
| `49eeff307e134193bf73e18a2705413d` | Four accepted physical offsets, including identical bytes. Input-limit and space refusals preceded sending. The broker pause lasted 2.50 seconds. Independent Kafka reads matched the captured originals after a forced archive interruption. Retirement was refused and a fresh admission succeeded. |
| `ee442e2633724495a3742472bd0fdfd0` | Five records closed on timeout. The sixth produced its own late link. An isolated historical run reproduced the original event and expected match counts. During the subsequent pressure test the guard refused a four-record batch as shared-topic lag accumulated. The revised procedure drains before establishing the stopped-worker backlog. |

The [ordered input hashes](../contracts/lifecycle-runtime/v1/fixtures/preservation-inputs.json)
derive from the existing public source cases, fixed assigned runs, and two
identical invalid JSON documents. Inputs 1–5 belong to the timed-out audit
decision, 6 is the late member, 7–8 require separate physical quarantines,
9–12 require the four Windows decisions and 13 is the first resumed admission.
Full attempt summaries and revision manifests are retained by the native
lifecycle archive CI job. The private deployment directories retain original
bytes and diagnostics.
