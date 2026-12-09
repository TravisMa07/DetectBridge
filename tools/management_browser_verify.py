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
        for person in snapshot["participants"]:
            status = (
                "Rejected"
                if person["rejected"]
                else "Acknowledged"
                if person["durable"]
                else "Waiting"
            )
            self.ui(
                "text",
                text=f"{person['worker_id']} / {person['incarnation']} · {status}",
                exact=True,
            )
