"""Read-only investigation of verified P15b2 archive prefixes and pinned replay previews."""

import base64
import codecs
import fcntl
import hmac
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path

import historical as history
import lifecycle_replay as executor
import yaml
from management_api import RequestError, source_name
from management_archive_read import archive_read
from management_log_fields import normalized_fields, pipeline_diagnostics
from management_replay import read_request
from management_rule_explanation import explain, mapped_fields, rule_source, unavailable

OUTCOMES = {
    "matched",
    "unmatched",
    "quality_skipped",
    "inapplicable",
    "evaluation_error",
    "configuration_blocked",
}
FILTERS = {
    "start",
    "end",
    "source",
    "run",
    "rule",
    "outcome",
    "worker",
    "topic",
    "topic_id",
    "deployment",
    "profile",
    "event",
    "time_basis",
    "offset_start",
    "offset_end",
}
PAGE = {"cursor", "snapshot", "limit"}
SUMMARY = (
    "id",
    "event_id",
    "processing_id",
    "run",
    "worker",
    "source",
    "time",
    "arrival_time",
    "counts",
    "matches",
    "revision",
    "bundle_sha256",
    "availability",
    "unit_id",
    "kind",
    "normalized",
    "log_excerpt",
)
ORIGINAL_PREVIEW = 16384
LIMIT = 16 * history.MIB
TTL = 300


def check(test, status=400, code="invalid_console_query"):
    if not test:
        raise RequestError(status, code)


def bounded(value):
    check(len(history.encoded(value)) <= history.MIB - 8192, 413, "summary_limit")
    return value


def wire_ref(row, cluster):
    return dict(
        topic=row["topic"],
        offset=row["offset"],
        value_sha256=history.sha(base64.b64decode(row["value"], validate=True)),
        partition=row["partition"],
        cluster_id=cluster,
        topic_id=row["topic_id"],
    )


def request_ref(reference):
    return {k: reference[k] for k in ("topic", "offset", "value_sha256")}


def utc_millis(ms):
    if ms < 0:
        return None
    try:
        return datetime.fromtimestamp(ms // 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S") + (
            f".{ms % 1000:03d}Z"
        )
    except (OverflowError, OSError, ValueError):
        return None


def stamp(value):
    """Preserve the source's sub-nanosecond precision for stable ordering."""
    if not value:
        return None
    head, _, fraction = value.removesuffix("Z").partition(".")
    return (int(datetime.fromisoformat(head).replace(tzinfo=UTC).timestamp()), fraction.rstrip("0"))


@dataclass
class Catalog:
    digest: str
    deployment: str
    items: dict
    observed_at: int
    objects: tuple
    heads: dict
    topics: dict
    unresolved_inputs: dict = field(default_factory=dict)
    originals: dict = field(default_factory=dict)
    projection_bytes: int = 0
    explanations: dict = field(default_factory=dict)
    coverage_inputs: list = field(default_factory=list)


def public_member(record_id, evidence, reference):
    member = dict(record_id=record_id, evidence_sha256=evidence["sha256"], reference=reference)
    if "reference" in evidence:
        obj = evidence["reference"]
        member["object_sha256"] = obj["object_sha256"]
        if "byte_range" in obj:
            member["byte_range"] = obj["byte_range"]
    return member


def disposition(env, reference):
    return dict(
        kind=env["kind"],
        id=env["output_id"],
        reference=reference,
        revision=env["revision"],
        command_sha256=env["command_sha256"],
        bundle_sha256=env["bundle_sha256"],
    )


def display_original(data, digest):
    check(history.sha(data) == digest, 409, "original_integrity_failed")
    shown = data[:ORIGINAL_PREVIEW]
    try:
        text = codecs.getincrementaldecoder("utf-8")().decode(shown, final=len(shown) == len(data))
        if any(ord(c) < 32 and c not in "\n\r\t" for c in text):
            raise ValueError
        content, encoding, length = text, "utf-8", len(text.encode())
    except ValueError:
        content, encoding, length = base64.b64encode(shown).decode(), "base64", len(shown)
    return dict(
        content=content,
        encoding=encoding,
        shown_bytes=length,
        byte_length=len(data),
        truncated=length < len(data),
        evidence_sha256=digest,
    )


def original_object(objects, member, cache=None):
    digest = member["object_sha256"]
    check(re.fullmatch("[a-f0-9]{64}", digest), 409, "original_integrity_failed")
    try:
        path = history.safe(objects / digest)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            check(
                stat.S_ISREG(info.st_mode) and info.st_size <= 32 * history.MIB,
                409,
                "original_integrity_failed",
            )
            # The single-entry cache is private to this verified export or serialized reader.
            # Replacements and in-place edits both invalidate the digest proof.
            key = (
                digest,
                info.st_dev,
                info.st_ino,
                info.st_ctime_ns,
                info.st_mtime_ns,
                info.st_size,
            )
            data = cache.get(key) if cache is not None else None
            if data is None:
                data = stream.read(32 * history.MIB + 1)
                check(
                    len(data) == info.st_size and history.sha(data) == digest,
                    409,
                    "original_integrity_failed",
                )
                if cache is not None:
                    cache.clear()
                    cache[key] = data
    except FileNotFoundError:
        raise RequestError(404, "original_unavailable") from None
    except (OSError, ValueError):
        raise RequestError(409, "original_integrity_failed") from None
    if "byte_range" in member:
        start, count = (member["byte_range"][k] for k in ("offset", "length"))
        check(
            0 <= start < len(data) and 0 < count <= len(data) - start,
            409,
            "original_integrity_failed",
        )
        data = data[start : start + count]
    return display_original(data, member["evidence_sha256"])


def project(header, rows, graph, prefix, objects=None):
    manifest = header["manifest"]
    cluster = manifest["common"]["cluster_id"]
    inputs = {w["input_topic"]["name"]: w["worker_id"] for w in manifest["workers"]}
    locations = {(r["topic"], r["offset"]): r for r in rows}
    physical = {key: wire_ref(row, cluster) for key, row in locations.items() if row["value"]}
    originals = {}
    object_cache: dict[tuple, bytes] = {}
    excerpt = {}
    preview_bytes = 0
    coverage_inputs = []
    coverage_bytes = 0
    admissions = defaultdict(list)
    member_locations = defaultdict(list)
    receipts = defaultdict(list)
    dispositions = defaultdict(list)
    represented = set()
    related = defaultdict(list)
    manifests = defaultdict(list)
    for coord, admitted in graph["inputs"].items():
        if "raw" in admitted:
            key = (inputs[coord[0]], admitted["context"]["run_id"], admitted["raw"]["record_id"])
            admissions[key].append(coord)
            raw = admitted["raw"]
            point = (source_name(raw["source"]), key[1], coord[0], locations[coord]["timestamp"])
            coverage_bytes += len(history.encoded(point))
            check(coverage_bytes <= LIMIT, 413, "archive_projection_limit")
            coverage_inputs.append(point)
            evidence = raw["evidence"]
            locator = public_member(raw["record_id"], evidence, physical[coord])
            view = None
            if "inline" in evidence:
                data = (
                    evidence["inline"].encode()
                    if evidence["encoding"] == "utf-8"
                    else base64.b64decode(evidence["inline"], validate=True)
                )
                view = display_original(data, evidence["sha256"])
                preview_bytes += len(history.encoded(view))
                check(preview_bytes <= LIMIT, 413, "archive_projection_limit")
            originals[coord] = (locator, view)
            if objects is not None and "object_sha256" in locator:
                view = original_object(objects, locator, object_cache)
            if view and view["encoding"] == "utf-8":
                excerpt[coord] = view["content"][:240]
            member_locations[
                (
                    *key,
                    source_name(raw["source"]),
                    executor.digest(raw),
                    executor.digest(admitted["context"]),
                    raw["evidence"]["sha256"],
                )
            ].append(coord)
    for coord, env in graph["outputs"].items():
        doc = env["document"]
        if env["kind"] == "receipt":
            ref = doc["input"]
            receipts[(ref["topic"], ref["offset"])].append((doc, env))
            position = (ref["topic"], ref["offset"])
            if ref == physical.get(position):
                dispositions[position].append(
                    (coord, dict(disposition(env, physical[coord]), action=doc["action"]))
                )
        elif env["kind"] == "quarantine":
            ref = doc["input"]
            position = (ref["topic"], ref["offset"])
            if ref == physical.get(position):
                dispositions[position].append(
                    (coord, dict(disposition(env, physical[coord]), code=doc["category"]))
                )
        elif env["kind"] == "preservation":
            diagnostic = doc["diagnostic"]
            member = diagnostic["member"]
            member_key = (
                env["worker_id"],
                doc["run_id"],
                member["record_id"],
                source_name(doc["source"]),
                member["raw_sha256"],
                member["context_sha256"],
                member["evidence_sha256"],
            )
            positions = member_locations.get(member_key, [])
            if (
                len(positions) == 1
                and doc["source"] == diagnostic["source"]
                and doc["run_id"] == diagnostic["run_id"]
            ):
                link = disposition(env, physical[coord])
                link.update(
                    {
                        k: diagnostic[k]
                        for k in ("code", "original_manifest_id", "original_event_id")
                        if k in diagnostic
                    }
                )
                dispositions[positions[0]].append((coord, link))
        elif env["kind"] == "manifest":
            manifests[(env["worker_id"], doc["key"]["run_id"], doc["manifest_id"])].append(coord)
        elif env["kind"] in {"processing", "detection"}:
            related[(env["worker_id"], doc["run_id"], doc["processing_id"])].append(coord)

    policies: dict[str, dict[str, int]] = defaultdict(dict)
    for command in graph["commands"].values():
        bundle = command["proposal"]["bundle_sha256"]
        compat = graph["bundles"][bundle]["manifest"]["compatibility_sha256"]
        policies[compat][bundle] = max(policies[compat].get(bundle, 0), command["revision"])

    rules = {}
    plan_profiles = {}
    for bundle, closure in graph["bundles"].items():
        if "plan" in closure:
            plan = json.loads(closure["plan"])
            plan_digest = history.sha(closure["plan"])
            plan_profiles[bundle, plan_digest] = plan.get("mapping_profiles", [])
            for rule in plan["rules"]:
                title = yaml.safe_load(rule["yaml"]).get("title")
                rules[bundle, plan_digest, rule["id"], rule["revision"]] = dict(
                    title=title[:256] if isinstance(title, str) else None,
                    expression=rule["expression"],
                    evaluator=plan["evaluator"],
                    source_details=rule_source(rule),
                )
    explanations = {}
    explanation_bytes = 0
    retained_sources = set()
    items = {}
    size = preview_bytes + coverage_bytes
    check(size <= LIMIT, 413, "archive_projection_limit")
    for coord, env in graph["outputs"].items():
        if env["kind"] != "tagged":
            continue
        doc = env["document"]
        event = doc["event"]
        meta = event["detectbridge"]
        worker, run = env["worker_id"], meta["run_id"]
        decision = (worker, run, doc["processing_id"])
        reasons = set()
        members: list[dict] = []
        linked_member_indices = []
        member_previews = []
        linked_manifest_output_id = None
        first_excerpt = None
        wire_times = defaultdict(list)
        for member in meta["evidence"]:
            record = member["record_id"]
            eligible = admissions[(worker, run, record)]
            reference = None
            preview = None
            if len(eligible) == 1:
                key = eligible[0]
                value = graph["inputs"][key]
                reference = physical[key]
                same_evidence = value["raw"]["evidence"] == member["evidence"]
                if not same_evidence:
                    reasons.add("evidence_mismatch")
                else:
                    represented.add(key)
                    if first_excerpt is None:
                        first_excerpt = excerpt.get(key)
                if not any(
                    receipt["input"] == reference
                    and receipt["record_id"] == record
                    and receipt["action"] == value["kind"]
                    and envelope["worker_id"] == worker
                    for receipt, envelope in receipts[key]
                ):
                    reasons.add("receipt_unavailable")
                elif same_evidence:
                    linked_member_indices.append(len(members))
                    if key in excerpt:
                        preview = excerpt[key][:96]
                wire_times[key[0]].append((key[1], locations[key]["timestamp"]))
            else:
                reasons.add("ambiguous_input" if eligible else "input_unavailable")
            members.append(public_member(record, member["evidence"], reference))
            member_previews.append(preview)

        output_coords = [coord, *related[decision]]
        kind = {
            "windows-security-4688-xml": "windows",
            "linux-audit-execution-p12a": "audit",
            "openssh-authentication-p12a": "authentication",
        }.get(meta["source_contract"]["id"])
        if kind is None:
            reasons.add("unsupported_source")
        if doc["manifest"]:
            links = manifests[(worker, run, doc["manifest"]["manifest_id"])]
            if len(links) == 1:
                envelope = graph["outputs"][links[0]]
                m = envelope["document"]
                if (
                    m["event_id"] != event["event"]["id"]
                    or envelope["document_sha256"] != doc["manifest"]["sha256"]
                    or [(e["record_id"], e["evidence_sha256"]) for e in members]
                    != [(e["record_id"], e["evidence_sha256"]) for e in m["members"]]
                ):
                    reasons.add("membership_mismatch")
                else:
                    output_coords.extend(links)
                    if envelope["command_sha256"] == env["command_sha256"]:
                        linked_manifest_output_id = envelope["output_id"]
            else:
                reasons.add("manifest_unavailable")
        elif kind == "audit":
            reasons.add("manifest_unavailable")

        matches = {}
        declared_matches = {m["detection_id"]: (m["id"], m["revision"]) for m in doc["matches"]}
        detection_links: dict[str, list[dict | None]] = defaultdict(list)
        diagnostics: dict[str, int] = {}
        outputs = []
        for where in sorted(output_coords):
            out = graph["outputs"][where]
            inner = out["document"]
            ref = physical[where]
            if out["command_sha256"] != env["command_sha256"]:
                reasons.add("policy_mismatch")
                continue
            if (
                out["kind"] in {"processing", "detection"}
                and inner["event_id"] != event["event"]["id"]
            ):
                reasons.add("event_mismatch")
                continue
            if out["kind"] == "detection":
                matches[inner["detection_id"]] = (inner["rule"]["id"], inner["rule"]["revision"])
            if out["kind"] == "processing":
                diagnostics[inner["category"]] = (
                    diagnostics.get(inner["category"], 0) + inner["rule_set"]["count"]
                )
            link = dict(
                kind=out["kind"], id=out["output_id"], inner_key=out["inner_key"], reference=ref
            )
            if out["kind"] == "processing":
                link.update(category=inner["category"], rule_set=inner["rule_set"])
            if out["kind"] == "detection":
                identity = inner["detection_id"]
                agrees = (
                    inner["attribution"] == doc["attribution"]
                    and out["plan_sha256"] == env["plan_sha256"]
                    and out["bundle_sha256"] == env["bundle_sha256"]
                    and out["inner_key"] == identity
                    and declared_matches.get(identity) == matches[identity]
                )
                detection_links[identity].append(link if agrees else None)
            outputs.append(link)
            wire_times[where[0]].append((where[1], locations[where]["timestamp"]))
        if len({o["id"] for o in outputs}) != len(outputs):
            reasons.add("ambiguous_output")
        attested = set()
        if "ambiguous_output" not in reasons:
            for identity, candidates in detection_links.items():
                if len(candidates) == 1 and candidates[0] is not None:
                    candidates[0]["matched_detection_id"] = identity
                    attested.add(identity)
        if matches != declared_matches:
            reasons.add("incomplete_detections")
        if any(
            diagnostics.get(cat, 0) != doc["counts"][cat]
            for cat in ("quality_skipped", "evaluation_error", "configuration_blocked")
        ):
            reasons.add("incomplete_diagnostics")
        unit = dict(
            kind=kind,
            inputs=[request_ref(m["reference"]) for m in members if m["reference"]],
            outputs=[request_ref(o["reference"]) for o in outputs],
        )
        if not reasons:
            try:
                executor.validate(
                    dict(
                        version=executor.VERSION,
                        worker_id=worker,
                        original_run_id=run,
                        units=[unit],
                        mode="historical",
                    )
                )
            except ValueError:
                reasons.add("selection_limit")
        src = meta["source"]
        uid = executor.digest([env["output_id"], physical[coord]])
        arrival = max((v for name in inputs for _, v in wire_times.get(name, [])), default=-1)
        compatible = policies[env["compatibility_sha256"]]
        public_matches = []
        detail_cost = 0
        mapping = mapped_fields(
            plan_profiles.get((env["bundle_sha256"], env["plan_sha256"]), []), doc["attribution"]
        )
        for match in doc["matches"]:
            identity = match["detection_id"]
            rule_key = (env["bundle_sha256"], env["plan_sha256"], match["id"], match["revision"])
            rule = rules.get(rule_key)
            public_matches.append(dict(match, title=rule["title"] if rule else None))
            # Detail-only payloads have separate per-occurrence and per-prefix limits.
            if detail_cost >= 32 * 1024 or explanation_bytes >= history.MIB:
                continue
            proof = explain(
                rule,
                event,
                doc["attribution"]["evaluator"],
                identity in attested,
                mapping,
            )
            cost = len(history.encoded(proof)) + len(uid) + len(identity)
            yaml_bytes = len(history.encoded(proof["rule_yaml"])) if "rule_yaml" in proof else 0
            unique_cost = cost - (yaml_bytes if rule_key in retained_sources else 0)
            if yaml_bytes and (
                detail_cost + cost > 32 * 1024 or explanation_bytes + unique_cost > history.MIB
            ):
                del proof["rule_yaml"]
                proof["rule_yaml_status"] = "size_limit"
                cost -= yaml_bytes
                unique_cost = cost
            if detail_cost + cost <= 32 * 1024 and explanation_bytes + unique_cost <= history.MIB:
                explanations[uid, identity] = proof
                detail_cost += cost
                explanation_bytes += unique_cost
                if "rule_yaml" in proof:
                    retained_sources.add(rule_key)
        row = dict(
            id=uid,
            unit_id=uid,
            event_id=event["event"]["id"],
            processing_id=doc["processing_id"],
            run=run,
            worker=worker,
            source=source_name(src),
            time=event["@timestamp"],
            time_basis=meta["time"]["basis"],
            pipeline_diagnostics=pipeline_diagnostics(meta),
            linked_member_indices=linked_member_indices,
            member_previews=member_previews,
            linked_manifest_output_id=linked_manifest_output_id,
            arrival_time=utc_millis(arrival),
            counts=doc["counts"],
            matches=public_matches,
            normalized=normalized_fields(event),
            log_excerpt=first_excerpt,
            revision=env["revision"],
            bundle_sha256=env["bundle_sha256"],
            command_sha256=env["command_sha256"],
            incarnation=env["origin_incarnation"],
            plan_sha256=env["plan_sha256"],
            versions={
                **meta["processing"],
                "source_contract": meta["source_contract"],
                **{
                    k: doc["attribution"][k]
                    for k in ("evaluator", "compiler", "selector", "enrichment")
                },
            },
            assembly=meta["assembly"],
            kind=kind,
            members=members,
            outputs=outputs,
            availability=sorted(reasons)[0] if reasons else "verified",
            policies=[
                dict(bundle_sha256=b, revision=r)
                for b, r in sorted(compatible.items(), key=lambda p: -p[1])
            ],
        )
        size += len(history.encoded(row))
        check(size <= LIMIT, 413, "archive_projection_limit")
        items[uid] = (row, unit, wire_times)
    unresolved = {}
    for (worker, run, record), coords in admissions.items():
        for coord in coords:
            if coord in represented:
                continue
            raw = graph["inputs"][coord]["raw"]
            ref = physical[coord]
            uid = executor.digest(["retained-input", ref])
            links = dispositions[coord]
            wire_times = defaultdict(list)
            wire_times[coord[0]].append((coord[1], locations[coord]["timestamp"]))
            for where, _ in links:
                wire_times[where[0]].append((where[1], locations[where]["timestamp"]))
            row = dict(
                id=uid,
                unit_id=None,
                event_id=None,
                processing_id=None,
                kind="retained input",
                run=run,
                worker=worker,
                source=source_name(raw["source"]),
                time=None,
                first_observed=raw["first_observed"],
                arrival_time=utc_millis(locations[coord]["timestamp"]),
                counts={},
                matches=[],
                log_excerpt=excerpt.get(coord),
                normalized={},
                outputs=[],
                policies=[],
                members=[public_member(record, raw["evidence"], ref)],
                dispositions=[link for _, link in links],
                availability="ambiguous_input" if len(coords) > 1 else "decision_unavailable",
            )
            size += len(history.encoded(row))
            check(size <= LIMIT, 413, "archive_projection_limit")
            unresolved[uid] = (row, None, wire_times)
    return Catalog(
        prefix,
        manifest["common"]["deployment_id"],
        items,
        int(time.time()),
        tuple((o["kind"], o["sha256"]) for o in manifest["objects"]),
        header["heads"],
        {
            d["name"]: d["id"]
            for d in [
                *(w["input_topic"] for w in manifest["workers"]),
                *manifest["common"]["topics"].values(),
            ]
        },
        unresolved,
        originals,
        size + explanation_bytes,
        explanations,
        coverage_inputs,
    )


def load_catalog(config):
    with tempfile.TemporaryDirectory(prefix="detectbridge-console-") as temp:
        root = Path(temp).resolve()
        reader = history.read(config.reader, 128 * history.MIB)
        check(history.sha(reader) == config.reader_sha256, 503, "reader_identity_failed")
        copied = root / "reader.jar"
        history.write(copied, reader)
        with archive_read(config.archive):
            header, rows, objects, graph = executor.snapshot(root, root, config.archive, copied)
        prefix = history.sha(history.read(root / "export.ndjson", 128 * history.MIB))
        return project(header, rows, graph, prefix, objects)


PREVIEW_DIRECTORY_BYTES = 128 * history.MIB
PREVIEW_DIRECTORY_ENTRIES = 4096


def install_request(directory, body):
    """Publish a verified preview once, including concurrent identical previews."""
    path = history.safe(directory)
    info = path.stat()
    check(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == 0o700,
        503,
        "private_requests_required",
    )
    data = history.encoded(body) + b"\n"
    check(len(data) <= history.MIB, 413, "request_limit")
    digest = history.sha(data)
    target = path / (digest + ".json")
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        # Serialize quota admission across listeners. Identical previews remain usable at the cap.
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RequestError(503, "preview_store_busy") from None
        if not target.exists():
            used = len(data)
            with os.scandir(fd) as entries:
                for n, entry in enumerate(entries, 1):
                    used += entry.stat(follow_symlinks=False).st_size
                    check(
                        n < PREVIEW_DIRECTORY_ENTRIES and used <= PREVIEW_DIRECTORY_BYTES,
                        507,
                        "preview_capacity",
                    )
            check(
                shutil.disk_usage(path).free >= len(data) + 128 * history.MIB,
                507,
                "preview_capacity",
            )
            with tempfile.NamedTemporaryFile(dir=path, prefix=".preview-") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
                try:
                    os.link(file.name, target)
                except FileExistsError:
                    pass
                history.sync(path)
    finally:
        os.close(fd)
    check(read_request(target, digest) == data, 503, "request_integrity_failed")
    return digest


def row_availability(row, failure, original_issue):
    if original_issue is not None:
        digest, reason = original_issue
        if any(member.get("object_sha256") == digest for member in row["members"]):
            return reason
        return "archive_verification_unavailable"
    return failure or row["availability"]


class ArchiveConsole:
    def __init__(self, config):
        self.config = config
        self.lock = threading.Lock()
        self.catalogs = {}
        self.original_lock = threading.Lock()
        self.object_cache = {}
        self.current = None
        self.failure = None
        self.original_issue = None
        self.key = secrets.token_bytes(32)
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        def background():
            while not self.stop.is_set():
                try:
                    self.refresh(retry_reader=True)
                except RequestError:
                    pass
                self.stop.wait(30)

        self.thread = threading.Thread(target=background, name="archive-console", daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=1)

    def refresh(self, *, retry_reader=False):
        try:
            return self._refresh_once()
        except RequestError as error:
            # The pinned reader uses the same nonblocking lock for export, object reads and
            # drain. Its existing executor exposes a generic read failure on contention.
            # Retry one entire verified export, only when no object/integrity fault was found.
            if (
                not retry_reader
                or error.code != "archive_unavailable"
                or str(error.__cause__) != "lifecycle_replay_archive_reader"
                or self.stop.wait(0.35)
            ):
                raise
        return self._refresh_once()

    def _refresh_once(self):
        try:
            value = load_catalog(self.config)
        except Exception as exc:
            with self.lock:
                last = self.catalogs.get(self.current)
            category = "archive_unavailable"
            original_issue = None
            if last:
                for kind, digest in last.objects:
                    try:
                        p = history.safe(self.config.archive / "objects" / digest)
                        if not p.is_file():
                            category = (
                                "original_unavailable"
                                if kind == "original"
                                else "archive_dependency_unavailable"
                            )
                            if kind == "original":
                                original_issue = (digest, category)
                            break
                        if history.sha(history.read(p, 64 * history.MIB)) != digest:
                            category = "archive_integrity_failed"
                            if kind == "original":
                                original_issue = (digest, category)
                            break
                    except (OSError, ValueError):
                        break
            if str(exc).startswith("lifecycle_archive_"):
                category = "archive_integrity_failed"
            with self.lock:
                self.failure = category
                self.original_issue = original_issue
            raise RequestError(503, category) from exc
        with self.lock:
            self.catalogs = {
                k: v for k, v in self.catalogs.items() if value.observed_at - v.observed_at <= TTL
            }
            self.catalogs.pop(value.digest, None)
            # Retain bounded previous prefixes for outstanding cursors.
            while self.catalogs and (
                len(self.catalogs) >= 8
                or sum(c.projection_bytes for c in self.catalogs.values()) + value.projection_bytes
                > 2 * LIMIT
            ):
                self.catalogs.pop(next(iter(self.catalogs)))
            self.catalogs[value.digest] = value
            self.current = value.digest
            self.failure = None
            self.original_issue = None
        return value.digest

    def catalog(self, digest=None):
        with self.lock:
            check(self.current is not None, 503, self.failure or "archive_initializing")
            catalog = self.catalogs.get(digest or self.current)
            check(catalog is not None, 410, "archive_snapshot_expired")
            return catalog, self.failure, self.original_issue

    def _cursor(self, value):
        raw = history.encoded(value)
        mac = hmac.digest(self.key, raw, "sha256")
        return base64.urlsafe_b64encode(mac + raw).decode().rstrip("=")

    def _read_cursor(self, token):
        try:
            check(isinstance(token, str) and 0 < len(token) < 1536)
            data = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
            check(hmac.compare_digest(data[:32], hmac.digest(self.key, data[32:], "sha256")))
            return json.loads(data[32:])
        except (ValueError, TypeError):
            raise RequestError(400, "invalid_cursor") from None

    def _page(self, query, inputs):
        check(
            set(query) <= FILTERS | PAGE
            and all(isinstance(v, str) and v and len(v) <= 1536 for v in query.values())
        )
        check(query.get("profile", "archive") == "archive")
        check(query.get("time_basis", "event") in {"event", "arrival"})
        check("outcome" not in query or query["outcome"] in OUTCOMES)
        for key in ("start", "end", "offset_start", "offset_end", "limit"):
            if key in query:
                check(re.fullmatch(r"(0|[1-9]\d{0,18})", query[key]) and int(query[key]) < 2**63)
        limit = int(query.get("limit", 25))
        check(1 <= limit <= 100)
        filters = {k: v for k, v in query.items() if k in FILTERS}
        binding = executor.digest(["inputs" if inputs else "events", filters, limit])
        until = int(time.time()) + TTL
        pos = 0
        prefix = query.get("snapshot")
        if "cursor" in query:
            cursor = self._read_cursor(query["cursor"])
            check(cursor["binding"] == binding and (not prefix or prefix == cursor["prefix"]))
            check(time.time() < cursor["until"], 410, "cursor_expired")
            prefix, pos, until = cursor["prefix"], cursor["pos"], cursor["until"]
        cat, failed, original_issue = self.catalog(prefix)
        check(
            "deployment" not in query or query["deployment"] == cat.deployment,
            404,
            "deployment_unavailable",
        )
        topic = query.get("topic")
        if "topic_id" in query:
            check(
                topic and cat.topics.get(topic) == query["topic_id"], 409, "topic_identity_changed"
            )
        check(("offset_start" in query) == ("offset_end" in query))
        offsets = None
        if "offset_start" in query:
            offsets = (int(query["offset_start"]), int(query["offset_end"]))
            check(topic and offsets[0] <= offsets[1] and query.get("time_basis") == "arrival")
        arrival = query.get("time_basis") == "arrival"
        check(("start" in query) == ("end" in query))
        start = int(query["start"]) if "start" in query else None
        end = int(query["end"]) if "end" in query else None
        if start is not None and end is not None:
            check(0 < end - start <= 86400)
        found = []
        entries = cat.items.values()
        for row, _, wires in chain(entries, cat.unresolved_inputs.values() if inputs else ()):
            if any(
                query[k] != row[col]
                for k, col in (
                    ("event", "id"),
                    ("run", "run"),
                    ("worker", "worker"),
                    ("source", "source"),
                )
                if k in query
            ):
                continue
            if "rule" in query and not any(m["id"] == query["rule"] for m in row["matches"]):
                continue
            if "outcome" in query and not row["counts"].get(query["outcome"]):
                continue
            if topic and topic not in wires:
                continue
            if offsets and not any(offsets[0] <= o < offsets[1] for o, _ in wires[topic]):
                continue
            clock = stamp(row["arrival_time"] if arrival else row["time"])
            if topic and arrival:
                times = sorted(t for _, t in wires[topic] if t >= 0)
                if start is not None and end is not None and not offsets:
                    times = [t for t in times if start * 1000 <= t < end * 1000]
                    if not times:
                        continue
                clock = stamp(utc_millis(times[-1])) if times else None
            found.append((clock, row))
        known = [clock[0] for clock, _ in found if clock]
        minimum = min(known, default=None)
        maximum = max(known, default=None)
        if maximum is not None and start is None and not inputs and not offsets:
            end = maximum + 1
            start = end - 86400
        if start is not None and end is not None and not offsets:
            found = [(c, r) for c, r in found if c and start <= c[0] < end]
        found.sort(key=lambda item: item[1]["id"])
        if not inputs:
            found.sort(key=lambda item: item[0] or (-(2**63), ""), reverse=True)
        result: list[dict] = []
        size = 0
        for _, row in found[pos : pos + limit]:
            item = dict(row) if inputs else {k: row[k] for k in SUMMARY if k in row}
            item.pop("pipeline_diagnostics", None)
            item.pop("member_previews", None)
            if failed:
                item["availability"] = row_availability(row, failed, original_issue)
                item["log_excerpt"] = None
            length = len(history.encoded(item))
            if size + length > history.MIB - 16384:
                check(result, 413, "summary_limit")
                break
            size += length
            result.append(item)
        index = pos + len(result)
        next_token = (
            self._cursor(dict(binding=binding, prefix=cat.digest, until=until, pos=index))
            if index < len(found)
            else None
        )
        coverage = dict(
            status=failed or "verified",
            observed_at=cat.observed_at,
            start=minimum,
            end=maximum + 1 if maximum is not None else None,
            window_start=start,
            window_end=end,
            archive_head=cat.heads.get(topic),
            decisions=sum(row["processing_id"] is not None for _, row in found),
        )
        return bounded(
            dict(snapshot=cat.digest, items=result, next_cursor=next_token, coverage=coverage)
        )

    def events(self, query):
        return self._page(query, False)

    def inputs(self, query):
        return self._page(query, True)

    def detail(self, uid, query):
        check(
            set(query) <= {"snapshot", "profile"} and query.get("profile", "archive") == "archive"
        )
        check("snapshot" in query)
        cat, failure, original_issue = self.catalog(query["snapshot"])
        entry = cat.items.get(uid) or cat.unresolved_inputs.get(uid)
        check(entry is not None, 404, "event_unavailable")
        row = entry[0]
        detail = dict(
            row,
            matches=[],
            snapshot=cat.digest,
            observed_at=cat.observed_at,
            availability=row_availability(row, failure, original_issue),
            log_excerpt=None if failure else row.get("log_excerpt"),
        )
        if failure:
            detail.pop("member_previews", None)
        # Preserve every existing match identity even when the full condition set exceeds
        # the response ceiling. Reserve space for a single explicit overflow indicator.
        room = history.MIB - 8192 - len(history.encoded(dict(detail, matches=row["matches"]))) - 32
        for match in row["matches"]:
            proof = cat.explanations.get((uid, match["detection_id"]))
            if failure:
                proof = unavailable("Archive verification is unavailable.")
            if proof is None:
                proof = unavailable("The original condition exceeds the archive display limit.")
            added = len(history.encoded({"explanation": proof}))
            if added > room and "rule_yaml" in proof:
                proof = {k: v for k, v in proof.items() if k != "rule_yaml"}
                proof["rule_yaml_status"] = "size_limit"
                added = len(history.encoded({"explanation": proof}))
            if added <= room:
                detail["matches"].append(dict(match, explanation=proof))
                room -= added
            else:
                detail["matches"].append(match)
                detail["explanations_limited"] = True
        return bounded(detail)

    def original(self, uid, query):
        check(
            set(query) == {"snapshot", "member"}
            and re.fullmatch("[a-f0-9]{64}", query["snapshot"])
            and re.fullmatch("0|[1-9][0-9]{0,5}", query["member"])
        )
        cat, failure, issue = self.catalog(query["snapshot"])
        entry = cat.items.get(uid) or cat.unresolved_inputs.get(uid)
        check(entry is not None, 404, "original_unavailable")
        index = int(query["member"])
        members = entry[0]["members"]
        check(index < len(members), 404, "original_unavailable")
        member = members[index]
        ref = member["reference"]
        check(ref, 404, "original_unavailable")
        captured = cat.originals.get((ref["topic"], ref["offset"]))
        check(captured and captured[0] == member, 409, "original_integrity_failed")
        if "object_sha256" in member:
            try:
                with self.original_lock:
                    view = original_object(
                        self.config.archive / "objects", member, self.object_cache
                    )
            except RequestError as error:
                category = (
                    "original_unavailable" if error.status == 404 else "archive_integrity_failed"
                )
                with self.lock:
                    self.failure = category
                    self.original_issue = (member["object_sha256"], category)
                raise
            if failure and (issue is None or member["object_sha256"] == issue[0]):
                raise RequestError(409, "original_integrity_failed")

        else:
            check(not failure, 409, "original_integrity_failed")
            view = captured[1]
        check(view is not None, 404, "original_unavailable")
        return dict(view, record_id=member["record_id"])

    def preview(self, body):
        check(isinstance(body, dict))
        mode = body.get("mode")
        check(mode in ("historical", "current"))
        fields = {"snapshot", "units", "mode"}
        check(
            body.keys() == (fields | {"bundle_sha256", "schedule"} if mode == "current" else fields)
        )
        check(isinstance(body["snapshot"], str))
        cat, failure, _ = self.catalog(body["snapshot"])
        check(not failure, 503, failure or "archive_unavailable")
        ids = body["units"]
        check(
            isinstance(ids, list)
            and 1 <= len(ids) <= 128
            and all(isinstance(i, str) for i in ids)
            and len(set(ids)) == len(ids)
        )
        check(all(i in cat.items for i in ids), 409, "selection_unavailable")
        rows = [cat.items[i][0] for i in ids]
        first = rows[0]
        check(
            all(
                r["availability"] == "verified"
                and (r["worker"], r["run"]) == (first["worker"], first["run"])
                for r in rows
            ),
            409,
            "selection_unavailable",
        )
        units = [cat.items[i][1] for i in ids]
        request = dict(
            version=executor.VERSION,
            worker_id=first["worker"],
            original_run_id=first["run"],
            units=units,
            mode=mode,
        )
        if mode == "current":
            bundle = body["bundle_sha256"]
            check(
                all(any(p["bundle_sha256"] == bundle for p in r["policies"]) for r in rows),
                409,
                "policy_unavailable",
            )
            check(isinstance(body["schedule"], list) and 2 <= len(body["schedule"]) <= 512)
            schedule = []
            for step in body["schedule"]:
                check(isinstance(step, dict) and "action" in step)
                source = None
                if step["action"] == "input":
                    check(
                        step.keys() == {"action", "at_ms", "unit", "member"} and step["unit"] in ids
                    )
                    members = cat.items[step["unit"]][1]["inputs"]
                    check(type(step["member"]) is int and 0 <= step["member"] < len(members))
                    source = members[step["member"]]
                else:
                    check(step.keys() == {"action", "at_ms"} and step["action"] in ("tick", "end"))
                schedule.append(dict(action=step["action"], at_ms=step["at_ms"], input=source))
            request.update(bundle_sha256=bundle, schedule=schedule)
        try:
            executor.validate(request)
        except (TypeError, ValueError, KeyError):
            raise RequestError(400, "invalid_replay_selection") from None
        wrapper = dict(
            version="console-replay/1", archive_prefix_sha256=cat.digest, request=request
        )
        with self.lock:
            check(cat.digest == self.current and not self.failure, 409, "archive_snapshot_changed")
        digest = install_request(self.config.requests, wrapper)
        return dict(
            mode=mode,
            request_sha256=digest,
            archive_prefix_sha256=cat.digest,
            units=len(units),
            input_count=sum(len(u["inputs"]) for u in units),
            output_count=sum(len(u["outputs"]) for u in units),
            worker=first["worker"],
            run=first["run"],
            bundle_sha256=request.get("bundle_sha256"),
            schedule_steps=len(request.get("schedule", [])),
            original_commands=sorted({r["command_sha256"] for r in rows}),
        )
