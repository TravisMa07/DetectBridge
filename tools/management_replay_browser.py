"""Qualify the operator journey through Chromium and the production loopback listener."""

import json
import subprocess
import sys
from pathlib import Path

import historical
from lifecycle_archive_verify import contents
from lifecycle_runtime_cases import require

ROOT = Path(__file__).resolve().parents[1]


def verify_browser(harness, config, expected, report, *, delayed_topic=None, advance_archive=None):
    """expected supplies event_id, original_run_id, original_counts, current_counts and bundle_sha256.

    For a measured stage drill-down supply delayed_topic and expected.input_offset
    from the original broker receipt. The caller owns the isolated deployment and
    an initialized production ArchiveConsole on the same management harness.
    """
    before = contents(config.archive)
    with subprocess.Popen(
        ["node", str(ROOT / "packages/admin-ui/replay-browser.mjs")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        assert process.stdin and process.stdout

        writer, reader = process.stdin, process.stdout

        def drive(op, **args):
            writer.write(json.dumps(dict(op=op, **args)) + "\n")
            writer.flush()
            reply = json.loads(reader.readline())
            if "failure" in reply:
                raise AssertionError(
                    f"browser {reply['failure']}: {reply['error']} {reply['detail']}"
                )
            return reply["result"]

        try:
            trace = drive(
                "open",
                url=f"http://127.0.0.1:{harness.port}",
                token=harness.token,
                expected=expected,
                topic=delayed_topic,
                offset=expected.get("input_offset"),
            )
            job_count = sum(j["operation"] == "replay" for j in harness.store.list_jobs(100))
            records = []
            for mode in ("historical", "current"):
                submit = drive(
                    "launch",
                    mode=mode,
                    bundle=expected["bundle_sha256"],
                    drop=mode == "historical",
                    token=harness.token,
                )
                run = submit["id"]
                require(harness.get(run)["state"] == "queued", "browser_queued")
                if mode == "current":
                    # Interrupt the real isolated controller after its first atomic result.
                    attempt = subprocess.run(
                        [
                            sys.executable,
                            "-c",
                            "import management_replay_verify as q; "
                            "raise SystemExit(q.interrupted_worker())",
                            *harness.worker_command[2:],
                        ],
                        cwd=ROOT / "tools",
                        timeout=900,
                    )
                    require(attempt.returncode == 72, "browser_interruption")
                    first_digest = drive("partial")
                harness.dispatch_once()
                job = harness.get(run)
                require(
                    job["state"] == "succeeded" and job["result"]["run_id"] == run,
                    "browser_executor_outcome",
                )
                journal = config.workspace / "runs" / run
                spec = historical.verified(journal / "run.json")
                preview = submit["preview"]
                request = spec["request"]
                require(
                    spec["preview_sha256"] == preview["request_sha256"]
                    and spec["archive_prefix_sha256"] == preview["archive_prefix_sha256"]
                    and request["mode"] == mode
                    and request["original_run_id"] == expected["original_run_id"]
                    and request["units"][0]["inputs"]
                    == [
                        {k: member["reference"][k] for k in ("topic", "offset", "value_sha256")}
                        for member in trace["members"]
                    ],
                    "browser_selection_scope",
                )
                observed = drive(
                    "finish",
                    counts=expected[
                        "original_counts" if mode == "historical" else "current_counts"
                    ],
                )
                digests = [
                    historical.sha(
                        historical.read(
                            journal / "units" / f"{i:06d}" / "result.json", 32 * historical.MIB
                        )
                    )
                    for i in range(observed["units"])
                ]
                require(
                    observed["result_sha256"] == digests and job["result"]["units"] == len(digests),
                    "browser_result_receipt",
                )
                if mode == "current":
                    require(
                        observed["result_sha256"][0] == first_digest and job["attempts"] == 2,
                        "browser_resume_changed_prefix",
                    )
                records.append(
                    dict(
                        mode=mode,
                        job_id=run,
                        archive_prefix=preview["archive_prefix_sha256"],
                        request_sha256=preview["request_sha256"],
                        **observed,
                    )
                )
            require(contents(config.archive) == before, "browser_archive_mutation")
            # Faults below affect only the qualification deployment. Restore its published
            # result before issuing any other read or running another worker.
            result_path = (
                config.workspace / "runs" / records[-1]["job_id"] / "units/000000/result.json"
            )
            missing_path = result_path.with_name("held-for-qualification")
            result_path.rename(missing_path)
            try:
                drive("missing")
            finally:
                missing_path.rename(result_path)
            rejected = drive(
                "launch",
                mode="historical",
                bundle=expected["bundle_sha256"],
                drop=False,
                token=harness.token,
            )
            rejected_run = rejected["id"]
            if advance_archive:
                advance_archive()
                harness.dispatch_once()
                error = "replay_preview_changed"
            else:
                # Simulate a deployment losing a reviewed request between acceptance and dispatch.
                path = config.requests / (rejected["preview"]["request_sha256"] + ".json")
                held = path.with_name(path.name + ".held")
                path.rename(held)
                try:
                    harness.dispatch_once()
                    error = "replay_request_invalid"
                    drive("failure", error=error)
                finally:
                    held.rename(path)
            require(
                harness.get(rejected_run)["error"] == error
                and not (config.workspace / "runs" / rejected_run).exists(),
                "browser_failed_job",
            )
            if advance_archive:
                drive("failure", error=error)
            drive("back")
            require(len({r["processing_id"] for r in records}) == 2, "browser_replay_identity")
            require(
                sum(j["operation"] == "replay" for j in harness.store.list_jobs(100))
                == job_count + 3,
                "browser_duplicate_job",
            )
            report["browser_replay"] = dict(
                runs=records,
                original_command=trace["command_sha256"],
                input_count=len(trace["members"]),
                original_logs_verified=trace["original_logs_verified"],
                explained_rule_field=trace["explained_rule_field"],
                graph=trace["graph"],
                archive_unchanged=True,
                interrupted_current_resumed=True,
                unavailable_result_checked=True,
                failure=error,
            )
        finally:
            process.stdin.close()
