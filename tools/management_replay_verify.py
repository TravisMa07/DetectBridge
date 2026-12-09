"""Qualify managed replay through the HTTP API using a P15b2 public synthetic capture."""

import argparse
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import traceback
import uuid
from pathlib import Path
from unittest.mock import patch

import lifecycle_replay
import management_api
import management_replay
from lifecycle import Store as CandidateStore
from lifecycle_archive_verify import JARS, check_results, contents, file_hash, requests, write
from lifecycle_runtime_cases import AUTHORITY, ROOT, require
from management_operation import OperationUnavailable
from management_qualification import management_harness
from management_replay import ReplayConfig


def interrupted_executor(config, run_id, data, channel):
    """Qualification-only replacement entry point for the normal spawned child."""

    def stop(phase):
        if phase == "after_result_publication":
            write(config.workspace.parent / "interruption.json", dict(phase=phase, run_id=run_id))
            os._exit(72)

    with patch.object(lifecycle_replay, "HOOK", stop):
        management_replay.execute(config, run_id, data, channel)


def interrupted_worker():
    with patch.object(management_replay, "execute", interrupted_executor):
        try:
            management_api.main()
        except OperationUnavailable:
            return 72
    return 1


def selection_args(config, request):
    import historical

    data = historical.encoded(request) + b"\n"
    digest = historical.sha(data)
    with os.fdopen(
        os.open(config.requests / (digest + ".json"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
        "wb",
    ) as file:
        file.write(data)
    return dict(request_sha256=digest, mode=request["mode"])


def verify(work, source, report):
    import historical

    summary = json.loads(
        (source / ".cache/lifecycle-archive-qualification/latest.json").read_bytes()
    )
    require(
        summary["status"] == "passed" and re.fullmatch("[0-9a-f]{32}", summary["attempt"]),
        "management_archive_prerequisite",
    )
    capture = source / ".cache/lifecycle-archive-work" / summary["attempt"]
    report["capture_attempt"] = summary["attempt"]
    report["source_archive_id"] = summary["capture"]["archive_id"]
    # Copy the retained synthetic capture. Opening a P15 store can recover its head.
    archive = work / "archive"
    shutil.copytree(capture / "capture/archive", archive)
    candidate_root = work / "candidate-store"
    shutil.copytree(capture / "candidate-store", candidate_root)
    candidate = CandidateStore(candidate_root, AUTHORITY, JARS["producer"])
    config = ReplayConfig(
        archive,
        work / "replays",
        work / "requests",
        JARS["reader"],
        file_hash(JARS["reader"]),
        JARS["historical"],
        JARS["current"],
    )
    config.requests.mkdir(mode=0o700)
    report["jars"] = {
        role: file_hash(JARS[role]) for role in ("reader", "producer", "historical", "current")
    }
    original = contents(archive)
    # The P15b2 wire and fixture oracle selects the original audit membership.
    export = work / "export.ndjson"
    lifecycle_replay.archive_command(
        config.reader, ["export", archive], export, work, 128 * historical.MIB
    )
    with export.open("rb") as stream:
        header = json.loads(next(stream))
        wires = [json.loads(line) for line in stream]
    require(
        header["manifest"]["archive_id"] == report["source_archive_id"],
        "management_archive_identity",
    )
    cases, selection = requests(header["manifest"], wires)[1]
    require(
        all(case["id"].startswith("audit") for case in cases) and len(cases) == 2,
        "management_audit_cases",
    )
    with management_harness(candidate, replay_config=config) as api:
        observed = {}
        for mode in ("historical", "current"):
            request = copy.deepcopy(selection)
            if mode == "current":
                refs = [ref for unit in selection["units"] for ref in unit["inputs"]]
                schedule = [dict(at_ms=i, action="input", input=ref) for i, ref in enumerate(refs)]
                schedule.append(dict(at_ms=len(refs), action="end", input=None))
                request.update(
                    mode=mode,
                    bundle_sha256=summary["bundles"]["B"]["bundle_sha256"],
                    schedule=schedule,
                )
            key = str(uuid.uuid4())
            args = selection_args(config, request)
            job = api.submit("replay", args, key)
            run = job["id"]
            require(
                job["state"] == "queued" and api.submit("replay", args, key)["id"] == run,
                "management_submission",
            )
            total = len(request["units"] if mode == "historical" else request["schedule"])
            expected_progress = dict(
                mode=mode, run_id=run, committed_units=total, total_units=total
            )
            if mode == "historical":
                stopped = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        "import management_replay_verify as q; "
                        "raise SystemExit(q.interrupted_worker())",
                        *api.worker_command[2:],
                    ],
                    cwd=Path(__file__).parent,
                    timeout=900,
                )
                partial = api.get(run)
                report["interrupted_job"] = {
                    k: partial[k] for k in ("state", "error", "progress", "attempts")
                }
                require(
                    (work / "interruption.json").is_file(),
                    "management_executor_interruption_unreached",
                )
                marker = json.loads((work / "interruption.json").read_bytes())
                require(
                    stopped.returncode == 72
                    and marker == dict(phase="after_result_publication", run_id=run)
                    and partial["state"] == "running"
                    and partial["attempts"] == 1
                    and partial["progress"] == (expected_progress | {"committed_units": 1}),
                    "management_interruption",
                )
                first_unit = contents(config.workspace / "runs" / run / "units/000000")
            api.dispatch_once()
            finished = api.get(run)
            receipt = dict(status="complete", mode=mode, run_id=run, units=total)
            require(
                finished["state"] == "succeeded"
                and finished["result"] == receipt
                and finished["progress"] == expected_progress
                and finished["attempts"] == (2 if mode == "historical" else 1)
                and api.submit("replay", args, key)["id"] == run,
                "management_replay_receipt",
            )
            dest = config.workspace / "runs" / run
            spec = historical.verified(dest / "run.json")
            require(spec["request"] == request and spec["run_id"] == run, "management_replay_spec")
            results = [
                json.loads(path.read_bytes())
                for path in sorted((dest / "units").glob("*/result.json"))
            ]
            require(len(results) == total, "management_result_count")
            reviewed = check_results(cases, results, "A" if mode == "historical" else "B", run)
            observed[mode] = {
                event: entry["actual_counts"] for event, entry in reviewed["events"].items()
            }
            if mode == "historical":
                require(
                    contents(dest / "units/000000") == first_unit and reviewed["ordered_members"],
                    "management_historical_prefix_or_membership",
                )
            else:
                require(
                    all(result["bundle_sha256"] == request["bundle_sha256"] for result in results)
                    and results[-1]["state"]["assembler"]["runs"][run] == "ended",
                    "management_current_policy",
                )
            report[mode] = dict(
                units=total,
                attempts=finished["attempts"],
                events=len(reviewed["events"]),
                original_member_groups=len(reviewed["ordered_members"]),
            )
        require(observed["historical"] != observed["current"], "management_changed_policy")
        invalid = copy.deepcopy(selection)
        invalid["original_run_id"] = str(uuid.uuid4())
        bad = api.submit("replay", selection_args(config, invalid))
        api.dispatch_once()
        failed = api.get(bad["id"])
        require(
            failed["state"] == "failed"
            and failed["error"] == "replay_selection_invalid"
            and failed["progress"]["committed_units"] == 0
            and not (config.workspace / "runs" / bad["id"]).exists(),
            "management_semantic_failure",
        )
        audit = api.audit()
        require(
            any(r["job_id"] == bad["id"] and r["state"] == "failed" for r in audit),
            "management_failure_history",
        )
        report["rejection"] = failed["error"]
    require(contents(archive) == original, "management_archive_mutated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qualification-root", type=Path, default=ROOT)
    args = parser.parse_args()
    attempt = uuid.uuid4().hex
    work = ROOT / ".cache/management-replay-work" / attempt
    work.mkdir(mode=0o700, parents=True)
    reports = ROOT / ".cache/management-replay-qualification"
    reports.mkdir(mode=0o700, parents=True, exist_ok=True)
    report = dict(
        attempt=attempt,
        status="failed",
        platform=platform.platform(),
        source_revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        source_sha256={
            p.name: file_hash(p) for p in sorted((ROOT / "tools").glob("management*.py"))
        },
    )
    try:
        verify(work, args.qualification_root.resolve(), report)
        report["status"] = "passed"
    except Exception as error:
        report["exception_class"] = type(error).__name__
        if re.fullmatch(r"[a-z0-9_]{1,100}", str(error)):
            report["category"] = str(error)
        (work / "private-traceback.txt").write_text(traceback.format_exc())
    write(reports / (attempt + ".json"), report)
    write(reports / "latest.json", report)
    print(
        json.dumps({key: report.get(key) for key in ("attempt", "status", "category")}), flush=True
    )
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
