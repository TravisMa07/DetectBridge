"""Qualify positive occurrence retirement with a real P14c2 reader and immutable synthetic input."""

import argparse
import base64
import json
import platform
import subprocess
import uuid
from datetime import UTC, datetime

import historical
from archive_maintenance import BUILDS, digest
from archive_maintenance_verify import Runtime, hashes
from lifecycle_runtime_cases import ROOT, phase_cases, require
from management_retention import INPUT, RetentionReceipts, collect
from management_search import member
from stack import save


def verify(*, browser=False):
    attempt = uuid.uuid4().hex
    folder = ROOT / ".cache/p19-retention" / attempt
    bundle = historical.document(BUILDS / "bundle.json")
    reader = BUILDS / bundle["managed"]
    runtime = Runtime(folder, bundle)
    frozen = historical.document(
        ROOT / "contracts/archive-maintenance/v1/fixtures/expectations.json"
    )
    packet = folder / "fixture.json"
    save(packet, frozen)
    original = folder / "legacy"
    runtime.invoke("fixture", packet, original, role="probe")
    original_bytes = hashes(original)
    runtime.clone(original)
    receipts = folder / "receipts"
    receipts.mkdir(mode=0o700)
    case = phase_cases(1)[0]
    admission = case["admissions"][0]
    raw = admission["raw"]
    val = historical.encoded(admission)
    evidence = raw["evidence"]
    require(historical.sha(evidence["inline"].encode()) == evidence["sha256"], "fixture_payload")
    config = frozen["legacy"]["configuration"]
    template = frozen["legacy"]["segments"][0]["rows"][0]
    source = dict(cluster_id=config["cluster"], topic=INPUT, topic_id=template["topic_id"])
    # The original fixture supplies this P13c projected member. Both inspections use
    # the same bytes; P14 retirement cannot alter the immutable P13 source row.
    projected = historical.encoded(
        dict(
            run=case["run_id"],
            source="/".join(raw["source"][k] for k in ("namespace", "instance")),
            members=[member(dict(record_id=raw["record_id"], sha256=evidence["sha256"]), source)],
        )
    )

    def append(offset):
        wire = dict(
            template,
            offset=offset,
            category="source",
            value=base64.b64encode(val).decode(),
            id="sha256:"
            + historical.sha(
                historical.encoded(
                    [
                        "detectbridge.archive.wire/1",
                        source["cluster_id"],
                        source["topic_id"],
                        "0",
                        str(offset),
                    ]
                )
            ),
        )
        file = folder / f"wire-{offset}.json"
        save(file, wire)
        runtime.invoke("append-wire", runtime.archive, file, str(uuid.uuid4()), role="probe")

    snapshots = []

    def observe(*offsets):
        collect(receipts, runtime.archive, reader, bundle["managed"], offsets)
        tracker = RetentionReceipts(receipts)
        if browser:
            snapshots.append(tracker.path.read_bytes())
        row = tracker.enrich(json.loads(projected))
        return row["members"][0]["retention_occurrences"]

    append(6)
    seen = observe(6)
    require(
        [(r["offset"], r["state"], r["value_sha256"]) for r in seen]
        == [(6, "retained", historical.sha(val))],
        "initial_source_binding",
    )
    plan, catalog, op = runtime.plan(7, 2**63 - 1)
    runtime.invoke("retire", runtime.archive, plan, catalog, op, operation=op)
    seen = observe()
    require(
        [(r["offset"], r["state"], r["retained_floor"], r["retirement_sequence"]) for r in seen]
        == [(6, "retired", 7, 1)],
        "missing_explicit_retirement",
    )
    # A later acknowledged occurrence of the same input does not undo the earlier retirement.
    append(7)
    seen = observe(7)
    require(
        [(r["offset"], r["state"], r["value_sha256"]) for r in seen]
        == [(6, "retired", historical.sha(val)), (7, "retained", historical.sha(val))],
        "duplicate_source_identity_conflated",
    )
    require(
        seen[0]["retired_by_sequence"] == 1
        and seen[0]["retirement_id"]
        and seen[1]["retired_by_sequence"] is None,
        "retirement_receipt_binding",
    )
    if browser:
        # A rejected reader identity must preserve every prior occurrence and its verification time.
        try:
            collect(receipts, runtime.archive, reader, "0" * 64, [])
        except ValueError as error:
            require(str(error) == "untrusted_managed_reader", "unexpected_refresh_failure")
        else:
            raise AssertionError("untrusted_reader_accepted")
        unchanged = RetentionReceipts(receipts).path.read_bytes()
        require(unchanged == snapshots[-1], "failed_refresh_replaced_receipts")
        snapshots.append(unchanged)
    other = json.loads(projected)
    other["members"][0]["evidence_source"]["topic_id"] = "unrelated"
    require(
        not RetentionReceipts(receipts).enrich(other)["members"][0]["retention_occurrences"],
        "foreign_topic_join",
    )
    require(hashes(original) == original_bytes, "legacy_fixture_changed")
    report = dict(
        attempt=attempt,
        status="passed",
        platform=platform.platform(),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        managed_sha256=digest(reader),
        probe_sha256=digest(BUILDS / bundle["probe"]),
        projection_sha256=historical.sha(projected),
        retirement_sequence=1,
        floor=7,
        retired_offset=6,
        retained_offset=7,
        wire_sha256=historical.sha(val),
        implementation_sha256=digest(ROOT / "tools/management_retention.py"),
        verifier_sha256=digest(ROOT / "tools/management_retention_verify.py"),
    )
    if browser:
        from management_retention_browser import verify as verify_browser

        report["browser"] = verify_browser(case, source, snapshots)
        report["browser_verifier_sha256"] = digest(ROOT / "tools/management_retention_browser.py")
        report["browser_bundle_sha256"] = digest(ROOT / "packages/admin-ui/dist/admin.js")
        report["browser_driver_sha256"] = digest(ROOT / "packages/admin-ui/browser.mjs")
    report["completed_at"] = datetime.now(UTC).isoformat()
    save(folder / "summary.json", report)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    verify(browser=parser.parse_args().browser)
