"""Qualify the P19 journey against a new signed deployment and its actual archive."""

import time
import uuid

from lifecycle_archive_graph import manifest_for
from lifecycle_archive_verify import JARS, archive_command, main, register_objects, write
from lifecycle_preservation import READER_SHA
from lifecycle_runtime_cases import FIXTURES, WORKERS, packet, require
from management_archive_console import ArchiveConsole
from management_browser_verify import verify_live_paging
from management_observations import collect
from management_qualification import management_harness
from management_replay import ReplayConfig
from management_replay_browser import verify_browser


def qualify(qual, work, validator, report):
    runtime = qual.runtime
    report["scope"] = "P19 two-worker browser investigation and isolated replay"
    report["phase"] = "signed_workers"
    qual.setup_workers()
    original_command = qual.current["command_sha256"]
    capture = work / "capture"
    capture.mkdir(mode=0o700)
    manifest = manifest_for(runtime, str(uuid.uuid4()), register_objects(capture, validator))
    write(capture / "archive.json", manifest)
    archive_path = "/archive-work/archive"
    archive_command(capture, "init", archive_path, archive_path + ".json", "/archive-work/objects")

    def drain():
        archive_command(capture, "drain", archive_path, "kafka:9092", runtime=runtime)

    drain()
    runtime.register_preservation(capture / "archive", 32, 128)
    requests = work / "requests"
    requests.mkdir(mode=0o700)
    config = ReplayConfig(
        capture / "archive",
        work / "replays",
        requests,
        JARS["reader"],
        READER_SHA,
        JARS["historical"],
        JARS["current"],
    )
    console = ArchiveConsole(config)
    with management_harness(qual.store, replay_config=config, archive=console) as h:
        report["phase"] = "archive_delay"
        worker = WORKERS[0]
        topic = runtime.state["workers"][worker]["input_topic"]
        last_slot = -1

        def sample(expected):
            nonlocal last_slot
            # Distinct live sampling intervals, even when a native operation is very fast.
            time.sleep(max(0, 15 * (last_slot + 1) - time.time()))
            measured = collect(runtime, h.store, once=True)
            require(measured is not None, "missing_live_observation")
            point = measured[topic]
            last_slot = int(time.time()) // 15
            require(point["end"] - point["head"] == expected, "archive_lag")
            report.setdefault("archive_samples", []).append(
                dict(
                    topic_id=point["topic_id"],
                    end=point["end"],
                    head=point["head"],
                    observed_slot=last_slot,
                    expected_lag=expected,
                )
            )

        sample(0)
        cases = [qual.extra("security-alice", i) for i in range(110, 116)]
        receipts = runtime.admit(worker, [case["admissions"][0] for case in cases])
        for case, receipt in zip(cases, receipts, strict=True):
            qual.add_case(case, "A", receipts=[receipt])
        sample(6)
        qual.collect()
        qual.publish("B")
        qual.converge()
        drain()
        sample(0)
        report["phase"] = "archive_browser_journey"
        console.refresh()
        literal = next(
            c["bundles"]
            for c in packet("expectations")["cases"]
            if c["case_id"] == "security-alice"
        )
        verify_browser(
            h,
            config,
            dict(
                event_id=cases[0]["expected"]["event_id"],
                original_run_id=cases[0]["run_id"],
                rule_evidence=dict(
                    yaml=(FIXTURES / "rules/a-windows.yml").read_text(),
                    title="P15 original synthetic Alice lifecycle test",
                    field="user.name",
                    value="Alice",
                ),
                original_logs=[cases[0]["admissions"][0]["raw"]["evidence"]["inline"]],
                original_counts=literal["A"]["counts"],
                current_counts=literal["B"]["counts"],
                bundle_sha256=qual.bundles["B"]["manifest"]["bundle_sha256"],
                command_sha256=original_command,
                input_offset=receipts[0]["offset"],
            ),
            report,
            delayed_topic=topic,
        )
        report["phase"] = "browser_concurrent_arrival"
        added = qual.extra("security-alice", 116)

        def publish_new():
            fresh = runtime.admit(worker, [added["admissions"][0]])
            qual.add_case(added, "B", receipts=fresh)
            qual.collect()
            drain()
            console.refresh()

        report["concurrent_paging"] = verify_live_paging(h, cases, added, publish_new)


if __name__ == "__main__":
    raise SystemExit(main(qualify, name="management-console"))
