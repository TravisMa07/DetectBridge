"""Private P20 collector. Only the offline report reader is imported by HTTP."""

import argparse
import copy
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from integration import Integration, runtime_binding
from integration_cases import ROOT, encoded, identity
from integration_oracle import Oracle
from integration_verify import wait_outputs
from search_writer import SearchWriter
from search_writer_qualification import SEARCH_TOPICS, check_views, offsets, require
from stack import project_lock

JAR = ROOT / "packages/integration-job/build/libs/integration-job.jar"
PLAN = ROOT / ".cache/integration/plan.json"
CASES = ROOT / ".cache/integration/cases.json"


def command(*args):
    return subprocess.check_output(args, text=True, timeout=60).strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def utc():
    return datetime.now(UTC).isoformat()


def rows(template, start, count):
    result = []
    for index in range(start, start + count):
        row = copy.deepcopy(template)
        raw = row["raw"]
        cursor = f"capacity-{index:04}"
        raw["cursor"]["value"] = cursor
        raw["record_id"] = identity(
            [raw["source"]["namespace"], raw["source"]["instance"], ["native", cursor]]
        )
        result.append(row)
    return result


def memory(ids):
    values = command(
        "docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", *ids
    ).splitlines()
    require(len(values) == len(ids), "missing_container")
    total = 0
    for item in values:
        match = re.fullmatch(r"([0-9.]+)([KMGT]?i?B)", item.split("/")[0].strip())
        if not match:
            raise ValueError("memory_unit")
        total += round(float(match[1]) * 1024 ** ["B", "KiB", "MiB", "GiB", "TiB"].index(match[2]))
    return total


def burst(pipeline, writer, oracle, ids, batch, point, persist):
    start = len(oracle.inputs)
    for row in batch:
        oracle.event(row, "windows")
    data = [encoded(row) for row in batch]
    point.update(
        utc=utc(),
        start=start,
        requested=len(batch),
        sizes=list(map(len, data)),
        inputs=sha(b"".join(data)),
        samples=[],
    )
    persist()
    anchor = time.monotonic_ns()

    def elapsed():
        return time.monotonic_ns() - anchor

    point.update(offer=elapsed(), offered=len(data))
    acks = pipeline.inject_rows(data)
    point.update(ack=elapsed(), offsets=[ack["offset"] for ack in acks])
    oracle.register(batch, acks)
    target = start + len(batch)
    require(point["offsets"] == list(range(start, target)), "ack_gap")
    persist()
    while True:
        container_bytes = memory(ids)
        current = offsets(writer)
        at = elapsed()
        values = [
            [current[t]["end"], current[t]["committed"]] if t in current else None
            for t in SEARCH_TOPICS
        ]
        point["samples"].append(dict(at=at, memory=container_bytes, topics=values))
        persist()
        require(at <= 60_000_000_000, "drain_timeout")
        if values == [[target, target], [target, target], [0, 0], [0, 0]]:
            break
    time.sleep(max(0, 20 - elapsed() / 1e9))
    output = wait_outputs(pipeline, oracle)
    require(len(output) == 3 * target, "unexpected_physical_output")
    docs = check_views(writer, output)
    require(len(docs) == 2 * target, "search_receipts")
    point.update(
        outputs=len(output),
        documents=len(docs),
        readback=sha(encoded(sorted(docs.values(), key=lambda d: d["content_sha256"]))),
    )
    persist()
    print(len(batch), at / 1e9, "seconds to observed drain", flush=True)


def collect(folder, run):
    project = "detectbridge-p13-search-" + uuid.uuid4().hex[:10]
    pipeline, writer = Integration(project), SearchWriter(project)
    network = folder / "profile.json"
    network.write_text(
        json.dumps(
            {
                "services": {
                    "kafka": {"environment": {"KAFKA_HEAP_OPTS": "-Xms256m -Xmx256m"}},
                    "opensearch": {"environment": {"OPENSEARCH_JAVA_OPTS": "-Xms512m -Xmx512m"}},
                }
                if run["profile"] == "small-heap"
                else {},
                "networks": {
                    name: {"ipam": {"config": [{"subnet": f"10.199.{i}.0/24"}]}}
                    for i, name in enumerate(["internal", "access"])
                },
            }
        )
    )
    for stack in [pipeline.stack, writer.stack, writer.transport.stack]:
        stack.capacity_overlay = network

    def persist():
        tmp = folder / "pending"
        tmp.write_bytes(encoded(run))
        tmp.replace(folder / "partial.json")

    with project_lock(project):
        try:
            print(project, flush=True)
            persist()
            pipeline.init()
            pipeline.stack.init("full")
            pipeline.stack.up("full")
            pipeline.start()
            writer.init()
            writer.start()
            config = pipeline.config()
            plan = pipeline.qualification_plan()
            require(
                plan == json.loads(PLAN.read_bytes())
                and config["bundle"]["jar_sha256"] == sha(JAR.read_bytes()),
                "stale_build",
            )
            oracle = Oracle(config, runtime_binding(config), plan)
            containers = [c for c in pipeline.stack.containers() if c["State"]["Running"]]
            ids = [c["Id"] for c in containers]
            for service, settings in json.loads(network.read_bytes())["services"].items():
                container = next(
                    c
                    for c in containers
                    if c["Config"]["Labels"]["com.docker.compose.service"] == service
                )
                for key, value in settings["environment"].items():
                    require(f"{key}={value}" in container["Config"]["Env"], "heap_profile_mismatch")
            run["limits"] = {
                c["Config"]["Labels"]["com.docker.compose.service"]: [
                    c["HostConfig"]["Memory"],
                    c["HostConfig"]["NanoCpus"],
                    c["Image"],
                ]
                for c in containers
            }
            template = json.loads(CASES.read_bytes())["windows"]
            start = time.monotonic_ns()
            list(map(encoded, rows(template, 0, 48)))
            run["prepare_ns"] = time.monotonic_ns() - start
            for n in [1, 2, 8, 24, 2, 8, 24]:
                require(shutil.disk_usage(folder).free > 2**31, "disk_margin")
                point: dict = {}
                run["bursts"].append(point)
                burst(
                    pipeline,
                    writer,
                    oracle,
                    ids,
                    rows(template, len(oracle.inputs), n),
                    point,
                    persist,
                )
        except BaseException as error:
            run["failure"] = type(error).__name__
            persist()
            raise
        finally:
            if (pipeline.stack.folder / "state.json").exists():
                pipeline.stack.down()
                pipeline.stack.compose("down", "--volumes", "--remove-orphans", profile="full")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--auth", type=Path, required=True)
    parser.add_argument("--profile", choices=["standard", "small-heap"], default="standard")
    args = parser.parse_args()
    os.umask(0o077)
    folder = args.folder.resolve()
    if not folder.is_relative_to((ROOT / ".cache").resolve()):
        parser.error("choose a new private directory under .cache")
    folder.mkdir(mode=0o700)
    plan = json.loads(PLAN.read_bytes())
    run = dict(
        version=1,
        profile=args.profile,
        docker_ram=int(command("docker", "info", "--format", "{{.MemTotal}}")),
        docker_cpus=int(command("docker", "info", "--format", "{{.NCPU}}")),
        collector=sha(Path(__file__).read_bytes()),
        revision=command("git", "rev-parse", "HEAD"),
        os=platform.platform(),
        cpu=command("sysctl", "-n", "machdep.cpu.brand_string")
        if platform.system() == "Darwin"
        else platform.machine(),
        cores=os.cpu_count(),
        ram=os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"),
        disk_free=shutil.disk_usage(folder).free,
        load=list(os.getloadavg()),
        docker=command("docker", "version", "--format", "{{.Server.Version}}"),
        java=command(".cache/jdk/bin/java", "--version").splitlines()[0],
        python=platform.python_version(),
        plan=sha(PLAN.read_bytes()),
        jar=sha(JAR.read_bytes()),
        rules=[[r["id"], r["revision"]] for r in plan["rules"]],
        bursts=[],
    )
    collect(folder, run)
    from capacity_components import measure

    try:
        run["components"] = measure(folder, args.auth)
    except Exception as error:
        run["failure"] = type(error).__name__
        (folder / "partial.json").write_bytes(encoded(run))
        raise
    run["completed"] = utc()
    from capacity import report

    report(run)
    pending = folder / "pending"
    pending.write_bytes(encoded(run))
    pending.replace(folder / "run.json")
    print(sha(encoded(run)))


if __name__ == "__main__":
    main()
