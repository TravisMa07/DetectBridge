"""Observe the actual operator forms through a temporary Chromium session."""

import contextlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def browser(harness):
    with subprocess.Popen(
        ["node", ROOT / "packages/admin-ui/browser.mjs"],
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
                    f"browser {op} {args.get('label', args.get('text', ''))}: {reply['failure']}"
                )
            return reply["result"]

        try:
            drive("open", url=f"http://127.0.0.1:{harness.port}")
            drive("login", token=harness.token)
            yield drive
        finally:
            writer.close()


def verify_live_paging(harness, cases, added_case, publish_new):
    """Keep page one open across admission, archive drain and verified catalog refresh."""
    expected = {c["run_id"]: c["expected"]["event_id"] for c in cases}
    original_runs = set(expected)
    with browser(harness) as ui:
        ui("link", label="Events & detections")
        ui("input", label="Source", value="synthetic-p11/synthetic-origin")
        ui("select", label="Page size", value="2")
        ui("press", label="Apply filters")

        def collect(first):
            rows = list(first["rows"])
            page = first
            while page["more"] and len(rows) <= len(expected) + 2:
                ui("link", label="Next page")
                page = ui("timeline")
                assert len(page["rows"]) > 0
                rows.extend(page["rows"])
            assert not page["more"]
            assert len(rows) == len({r["id"] for r in rows})
            return rows

        # Anchor page one to an immutable prefix before the producer admits the new occurrence.
        first = ui("timeline")
        assert len(first["rows"]) == 2 and first["more"]
        publish_new()
        pinned = collect(first)
        assert {r["run"] for r in pinned} == original_runs and len(pinned) == len(cases)
        assert all(r["event"] == expected[r["run"]] for r in pinned)
        old_ids = {r["id"] for r in pinned}
        ui("press", label="Refresh timeline")
        fresh = collect(ui("timeline"))
        expected[added_case["run_id"]] = added_case["expected"]["event_id"]
        assert {r["run"]: r["event"] for r in fresh} == expected
        assert len(fresh) == len(expected) and old_ids < {r["id"] for r in fresh}
        return dict(
            pinned_occurrences=len(old_ids),
            fresh_occurrences=len(fresh),
            inserted_run=added_case["run_id"],
            page_size=2,
        )


class DeploymentBrowser:
    def __init__(self, drive, harness):
        self.ui = drive
        self.harness = harness

    def prepare(self, target, action):
        ui = self.ui
        ui("input", label="Bundle SHA-256", value=target)
        ui("job", label="Inspect candidate")
        self.harness.dispatch_once()
        ui("text", text="Observed revision")
        job = ui("job", label="Prepare rollback" if action == "rollback" else "Prepare activation")
        self.harness.dispatch_once()
        ui("text", text="prepared", exact=True)
        receipt = self.harness.get(job)["result"]
        assert receipt["command"]["bundle_sha256"] == target
        return receipt["command"]

    def publish(self, action):
        job = self.ui("job", label="Publish rollback" if action == "rollback" else "Activate")
        self.ui("text", text="queued", exact=True)
        return self.harness.get(job)

    def observe(self, snapshot):
        self.ui("text", text=snapshot["state"], exact=True)
        self.ui("text", text=snapshot["command_sha256"], exact=True)
        for index, person in enumerate(snapshot["participants"], start=1):
            status = (
                "Rejected"
                if person["rejected"]
                else "Acknowledged"
                if person["durable"]
                else "Waiting"
            )
            self.ui(
                "text",
                text=f"Worker {index} · {status}",
                exact=True,
            )
            self.ui(
                "text",
                text=f"Worker {index} · {person['worker_id']} / {person['incarnation']}",
                exact=True,
            )
