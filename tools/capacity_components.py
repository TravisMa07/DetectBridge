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


if __name__ == "__main__":
    import argparse
    import os
    import platform
    from pathlib import Path

    from capacity import canonical, digest, percentiles
    from capacity_run import command, utc

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--auth", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    root = args.folder.resolve()
    if not root.is_relative_to((ROOT / ".cache").resolve()):
        parser.error("choose a new private directory under .cache")
    root.mkdir(mode=0o700)
    data = measure(root, args.auth)
    data.update(
        version=1,
        scope="Java components only",
        completed=utc(),
        source=command("git", "rev-parse", "HEAD"),
        os=platform.platform(),
        java=command(".cache/jdk/bin/java", "--version").splitlines()[0],
        jar=sha(JAR.read_bytes()),
        plan=sha(PLAN.read_bytes()),
        probe=sha((ROOT / "tools/CapacityComponents.java").read_bytes()),
    )
    (root / "components.json").write_bytes(canonical(data))
    print(digest(data))
    for s in data["samples"]:
        t = s["ns"]
        print(
            s["stage"],
            "ops/s",
            [50e9 / sum(series) for series in (t[:50], t[50:])],
            "p50/p95/p99 ms",
            percentiles(t),
        )
