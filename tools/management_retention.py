"""Witness P13 input occurrences in one registered P14c2 archive and retain scoped observations."""

import argparse
import base64
import bisect
import fcntl
import json
import os
import re
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import historical as history
from archive_maintenance import verify_managed
from contract_identity import record_id
from management_api import identifier, source_name

INPUT = "detectbridge.integration.input.v1"
VERSION = "managed-occurrence-observations/1"
MAX_TRACKED = 128
PUBLIC = (
    "cluster_id",
    "topic_id",
    "topic",
    "partition",
    "offset",
    "value_sha256",
    "state",
    "observed_at",
    "retirement_sequence",
    "retained_floor",
    "segment_sha256",
    "retired_by_sequence",
    "retirement_id",
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def private(path, directory=False):
    path = history.safe(path)
    info = path.stat()
    require(
        info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600)
        and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)),
        "private_retention_store_required",
    )
    return path


def valid_occurrence(row):
    if not isinstance(row, dict) or set(row) != set(PUBLIC) | {
        "source",
        "run",
        "record_id",
        "evidence_sha256",
    }:
        return False
    if not all(
        type(row[k]) is int and 0 <= row[k] < 2**63
        for k in ("observed_at", "retirement_sequence", "retained_floor", "offset", "partition")
    ):
        return False
    if not all(
        isinstance(row[k], str) and 0 < len(row[k]) <= 1024
        for k in (
            "source",
            "cluster_id",
            "topic_id",
            "record_id",
            "value_sha256",
            "evidence_sha256",
        )
    ):
        return False
    return (
        row["topic"] == INPUT
        and row["partition"] == 0
        and identifier(row["run"])
        and re.fullmatch("sha256:[a-f0-9]{64}", row["record_id"])
        and all(
            re.fullmatch("[a-f0-9]{64}", row[k])
            for k in ("value_sha256", "evidence_sha256", "segment_sha256")
        )
        and row["state"] in ("retired", "retained")
        and ((row["state"] == "retired") == (row["offset"] < row["retained_floor"]))
        and (
            (row["retired_by_sequence"] is None and row["retirement_id"] is None)
            if row["state"] == "retained"
            else type(row["retired_by_sequence"]) is int
            and 0 < row["retired_by_sequence"] <= row["retirement_sequence"]
            and isinstance(row["retirement_id"], str)
            and re.fullmatch("sha256:[a-f0-9]{64}", row["retirement_id"])
        )
    )


class RetentionReceipts:
    def __init__(self, directory):
        self.directory = private(directory, True)
        self.path = self.directory / "observations.json"

    def load(self):
        value = history.document(private(self.path), history.MIB)
        body = value["body"]
        records = body["occurrences"]
        binding = body["binding"]
        require(
            set(value) == {"body", "sha256"}
            and set(body) == {"version", "binding", "occurrences"}
            and isinstance(binding, dict)
            and set(binding) == {"managed_id", "archive_binding_sha256"}
            and identifier(binding["managed_id"])
            and isinstance(binding["archive_binding_sha256"], str)
            and re.fullmatch("[a-f0-9]{64}", binding["archive_binding_sha256"])
            and isinstance(records, list)
            and len(records) <= MAX_TRACKED
            and all(valid_occurrence(r) for r in records)
            and len({r["offset"] for r in records}) == len(records)
            and body["version"] == VERSION
            and value["sha256"] == history.sha(history.encoded(body)),
            "retention_snapshot_invalid",
        )
        return body

    def enrich(self, row):
        """Return only physical witnesses matching every identity in a projected member."""
        try:
            data = self.load()
        except (KeyError, ValueError, TypeError, OSError, RecursionError):
            return {
                **row,
                "retention_status": "unavailable",
                "retention_checked_at": int(time.time()),
            }
        lookup: dict[tuple, list[dict[str, Any]]] = {}
        for occurrence in data["occurrences"]:
            key = tuple(
                occurrence[k]
                for k in (
                    "cluster_id",
                    "topic",
                    "topic_id",
                    "run",
                    "record_id",
                    "evidence_sha256",
                    "source",
                )
            )
            lookup.setdefault(key, []).append(
                {
                    **{k: occurrence[k] for k in PUBLIC},
                    **{k: data["binding"][k] for k in ("managed_id", "archive_binding_sha256")},
                }
            )
        members = []
        for member in row["members"]:
            loc = member.get("evidence_source") or {}
            key = (
                loc.get("cluster_id"),
                loc.get("topic"),
                loc.get("topic_id"),
                row["run"],
                member["record_id"],
                member["evidence_sha256"],
                row["source"],
            )
            members.append({**member, "retention_occurrences": lookup.get(key, [])})
        return {**row, "members": members}


def native(reader, *args):
    java = history.ROOT / ".cache/jdk/bin/java"
    res = subprocess.run(
        [
            str(java) if java.is_file() else "java",
            "-Xmx320m",
            "-cp",
            str(reader),
            "io.detectbridge.archive.ManagedMain",
            *map(str, args),
        ],
        capture_output=True,
        timeout=45,
        check=False,
    )
    require(len(res.stdout) <= 65536, "retention_reader_response_limit")
    detail = json.loads(res.stdout)
    if res.returncode == 0 and detail.get("status") == "ok":
        return detail["result"]
    if (
        args[0] == "wire"
        and res.returncode == 1
        and detail.get("status") == "blocked"
        and detail.get("category") == "archive_retired"
    ):
        return None
    raise ValueError("managed_retention_read_failed")


def witness(wire, topic, cluster, offset, reader, archive, temp):
    require(
        wire["topic"] == INPUT
        and wire["topic_id"] == topic["id"]
        and wire["partition"] == 0
        and wire["offset"] == offset
        and wire["category"] == "source",
        "invalid_source_occurrence",
    )
    body = base64.b64decode(wire["value"], validate=True)
    require(len(body) <= 2 * history.MIB, "source_size")
    source = json.loads(body)
    require(source["kind"] in ("record", "windows_record"), "invalid_source_kind")
    raw, context = source["raw"], source["context"]
    require(raw["record_id"] == record_id(raw["source"], raw["cursor"]), "source_identity_mismatch")
    ev = raw["evidence"]
    if "inline" in ev and "reference" not in ev:
        require(ev["encoding"] in ("utf-8", "base64"), "invalid_evidence_encoding")
        data = (
            ev["inline"].encode("utf-8")
            if ev["encoding"] == "utf-8"
            else base64.b64decode(ev["inline"], validate=True)
        )
    else:
        require("inline" not in ev, "ambiguous_evidence")
        ref = ev["reference"]
        obj = temp / "original"
        native(reader, "object", archive, ref["object_sha256"], obj)
        data = history.read(obj, 32 * history.MIB)
        require(history.sha(data) == ref["object_sha256"], "source_object_integrity")
        if "byte_range" in ref:
            start, n = ref["byte_range"]["offset"], ref["byte_range"]["length"]
            require(
                type(start) is int and type(n) is int and 0 <= start < start + n <= len(data),
                "source_range",
            )
            data = data[start : start + n]
    require(history.sha(data) == ev["sha256"], "original_evidence_integrity")
    return dict(
        cluster_id=cluster,
        topic=INPUT,
        topic_id=topic["id"],
        partition=0,
        offset=offset,
        value_sha256=history.sha(body),
        run=context["run_id"],
        record_id=raw["record_id"],
        evidence_sha256=ev["sha256"],
        source=source_name(raw["source"]),
    )


def retirement_proofs(archive, records, floor, sequence, binding):
    """Require the exact witnessed segment in an authenticated, committed retirement plan."""
    journals: set[int] = set()
    wanted = set()
    for offset, row in records.items():
        if offset >= floor:
            continue
        wanted.add(row["segment_sha256"])
        old = row["retired_by_sequence"]
        if old is None:
            require(0 < sequence - row["retirement_sequence"] <= 256, "retirement_proof_scan_limit")
            journals.update(range(row["retirement_sequence"] + 1, sequence + 1))
        else:
            journals.add(old)
    require(len(journals) <= 256, "retirement_proof_scan_limit")
    proofs = {}
    for number in sorted(journals):
        folder = archive / "maintenance/retirements" / f"{number:020d}"
        entry = history.verified(folder / "retirement.json")
        # Managed plans contain boolean graph flags. The journal authenticates the
        # canonical plan digest; historical replay's integer-only metadata profile differs.
        plan = history.document(folder / "plan.json")
        require(
            entry["managed_id"] == plan["managed_id"] == binding["managed_id"]
            and plan["archive_binding_sha256"] == binding["archive_binding_sha256"]
            and entry["sequence"] == number
            and entry["plan_sha256"] == history.sha(history.encoded(plan)),
            "retirement_receipt_binding",
        )
        for candidate in plan.get("candidates", []):
            digest = candidate["segment_sha256"]
            if candidate["topic"] == INPUT and digest in wanted:
                require(digest not in proofs, "ambiguous_retirement")
                proofs[digest] = (number, entry["id"])
    require(proofs.keys() == wanted, "tracked_segment_not_retired")
    return proofs


def collect(directory, archive, reader, reader_sha256, offsets):
    tracker = RetentionReceipts(directory)
    archive, reader = history.safe(archive), history.safe(reader)
    require(
        archive != tracker.directory
        and archive not in tracker.directory.parents
        and tracker.directory not in archive.parents,
        "retention_root_overlap",
    )
    lock = os.open(tracker.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        saved = tracker.load() if tracker.path.exists() else None
        with tempfile.TemporaryDirectory(dir=tracker.directory) as tmp:
            temp = Path(tmp)
            jar = temp / "managed.jar"
            history.write(jar, history.read(reader, 128 * history.MIB))
            require(
                history.sha(history.read(jar, 128 * history.MIB)) == reader_sha256,
                "untrusted_managed_reader",
            )
            registration = history.verified(archive / "maintenance/registration.json")
            require(
                registration["destination"] == str(archive)
                and registration["implementation_sha256"] == verify_managed(jar),
                "managed_archive_binding",
            )
            binding = dict(
                managed_id=registration["managed_id"],
                archive_binding_sha256=registration["archive_binding_sha256"],
            )
            require(saved is None or saved["binding"] == binding, "managed_instance_changed")
            original = history.verified(archive / "archive.json")
            require(
                history.sha(history.encoded(original)) == binding["archive_binding_sha256"],
                "archive_identity",
            )
            (topic,) = [t for t in original["topics"] if t["name"] == INPUT and t["partition"] == 0]
            known = {r["offset"]: r for r in saved["occurrences"]} if saved else {}
            targets = sorted(set(offsets) | set(known))
            require(
                len(targets) <= MAX_TRACKED
                and all(type(i) is int and 0 <= i < 2**63 for i in targets),
                "retention_tracking_limit",
            )
            # The managed reader acquires its native shared lease independently for each read.
            # Sample the verified head again before publishing to detect any intervening retirement.
            start = native(jar, "inspect", archive)
            floor = start["retained_floor"][INPUT]
            seq = start["retirement_sequence"]
            require(
                start["active_group"] == registration["group"]
                and start["binding_sha256"] == binding["archive_binding_sha256"]
                and all(
                    seq >= r["retirement_sequence"] and floor >= r["retained_floor"]
                    for r in known.values()
                ),
                "retirement_head_changed",
            )
            proofs = retirement_proofs(archive, known, floor, seq, binding)
            partition = history.safe(archive / "segments" / topic["id"] / "0")
            starts = []
            for child in partition.iterdir():
                if child.name.isascii() and child.name.isdecimal() and len(child.name) < 20:
                    starts.append(int(child.name))
                    require(len(starts) <= 131072, "segment_inventory_limit")
            starts.sort()
            rows = []
            for offset in targets:
                with tempfile.TemporaryDirectory(dir=temp) as stage:
                    location = Path(stage) / "wire.json"
                    received = native(jar, "wire", archive, INPUT, offset, location)
                    if received is None:
                        require(
                            offset in known and offset < floor and seq > 0,
                            "retirement_without_witness",
                        )
                        record, state = known[offset], "retired"
                        sequence, retirement_id = proofs[record["segment_sha256"]]
                        require(
                            record["retirement_id"] in (None, retirement_id),
                            "retirement_receipt_changed",
                        )
                    else:
                        require(
                            offset >= floor and received.get("category") == "source",
                            "source_not_retained",
                        )
                        record = witness(
                            history.document(location, 8 * history.MIB),
                            topic,
                            original["cluster"],
                            offset,
                            jar,
                            archive,
                            Path(stage),
                        )
                        position = bisect.bisect_right(starts, offset) - 1
                        require(position >= 0, "source_segment_missing")
                        segment = history.verified(
                            partition / str(starts[position]) / "segment.json"
                        )
                        require(
                            segment["topic_id"] == topic["id"]
                            and segment["partition"] == 0
                            and segment["first"] == starts[position] <= offset < segment["next"]
                            and segment["binding_sha256"] == binding["archive_binding_sha256"],
                            "source_segment_binding",
                        )
                        record["segment_sha256"] = history.sha(history.encoded(segment))
                        sequence, retirement_id = None, None
                        if offset in known:
                            require(
                                all(record[k] == known[offset][k] for k in record),
                                "physical_source_changed",
                            )
                        state = "retained"
                    rows.append(
                        dict(
                            record,
                            state=state,
                            observed_at=int(time.time()),
                            retirement_sequence=seq,
                            retained_floor=floor,
                            retired_by_sequence=sequence,
                            retirement_id=retirement_id,
                        )
                    )
            end = native(jar, "inspect", archive)
            require(
                (
                    end["active_group"],
                    end["binding_sha256"],
                    end["retained_floor"][INPUT],
                    end["retirement_sequence"],
                )
                == (registration["group"], binding["archive_binding_sha256"], floor, seq),
                "retirement_head_changed",
            )
            require(all(valid_occurrence(r) for r in rows), "invalid_occurrence")
            body = dict(version=VERSION, binding=binding, occurrences=rows)
            data = (
                history.encoded(dict(body=body, sha256=history.sha(history.encoded(body)))) + b"\n"
            )
            require(len(data) <= history.MIB, "retention_snapshot_limit")
            published = temp / "observations.json"
            history.write(published, data)
            os.replace(published, tracker.path)
            history.sync(tracker.directory)
        return len(rows)
    finally:
        os.close(lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--reader", type=Path, required=True)
    parser.add_argument("--reader-sha256", required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--offset", type=int, action="append", default=[])
    args = parser.parse_args()
    count = collect(args.receipts, args.archive, args.reader, args.reader_sha256, args.offset)
    print(json.dumps(dict(tracked=count)))


if __name__ == "__main__":
    main()
