"""Qualify fail-closed publisher admission against the owned broker and local archive."""

import base64
import json
import time
import uuid
from contextlib import ExitStack

from lifecycle_archive_graph import manifest_for
from lifecycle_archive_verify import (
    JARS,
    archive_command,
    compare_broker,
    contents,
    main,
    ref,
    register_objects,
    write,
)
from lifecycle_preservation import READER_SHA, archive_size
from lifecycle_replay import replay
from lifecycle_runtime import MIB, encoded, require, sha
from lifecycle_runtime_cases import packet
from lifecycle_runtime_verify import WORKERS, expected_bindings
from linux_assembly_verify import manifest as expected_manifest
from linux_assembly_verify import member, transport_id


def qualify(qual, work, validator, report):
    runtime = qual.runtime
    report["phase"] = "signed_workers"
    qual.setup_workers()
    report["phase"] = "register_preservation"
    capture = work / "capture"
    capture.mkdir(mode=0o700)
    objects = register_objects(capture, validator)
    manifest = manifest_for(runtime, str(uuid.uuid4()), objects)
    write(capture / "archive.json", manifest)
    archive = "/archive-work/archive"
    archive_command(capture, "init", archive, archive + ".json", "/archive-work/objects")

    def drain(**options):
        return archive_command(capture, "drain", archive, "kafka:9092", runtime=runtime, **options)

    def status():
        return json.loads(
            archive_command(capture, "status", archive, "kafka:9092", runtime=runtime)
        )

    def refuse(rows, reason):
        try:
            runtime.admit(worker, rows)
        except ValueError as error:
            require(reason in str(error), "unexpected_refusal")
        else:
            raise ValueError("unsafe_admission")

    case = qual.extra("audit-whoami", 205)
    with ExitStack() as resume:
        for wid in WORKERS:
            runtime.fault("worker_pause", wid)
            resume.callback(runtime.fault, "worker_resume", wid)
        drain()
        # Five proposed records at eight 8 MiB slots each exactly spend this ordinary margin.
        ordinary_cap = archive_size(capture / "archive") + 320 * MIB
        profile = runtime.register_preservation(capture / "archive", 6, 64, ordinary_cap)
        edge = runtime.preservation_status(5)
        require(
            edge["allowed"] and edge["available_bytes"] == edge["required_bytes"] == 320 * MIB,
            "quota_at_equality",
        )
        report.update(ordinary_cap=ordinary_cap, quota_boundary=edge)
        report["binding"] = profile["binding"]
        early_receipts = runtime.admit_qualification_batch(WORKERS[1], case["admissions"][:-1])
    worker = WORKERS[0]

    def export():
        header, *rows = [
            json.loads(line) for line in archive_command(capture, "export", archive).splitlines()
        ]
        require(header["manifest"] == manifest, "export_binding")
        return header, rows

    report["phase"] = "late_evidence"
    qualify_late(qual, capture, drain, export, report, case, early_receipts)
    report["phase"] = "publisher_pressure"
    neighbors = [qual.extra("security-alice", i) for i in range(110, 114)]
    row = neighbors[0]["admissions"][0]
    invalid = dict(kind="p16-invalid", context=dict(run_id=neighbors[0]["run_id"]))
    sources = [invalid, invalid] + [c["admissions"][0] for c in neighbors]
    before = runtime.preservation_status(1)
    require(before["input_lag"] == 0, "initial_lag")
    refuse(sources, "stop_space")
    require(runtime.preservation_status(1)["input_lag"] == 0, "refusal_sent")
    cp = qual.completed(worker)
    cursor = cp["inventory"]["raw_cursor"]["next_offset"]
    restore = "file:///state/" + cp["checkpoint"]["external_path"].split("/state/", 1)[1]
    runtime.stop(worker)
    drain()

    def restore_worker():
        replacement = runtime.replace(worker, restore)["registration"]
        qual.registrations = [
            replacement if r["worker_id"] == worker else r for r in qual.registrations
        ]
        qual.publish("A", "membership")
        runtime.start(worker, restore)

    receipts = runtime.admit(worker, sources[:2])
    receipts += runtime.admit(worker, sources[2:4])
    receipts += runtime.admit(worker, sources[4:])
    refuse([row], "stop_input_lag")
    high = runtime.preservation_status(1)
    runtime.fault("broker_pause")
    try:
        start = time.monotonic()
        refuse([row], "preservation_broker_unavailable")
        time.sleep(2)
        report["broker_pause_seconds"] = time.monotonic() - start
    finally:
        runtime.fault("broker_resume")
    require(runtime.preservation_status(1)["input_lag"] == 6, "outage_changed_inputs")
    runtime.fault("output_reject")
    try:
        refuse([row], "preservation_output_unavailable")
        drain(crash="before_kafka_commit", expected=86)
        interrupted = status()
        require(
            any(h > interrupted["committed"][t] for t, h in interrupted["heads"].items()),
            "archive_interrupt",
        )
        drain()
        final = status()
        require(final["heads"] == final["committed"], "archive_recovery")
        header, rows = export()
        topic = runtime.state["workers"][worker]["input_topic"]
        inputs = [r for r in rows if r["topic"] == topic]
        require(len(inputs) == len(receipts) == len(sources), "backlog_count")
        for raw, receipt, original in zip(inputs, receipts, sources, strict=True):
            require(
                raw["offset"] == receipt["offset"] >= cursor
                and base64.b64decode(raw["value"]) == encoded(original),
                "physical_original",
            )
        report["backlog"] = dict(
            checkpoint_id=cp["checkpoint"]["id"], next_offset=cursor, receipts=receipts.copy()
        )
        report["broker_reads"] = compare_broker(runtime, rows, header["heads"])
        archive_command(capture, "retire", archive, expected=2)
        restore_worker()
        qual.wait(lambda: qual.job_failed(worker), "quarantine_sink_failure")
        report["sink_failure"] = qual.named_job_failure(
            worker, required_class="org.apache.kafka.common.errors.RecordTooLargeException"
        )
    finally:
        runtime.fault("output_restore")
    report["phase"] = "restore_and_reconcile"
    restore_worker()
    qual.converge()
    report["restored_checkpoint"] = restore

    _, binding = expected_bindings(runtime, qual.registration(worker))

    def terminal():
        dispositions = []
        neighbor_by_run = {}
        records = [v["output"] for v in runtime.outputs(0, 64)["records"]]
        for receipt, original in zip(receipts, sources, strict=True):
            kind = "quarantine" if original == invalid else "receipt"
            matches = [
                v["document"]
                for v in records
                if v["kind"] == kind and v["document"]["input"] == receipt
            ]
            if not matches:
                return False
            require(all(d == matches[0] for d in matches), "conflicting_terminal")
            doc = matches[0]
            category = "invalid_input" if kind == "quarantine" else "receipt"
            require(
                doc["id"] == transport_id(binding, receipt, category), "physical_disposition_id"
            )
            dispositions.append(dict(input=receipt, kind=kind, physical_output=doc["id"]))
            if kind == "quarantine":
                require(
                    matches[0]["value_size"] == len(encoded(original))
                    and matches[0]["value_is_null"] is False,
                    "quarantine_original",
                )
            else:
                neighbor_by_run[original["context"]["run_id"]] = dispositions[-1]
                require(matches[0]["record_id"] == original["raw"]["record_id"], "receipt_record")
        for case in neighbors:
            tags = [
                v
                for v in records
                if v["kind"] == "tagged"
                and v["document"]["event"]["detectbridge"]["run_id"] == case["run_id"]
            ]
            if not tags:
                return False
            literal = next(
                c["bundles"]["A"]
                for c in packet("expectations")["cases"]
                if c["case_id"] == case["id"]
            )
            for tag in tags:
                doc = tag["document"]
                require(
                    doc["event"]["event"]["id"] == case["expected"]["event_id"]
                    and doc["counts"] == literal["counts"]
                    and [{k: r[k] for k in ("id", "revision")} for r in doc["matches"]]
                    == literal["matched"]
                    and tag["semantic_sha256"] == tags[0]["semantic_sha256"],
                    "neighbor_decision",
                )
            neighbor_by_run[case["run_id"]].update(kind="output", tagged_id=tags[0]["output_id"])
        return dispositions

    qual.wait(terminal, "terminal_dispositions")
    drain()
    require(runtime.preservation_status(1)["allowed"], "resume_headroom")
    report.update(high_water=high, interrupted=interrupted, recovered=final)
    resumed = qual.extra("security-alice", 114)
    neighbors.append(resumed)
    sources.append(resumed["admissions"][0])
    receipts.extend(runtime.admit(worker, resumed["admissions"]))
    report["resumed_receipt"] = receipts[-1]
    report["terminal"] = qual.wait(terminal, "resumed_terminal_disposition")
    drain()
    report["physical_accounting"] = runtime.preservation_originals()
    hashed = [r["value_sha256"] for r in report["physical_accounting"]["archived_receipts"]]
    require(
        hashed == packet("preservation-inputs")["ordered_value_sha256"],
        "frozen_acknowledged_inputs",
    )


def qualify_late(qual, capture, drain, export, report, case, receipts):
    runtime = qual.runtime
    early = case["admissions"][:-1]
    late = case["admissions"][-1]
    expected = expected_manifest(early, "timeout", [])

    def outputs():
        return [v["output"] for v in runtime.outputs(0, 32)["records"]]

    def closed():
        values = outputs()
        if not all(
            any(v["kind"] == kind for v in values) for kind in ("manifest", "tagged", "detection")
        ):
            return False
        require(
            [v["document"] for v in values if v["kind"] == "manifest"] == [expected],
            "expected_timeout_manifest",
        )
        return {
            v["output_id"]: v["document_sha256"]
            for v in values
            if v["kind"] in ("manifest", "tagged", "detection")
        }

    original = qual.wait(closed, "audit_timeout")
    drain()
    late_receipt = runtime.admit(WORKERS[1], [late])[0]

    def linked():
        for v in outputs():
            if v["kind"] == "preservation":
                d = v["document"]["diagnostic"]
                require(
                    d["code"] == "late_evidence"
                    and d["original_event_id"] == expected["event_id"]
                    and d["original_manifest_id"] == expected["manifest_id"]
                    and d["member"] == member(late),
                    "late_link",
                )
                return d["id"]
        return False

    link = qual.wait(linked, "late_link")
    require(closed() == original, "original_changed")
    drain()
    _, rows = export()
    refs = []
    for r in rows:
        if r["topic"] == runtime._common()["topics"]["output"]["name"]:
            v = json.loads(base64.b64decode(r["value"]))
            if v["output_id"] in original:
                refs.append(ref(r))
    req = dict(
        version="lifecycle-replay/1",
        mode="historical",
        worker_id=WORKERS[1],
        original_run_id=case["run_id"],
        units=[
            dict(
                kind="audit",
                inputs=[{k: r[k] for k in ("topic", "offset", "value_sha256")} for r in receipts],
                outputs=refs,
            )
        ],
    )
    path = capture / "late-replay.json"
    write(path, req)
    run = str(uuid.uuid4())
    archive = capture / "archive"
    snapshot = contents(archive)
    workspace = capture / "isolated-replay"
    receipt = replay(
        archive,
        workspace,
        path,
        run,
        reader=JARS["reader"],
        reader_sha256=READER_SHA,
        historical_jar=JARS["historical"],
        current_jar=JARS["current"],
    )
    (result,) = (workspace / "runs" / run / "units").glob("*/result.json")
    reproduced = json.loads(result.read_bytes())
    (tagged,) = [v["value"] for v in reproduced["outputs"] if v["kind"] == "tagged"]
    literal = next(
        c["bundles"]["A"] for c in packet("expectations")["cases"] if c["case_id"] == case["id"]
    )
    require(
        reproduced["run_id"] == run
        and tagged["event"]["event"]["id"] == expected["event_id"]
        and tagged["counts"] == literal["counts"]
        and contents(archive) == snapshot,
        "isolated_late_replay",
    )
    (derived_manifest,) = [v["value"] for v in reproduced["outputs"] if v["kind"] == "manifest"]
    require(
        derived_manifest["closure"] == "timeout"
        and derived_manifest["event_id"] == expected["event_id"]
        and [m["record_id"] for m in derived_manifest["members"]]
        == [m["record_id"] for m in expected["members"]]
        and tagged["event"]["detectbridge"]["run_id"] == run,
        "historical_original_membership",
    )
    report["late"] = dict(
        manifest=expected["manifest_id"],
        event=expected["event_id"],
        receipts=receipts,
        late_receipt=late_receipt,
        link=link,
        original=original,
        replay=receipt,
        result_sha256=sha(result.read_bytes()),
    )


if __name__ == "__main__":
    raise SystemExit(main(qualify))
