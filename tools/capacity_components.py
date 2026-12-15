"""Verify the private recording and time the deployed Java libraries."""

import json
import subprocess

from capacity_run import CASES, JAR, PLAN, ROOT, sha
from linux_assembly_recorded import reviewed_rows


def measure(folder, auth):
    catalog, rows = reviewed_rows(auth, folder / "original.ndjson")
    selected = [rows[i] for i in (2, 8)]
    if [r["raw"]["evidence"]["sha256"] for r in selected] != [
        e["sha256"] for e in catalog["expectations"] if e["disposition"] == "normalized"
    ]:
        raise ValueError("recording_changed")
    inputs = folder / "auth.json"
    inputs.write_text(json.dumps(selected))
    win = json.loads(
        (ROOT / "packages/windows-adapters/profiles/security.expected.json").read_bytes()
    )
    row = json.loads(CASES.read_bytes())["windows"]
    from integration_cases import identity

    raw = row["raw"]
    win["detectbridge"]["run_id"] = row["context"]["run_id"]
    win["detectbridge"]["evidence"][0]["record_id"] = raw["record_id"]
    win["event"]["id"] = identity(
        [raw["source"]["namespace"], raw["source"]["instance"], [raw["record_id"]]]
    )
    literal = folder / "windows.json"
    literal.write_text(json.dumps(win))
    logging_jar = next(
        (ROOT / ".cache/gradle/caches/modules-2/files-2.1/org.slf4j/slf4j-api/2.0.20").glob(
            "*/*.jar"
        )
    )
    if (
        sha(logging_jar.read_bytes())
        != "7e1446499b359675d8aabe6af2de86b85e72ae8a2a932c0b40d0e5ba57097439"
    ):
        raise ValueError("unverified_logging_api")
    output = subprocess.check_output(
        [
            ROOT / ".cache/jdk/bin/java",
            "-Xmx512m",
            "-cp",
            f"{JAR}:{logging_jar}",
            ROOT / "tools/CapacityComponents.java",
            PLAN,
            CASES,
            ROOT / "contracts/integration-runtime/v1/fixtures/expectations.json",
            inputs,
            literal,
        ],
        timeout=120,
        text=True,
    )
    return dict(
        catalog=sha((ROOT / "catalog/recordings/openssh9-password-lab-v1.json").read_bytes()),
        cases=sha(CASES.read_bytes()),
        samples=[json.loads(line) for line in output.splitlines()],
    )
