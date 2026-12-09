"""Live admission checks for the explicitly registered single-host lifecycle deployment."""

import base64
import hashlib
import os
import re
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

import lifecycle as local
from lifecycle_runtime import MIB, ROOT, encoded, identity, require

READER = ROOT / "packages/lifecycle-archive/build/libs/lifecycle-archive.jar"
READER_SHA = "4ee221bd38c55395b0308450c24119e553023998dc6e9a4eeb9a37c7b598db52"
RESERVE = 128 * MIB
CAP = 2048 * MIB
SLOT = 8 * MIB


def validate(profile):
    require(
        isinstance(profile, dict)
        and set(profile)
        == {"version", "archive", "binding", "input_slots", "total_slots", "archive_cap"}
        and profile["version"] == "preservation/1"
        and isinstance(profile["archive"], str)
        and Path(profile["archive"]).is_absolute()
        and ".." not in Path(profile["archive"]).parts
        and isinstance(profile["binding"], str)
        and re.fullmatch("[0-9a-f]{64}", profile["binding"])
        and type(profile["input_slots"]) is int
        and type(profile["total_slots"]) is int
        and 1 <= profile["input_slots"] <= 128
        and profile["input_slots"] <= profile["total_slots"] <= 256
        and type(profile["archive_cap"]) is int
        and RESERVE <= profile["archive_cap"] <= CAP,
        "preservation_profile",
    )


@contextmanager
def pinned_reader():
    data = local.read(READER, 64 * MIB)
    require(hashlib.sha256(data).hexdigest() == READER_SHA, "preservation_reader_identity")
    temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=temp_root, prefix="detectbridge-preservation-") as folder:
        jar = Path(folder) / "reader.jar"
        local.write_exclusive(jar, data)
        yield jar


def archive_view(runtime, archive):
    from lifecycle_archive_graph import COMMON

    root = local.path_safe(archive)
    local.disjoint(root, runtime.root)
    manifest = local.document(local.read(root / "archive.json", MIB))["manifest"]
    workers = sorted(runtime.state["workers"].items())
    common = runtime._common()
    require(
        manifest["common"] == {k: common[k] for k in (*COMMON, "cluster_id", "topics")}
        and manifest["authority_public_key"] == runtime.config["authority_public_key"]
        and manifest["workers"]
        == [
            dict(
                worker_id=wid,
                input_topic=dict(name=w["input_topic"], id=w["input_topic_id"], partition=0),
            )
            for wid, w in workers
        ],
        "preservation_archive_scope",
    )
    with pinned_reader() as jar:
        info = local.document(
            runtime._command(
                [ROOT / ".cache/jdk/bin/java", "-Xmx320m", "-jar", jar, "inspect", root]
            ).encode()
        )
    require(info["binding_sha256"] == identity(manifest), "preservation_archive_binding")
    return manifest, info


def budget(profile, inputs, heads, broker, proposed, used, archive_free, broker_free):
    validate(profile)
    require(type(proposed) is int and 0 <= proposed <= 128, "preservation_request")
    require(set(inputs) <= set(heads) and set(heads) == set(broker), "preservation_inventory")
    lag = {}
    for topic, head in heads.items():
        first, end = broker[topic]["earliest"], broker[topic]["end"]
        require(
            all(type(n) is int for n in (first, head, end)) and 0 <= first <= head <= end,
            "preservation_offset_gap",
        )
        lag[topic] = end - head
    input_lag = sum(lag[t] for t in inputs)
    total = sum(lag.values())
    charge = SLOT * (total + 8 * proposed)
    available = min(profile["archive_cap"] - used, archive_free - RESERVE, broker_free - RESERVE)
    reasons = []
    if input_lag + proposed > profile["input_slots"]:
        reasons.append("input_lag")
    if total + proposed > profile["total_slots"]:
        reasons.append("total_lag")
    if available < charge:
        reasons.append("space")
    return dict(
        allowed=not reasons,
        reasons=reasons,
        input_lag=input_lag,
        total_lag=total,
        required_bytes=charge,
        available_bytes=available,
        lag=lag,
    )


def archive_size(root):
    def fail(error):
        raise error

    used = 0
    for _, _, files, fd in os.fwalk(root, onerror=fail, follow_symlinks=False):
        for name in files:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(
                stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "preservation_archive_layout"
            )
            used += info.st_size
    return used


def observe(runtime, profile, proposed):
    validate(profile)
    archive = Path(profile["archive"])
    manifest, info = archive_view(runtime, archive)
    require(info["binding_sha256"] == profile["binding"], "preservation_archive_changed")
    owners = runtime._verify_broker_owner()
    require(
        len(owners) == 1 and owners[0]["State"]["Running"] and not owners[0]["State"]["Paused"],
        "preservation_broker_unavailable",
    )
    inputs = [w["input_topic"] for w in manifest["workers"]]
    topics = {d["name"]: d["id"] for d in (*manifest["common"]["topics"].values(), *inputs)}
    with runtime._temporary(recovery=True) as folder:
        path = folder / "topics.json"
        local.write_exclusive(path, encoded(dict.fromkeys(topics, 1)))
        broker = runtime._network("inspect", "kafka:9092", runtime._path(path))
    require(
        broker["cluster_id"] == manifest["common"]["cluster_id"]
        and set(broker["topics"]) == set(topics)
        and all(
            broker["topics"][t]["id"] == tid and broker["topics"][t]["partitions"] == 1
            for t, tid in topics.items()
        ),
        "preservation_broker_binding",
    )
    for descriptor in inputs:
        name = descriptor["name"]
        require(
            runtime.state["input_receipt_heads"].get(name, 0) == broker["topics"][name]["end"],
            "preservation_unreconciled_send",
        )
    compose = runtime.root / "broker.compose.json"
    require(
        local.document(local.read(compose, MIB))
        == runtime._broker_definition(broker["cluster_id"]),
        "broker_configuration",
    )

    def command(*args):
        return runtime._compose(runtime.config["project"], compose, "exec", "-T", "kafka", *args)

    description = command(
        "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server",
        "kafka:9092",
        "--describe",
        "--topic",
        "|".join(re.escape(t) for t in sorted(topics)),
    )
    checked = set()
    for line in description.splitlines():
        if "Configs:" in line:
            name = re.search(r"(?:^|\s)Topic:\s+(\S+)", line)
            topic = name[1] if name else ""
            policies = {v.strip() for v in line.split("Configs:", 1)[1].split(",")}
            require(
                topic in topics
                and {"retention.ms=-1", "retention.bytes=-1", "cleanup.policy=delete"} <= policies,
                "preservation_retention",
            )
            if topic == manifest["common"]["topics"]["output"]["name"]:
                require(
                    f"max.message.bytes={4 * MIB}" in policies, "preservation_output_unavailable"
                )
            checked.add(topic)
    require(checked == set(topics), "preservation_retention")
    df = command("df", "-Pk", "/var/lib/kafka/data").splitlines()
    require(
        len(df) == 2 and len(df[1].split()) >= 6 and df[1].split()[3].isdigit(),
        "preservation_broker_space",
    )
    result = budget(
        profile,
        [t["name"] for t in inputs],
        info["heads"],
        broker["topics"],
        proposed,
        archive_size(archive),
        shutil.disk_usage(archive).free,
        int(df[1].split()[3]) * 1024,
    )
    return dict(**result, binding=profile["binding"], heads=info["heads"], broker=broker)


def reconcile(manifest, receipts, rows):
    """Match every input in the verified export to its acknowledged physical position."""
    inputs = {w["input_topic"]["name"]: w["input_topic"]["id"] for w in manifest["workers"]}
    cluster = manifest["common"]["cluster_id"]
    originals = {}
    for row in rows:
        if row["topic"] in inputs:
            key = row["topic"], row["offset"]
            require(
                key not in originals
                and row["topic_id"] == inputs[key[0]]
                and row["partition"] == 0,
                "preservation_original_scope",
            )
            originals[key] = hashlib.sha256(
                base64.b64decode(row["value"], validate=True)
            ).hexdigest()
    certified = []
    for receipt in receipts:
        key = receipt["topic"], receipt["offset"]
        require(
            receipt["cluster_id"] == cluster
            and key[0] in inputs
            and receipt["topic_id"] == inputs[key[0]]
            and receipt["partition"] == 0,
            "preservation_receipt_scope",
        )
        require(
            originals.pop(key, None) == receipt["value_sha256"], "preservation_original_missing"
        )
        certified.append(receipt)
    require(not originals, "preservation_unreceipted_original")
    return certified


def inspect_originals(runtime):
    from lifecycle_replay import archive_command
    from lifecycle_runtime import checked

    profile = runtime.state["preservation"]
    require(profile is not None, "preservation_registration_required")
    archive = Path(profile["archive"])
    manifest, _ = archive_view(runtime, archive)
    require(identity(manifest) == profile["binding"], "preservation_archive_changed")
    with pinned_reader() as jar:
        export = jar.parent / "export.ndjson"
        archive_command(jar, ["export", archive], export, jar.parent, 128 * MIB)
        with export.open("rb") as stream:
            header = local.document(stream.readline(8 * MIB))
            require(header["manifest"] == manifest, "preservation_export_scope")
            receipts = []
            for i in range(1, runtime.state["sequence"] + 1):
                entry = checked(runtime.root / "journal" / f"{i:020d}.json")
                if entry["kind"] == "admit":
                    receipts.append(entry["value"]["receipt"])
            return dict(
                binding=profile["binding"],
                heads=header["heads"],
                archived_receipts=reconcile(
                    manifest, receipts, (local.document(line) for line in stream)
                ),
            )
