"""Recheck P19 archive, replay and recovery against a retained P16 synthetic timeout run."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import traceback
import uuid
from pathlib import Path

import historical
from lifecycle import Store
from lifecycle_archive_verify import JARS, file_hash, write
from lifecycle_runtime_cases import AUTHORITY, FIXTURES, ROOT, packet, require
from management_archive_console import ArchiveConsole
from management_qualification import management_harness
from management_replay import ReplayConfig
from management_replay_browser import verify_browser


def copy_segment(source, destination, start, end):
    """Copy a complete original segment into a disposable reader fixture."""
    segment = source / str(start)
    metadata = historical.verified(segment / "segment.json")
    require(metadata["first"] == start < metadata["next"] <= end, "retained_segment_interval")
    shutil.copytree(segment, destination / segment.name)
    return {"next": metadata["next"], "sha256": historical.sha(historical.encoded(metadata))}


def restore_prefix(source, destination, heads):
    manifest = historical.verified(source / "archive.json")["manifest"]
    destination.mkdir(mode=0o700)
    for name in (".lock", "archive.json", "archive.sha256"):
        shutil.copy2(source / name, destination / name)
    shutil.copytree(source / "objects", destination / "objects")
    (destination / "segments").mkdir()
    topics = [
        *manifest["common"]["topics"].values(),
        *(w["input_topic"] for w in manifest["workers"]),
    ]
    require(set(heads) == {t["name"] for t in topics}, "retained_topic_identity")
    for topic in topics:
        original = source / "segments" / topic["id"]
        restored = destination / "segments" / topic["id"]
        restored.mkdir()
        end = heads[topic["name"]]
        anchor = {"next": 0, "sha256": None}
        while anchor["next"] < end:
            anchor = copy_segment(original, restored, anchor["next"], end)
        (restored / "head").write_bytes(historical.encoded(anchor) + b"\n")
    return manifest


def verify(work, source, report):
    original = json.loads(
        (source / ".cache/lifecycle-preservation-qualification/latest.json").read_bytes()
    )
    require(
        original["status"] == "passed" and re.fullmatch("[0-9a-f]{32}", original["attempt"]),
        "retained_p16_prerequisite",
    )
    base = source / ".cache/lifecycle-preservation-work" / original["attempt"]
    archive = base / "capture/archive"
    run = original["late"]["replay"]["run_id"]
    require(str(uuid.UUID(run)) == run, "retained_run")
    original_run = base / "capture/isolated-replay/runs" / run
    spec = historical.verified(original_run / "run.json")
    report.update(
        source_attempt=original["attempt"], source_run=run, prefix=spec["archive_prefix_sha256"]
    )
    restored = work / "archive"
    manifest = restore_prefix(archive, restored, spec["heads"])
    requests = work / "requests"
    requests.mkdir(mode=0o700)
    config = ReplayConfig(
        restored,
        work / "replays",
        requests,
        JARS["reader"],
        file_hash(JARS["reader"]),
        JARS["historical"],
        JARS["current"],
    )
    catalog = ArchiveConsole(config)
    require(catalog.refresh() == spec["archive_prefix_sha256"], "retained_prefix_changed")
    root = work / "candidate-store"
    shutil.copytree(base / "candidate-store", root)
    candidate = Store(root, AUTHORITY, JARS["producer"])
    literal = next(
        c["bundles"]["A"]["counts"]
        for c in packet("expectations")["cases"]
        if c["case_id"] == "audit-whoami"
    )
    result = original_run / "units/000000/result.json"
    require(file_hash(result) == original["late"]["result_sha256"], "retained_source_receipt")
    evidence = json.loads(result.read_bytes())["original_outputs"][0]
    audit = next(c for c in packet("source-cases")["cases"] if c["id"] == "audit-whoami")
    # The EOE arrived after the original timeout closed this five-member event.
    expected = dict(
        rule_evidence=dict(
            yaml=(FIXTURES / "rules/a-linux.yml").read_text(),
            title="Synthetic P12 whoami image",
            field="process.executable",
            value="/usr/bin/whoami",
        ),
        original_logs=[row["raw"]["evidence"]["inline"] for row in audit["admissions"][:-1]],
        late_evidence=dict(
            receipt=original["late"]["late_receipt"],
            manifest=original["late"]["manifest"],
            log=audit["admissions"][-1]["raw"]["evidence"]["inline"],
        ),
        event_id=original["late"]["event"],
        original_run_id=spec["request"]["original_run_id"],
        original_counts=literal,
        current_counts=literal,
        command_sha256=evidence["command_sha256"],
        bundle_sha256=evidence["bundle_sha256"],
    )

    def advance_archive():
        topic = manifest["common"]["topics"]["artifact"]
        restored_segments = restored / "segments" / topic["id"]
        source_segments = archive / "segments" / topic["id"]
        position = spec["heads"][topic["name"]]
        end = json.loads((source_segments / "head").read_bytes())["next"]
        anchor = copy_segment(source_segments, restored_segments, position, end)
        temporary = restored_segments / ".head-qualification"
        temporary.write_bytes(historical.encoded(anchor) + b"\n")
        os.replace(temporary, restored_segments / "head")
        require(
            catalog.refresh() != spec["archive_prefix_sha256"], "retained_fault_prefix_unchanged"
        )

    with management_harness(candidate, replay_config=config, archive=catalog) as api:
        verify_browser(api, config, expected, report, advance_archive=advance_archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--qualification-root",
        type=Path,
        required=True,
        help="checkout holding the successful P16 synthetic preservation qualification",
    )
    args = parser.parse_args()
    attempt = uuid.uuid4().hex
    work = ROOT / ".cache/p19-retained-prefix" / attempt
    work.mkdir(mode=0o700, parents=True)
    files = [
        *sorted((ROOT / "tools").glob("management*.py")),
        ROOT / "packages/admin-ui/dist/admin.js",
        ROOT / "packages/admin-ui/replay-browser.mjs",
    ]
    report = dict(
        attempt=attempt,
        status="failed",
        platform=platform.platform(),
        source_revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        source_sha256={p.name: file_hash(p) for p in files},
        jar_sha256={
            role: file_hash(JARS[role]) for role in ("producer", "historical", "current", "reader")
        },
    )
    try:
        verify(work, args.qualification_root.resolve(), report)
        report["status"] = "passed"
    except Exception as error:
        report["error_type"] = type(error).__name__
        (work / "private-traceback.txt").write_text(traceback.format_exc())
    write(work / "sanitized-result.json", report)
    print(json.dumps({"attempt": attempt, "status": report["status"]}), flush=True)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
