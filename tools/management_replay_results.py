"""Bounded public receipts from isolated replay result files."""

import json
import time

import historical
import lifecycle_replay as executor
from management_api import RequestError, identifier
from management_replay import read_request, unpack_request


def output_summary(entry):
    kind, body = entry["kind"], entry["value"]
    keys = {
        "tagged": "processing_id",
        "detection": "detection_id",
        "processing": "diagnostic_id",
        "manifest": "manifest_id",
    }
    result = dict(kind=kind, id=body[keys[kind]])
    if kind == "tagged":
        result.update(event_id=body["event"]["event"]["id"], counts=body["counts"])
    else:
        result["event_id"] = body["event_id"]
    if kind == "detection":
        result.update(rule_id=body["rule"]["id"], rule_revision=body["rule"]["revision"])
    return result


def result_item(body, request, index, run_id, digest):
    unit = json.loads(body)
    if (unit["mode"], unit["run_id"], unit["index"]) != (request["mode"], run_id, index):
        raise ValueError("result_identity")
    result = dict(
        index=index, result_sha256=digest, outputs=[output_summary(o) for o in unit["outputs"]]
    )
    if request["mode"] == "current":
        if (
            unit["step"] != request["schedule"][index]
            or unit["bundle_sha256"] != request["bundle_sha256"]
        ):
            raise ValueError("result_policy")
        step = unit["step"]
        result.update(
            step=step, inputs=[step["input"]] if step["input"] else [], original_outputs=[]
        )
    else:
        if unit["inputs"] != request["units"][index]["inputs"]:
            raise ValueError("result_inputs")
        fields = ("output_id", "revision", "command_sha256", "bundle_sha256", "reference")
        result.update(
            inputs=unit["inputs"],
            original_outputs=[
                {key: original[key] for key in fields} for original in unit["original_outputs"]
            ],
        )
    return result


def page(config, store, run_id, offset=0, limit=25):
    if not identifier(run_id):
        raise RequestError(404, "replay_not_found")
    if (
        type(offset) is not int
        or not 0 <= offset <= 512
        or type(limit) is not int
        or not 1 <= limit <= 100
    ):
        raise RequestError(400, "invalid_page")
    job = store.get_job(run_id)
    if not job or job["operation"] != "replay":
        raise RequestError(404, "replay_not_found")
    if config is None:
        raise RequestError(503, "replay_reader_unavailable")
    checkpoint = store.replay_checkpoint(run_id)
    digest = job["arguments"]["request_sha256"]
    mode = job["arguments"]["mode"]
    result = dict(
        run_id=run_id,
        mode=mode,
        state=job["state"],
        error=job["error"],
        request_sha256=digest,
        original_run_id=None,
        worker_id=None,
        bundle_sha256=None,
        archive_prefix_sha256=None,
        committed_units=0,
        total_units=None,
        items=[],
        next_offset=None,
    )
    try:
        if checkpoint is None:
            if job["state"] == "succeeded":
                raise ValueError("missing_checkpoint")
            try:
                request, prefix = unpack_request(
                    read_request(config.requests / (digest + ".json"), digest)
                )
            except FileNotFoundError:
                return dict(**result, evidence_status="request_unavailable")
            if request["mode"] != mode:
                raise ValueError("request_mode")
            result.update(archive_prefix_sha256=prefix, evidence_status="awaiting_commits")
        else:
            dest = config.workspace / "runs" / run_id
            if not historical.safe(dest / "run.json").exists():
                raise RequestError(410, "replay_evidence_unavailable")
            spec = historical.verified(dest / "run.json")
            if (
                executor.digest(spec) != checkpoint["spec_sha256"]
                or spec["mode"] != mode
                or spec["run_id"] != run_id
                or spec["archive"] != str(config.archive)
                or spec["workspace"] != str(config.workspace)
                or spec["archive_reader_sha256"] != config.reader_sha256
                or ("preview_sha256" in spec and spec["preview_sha256"] != digest)
            ):
                raise ValueError("spec_binding")
            request = spec["request"]
            executor.validate(request)
            if request["mode"] != mode:
                raise ValueError("spec_mode")
            result.update(
                archive_prefix_sha256=spec.get("archive_prefix_sha256"), evidence_status="verified"
            )
        total = len(request["units"] if mode == "historical" else request["schedule"])
        result.update(
            original_run_id=request["original_run_id"],
            worker_id=request["worker_id"],
            total_units=total,
            bundle_sha256=request.get("bundle_sha256"),
        )
        if checkpoint is None:
            return result
        count = checkpoint["committed_units"]
        if not 0 <= count <= total or (job["state"] == "succeeded" and count != total):
            raise ValueError("prefix_length")
        result["committed_units"] = count
        # Walk the small manifests backwards from the database's durable head. Read large
        # result bodies only for the requested page, after checking their commit identities.
        expected = checkpoint["head_sha256"]
        commits = []
        deadline = time.monotonic() + 4
        for index in reversed(range(count)):
            if time.monotonic() >= deadline:
                raise RequestError(503, "replay_read_timeout")
            folder = dest / "units" / f"{index:06d}"
            if not historical.safe(folder / "commit.json").exists():
                raise RequestError(410, "replay_evidence_unavailable")
            commit = historical.verified(folder / "commit.json", 4096)
            if (
                executor.digest(commit) != expected
                or commit["spec_sha256"] != checkpoint["spec_sha256"]
                or commit["run_id"] != run_id
                or commit["index"] != index
            ):
                raise ValueError("commit_binding")
            expected = commit["previous_sha256"]
            if offset <= index < offset + limit:
                commits.append((index, folder, commit))
        if expected is not None:
            raise ValueError("prefix_head")
        size = len(historical.encoded(result))
        for index, folder, commit in reversed(commits):
            if time.monotonic() >= deadline:
                raise RequestError(503, "replay_read_timeout")
            cap = (32 if mode == "historical" else 24) * historical.MIB
            if not historical.safe(folder / "result.json").exists():
                raise RequestError(410, "replay_evidence_unavailable")
            body = historical.read(folder / "result.json", cap)
            if (
                len(body) != commit["result_bytes"]
                or historical.sha(body) != commit["result_sha256"]
            ):
                raise ValueError("result_binding")
            item = result_item(body, request, index, run_id, commit["result_sha256"])
            size += len(json.dumps(item).encode()) + 32
            if size >= historical.MIB - 1024:
                if not result["items"]:
                    raise RequestError(413, "result_summary_limit")
                break
            result["items"].append(item)
        next_offset = offset + len(result["items"])
        if next_offset < count:
            result["next_offset"] = next_offset
        return result
    except RequestError:
        raise
    except FileNotFoundError:
        raise RequestError(410, "replay_evidence_unavailable") from None
    except (ValueError, KeyError, TypeError, IndexError, RecursionError):
        raise RequestError(409, "replay_integrity_failed") from None
