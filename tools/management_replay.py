"""Run digest-selected P15b2 replay jobs and observe their isolated output journal."""

import multiprocessing
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from uuid import UUID

import historical as history
import lifecycle
import lifecycle_replay as executor
from management_operation import OperationUnavailable
from management_store import OperationError


@dataclass(frozen=True)
class ReplayConfig:
    archive: Path
    workspace: Path
    requests: Path
    reader: Path
    reader_sha256: str
    historical_jar: Path
    current_jar: Path

    def __post_init__(self):
        roots = (self.archive, self.workspace, self.requests)
        artifacts = (self.reader, self.historical_jar, self.current_jar)
        for path in (*roots, *artifacts):
            if not path.is_absolute() or history.safe(path) != path:
                raise ValueError("invalid_replay_configuration")
        for i, root in enumerate(roots):
            for path in (*roots[i + 1 :], *artifacts):
                lifecycle.disjoint(root, path)
        if not re.fullmatch("[0-9a-f]{64}", self.reader_sha256):
            raise ValueError("invalid_replay_configuration")


def read_request(path, digest):
    directory = history.safe(path.parent).stat()
    if directory.st_uid != os.getuid() or stat.S_IMODE(directory.st_mode) != 0o700:
        raise ValueError("private_request_directory_required")
    fd = os.open(history.safe(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0
            and 0 < info.st_size <= history.MIB
        ):
            raise ValueError("invalid_request_file")
        data = source.read(history.MIB + 1)
    if len(data) > history.MIB or history.sha(data) != digest:
        raise ValueError("request_digest")
    return data


def unpack_request(data):
    """P17 files bind the selection. P19 selections additionally bind the exact archive export."""
    request = lifecycle.document(data)
    prefix = None
    if isinstance(request, dict) and request.get("version") == "console-replay/1":
        if request.keys() != {"version", "archive_prefix_sha256", "request"}:
            raise ValueError("invalid_replay_preview")
        prefix = request["archive_prefix_sha256"]
        if not isinstance(prefix, str) or not re.fullmatch("[a-f0-9]{64}", prefix):
            raise ValueError("invalid_replay_preview")
        request = request["request"]
    executor.validate(request)
    return request, prefix


def classify_failure(error):
    """Map only known executor diagnostics. Unknown and interrupted outcomes are retryable."""
    category = str(error)
    if category == "replay_preview_changed":
        return category
    if category in {"historical_helper_failed", "lifecycle_replay_archive_reader"}:
        return "replay_execution_failed"
    if category in {
        "lifecycle_replay_worker",
        "lifecycle_replay_missing_reference",
        "lifecycle_replay_wire_integrity",
        "lifecycle_replay_source_binding",
        "lifecycle_replay_source_run",
        "lifecycle_replay_duplicate_occurrence",
        "lifecycle_replay_duplicate_output",
        "lifecycle_replay_output_reference",
        "lifecycle_replay_output_binding",
        "lifecycle_replay_mixed_unit_command",
        "lifecycle_replay_membership",
        "lifecycle_replay_current_bundle",
        "lifecycle_replay_current_compatibility",
        "lifecycle_replay_run_identity",
        "lifecycle_replay_run_reuse",
    }:
        return "replay_selection_invalid"
    if category in {
        "lifecycle_replay_committed_prefix",
        "lifecycle_replay_committed_result_conflict",
        "lifecycle_replay_resume_binding",
        "lifecycle_replay_reader_identity",
        "lifecycle_replay_workspace_binding",
        "lifecycle_replay_receipt_binding",
        "lifecycle_replay_output_policy",
        "historical_metadata_integrity",
        "historical_artifact_integrity",
        "historical_artifact_conflict",
        "historical_unexpected_contents",
    } or (
        category.startswith("lifecycle_archive_")
        and category != "lifecycle_archive_validator_unavailable"
    ):
        return "replay_integrity_failed"
    return None


def execute(config, run_id, data, channel):
    # The PG dispatcher can die independently of the executor. The existing
    # workspace lock and same UUID arbitrate a retry against a surviving process.
    try:
        request, prefix = unpack_request(data)
        from management_archive_read import archive_read

        with archive_read(config.archive):
            if prefix is not None:
                from management_replay_bound import replay

                result = replay(config, run_id, request, prefix, history.sha(data))
            else:
                with tempfile.TemporaryDirectory() as folder:
                    request_path = Path(folder).resolve() / "request.json"
                    request_path.touch(mode=0o600)
                    request_path.write_bytes(data)
                    result = executor.replay(
                        config.archive,
                        config.workspace,
                        request_path,
                        run_id,
                        reader=config.reader,
                        reader_sha256=config.reader_sha256,
                        historical_jar=config.historical_jar,
                        current_jar=config.current_jar,
                        resume=(config.workspace / "runs" / run_id).exists(),
                    )
        channel.send((result, None))
    except ValueError as error:
        channel.send((None, classify_failure(error)))
    except Exception:
        channel.send((None, None))
    finally:
        channel.close()


class ReplayProgress:
    """Check the published contiguous commit chain, without copying results into PG."""

    def __init__(self, config, run_id, request, *, prefix=None, request_digest=None):
        self.prefix = prefix
        self.request_digest = request_digest
        self.config = config
        self.run_id = run_id
        self.request = request
        self.dest = config.workspace / "runs" / run_id
        self.total = len(request["schedule"] if request["mode"] == "current" else request["units"])
        self.count = 0
        self.spec_hash = None
        self.previous = None

    def snapshot(self):
        return dict(
            mode=self.request["mode"],
            run_id=self.run_id,
            committed_units=self.count,
            total_units=self.total,
        )

    def checkpoint(self):
        if self.spec_hash is None:
            return None
        return dict(
            spec_sha256=self.spec_hash, committed_units=self.count, head_sha256=self.previous
        )

    def observe(self, saved, *, executing=False):
        if not self.dest.exists():
            if saved is not None or self.spec_hash is not None:
                raise ValueError("missing_replay_run")
            return
        if self.spec_hash is None:
            spec = history.verified(self.dest / "run.json")
            expected = dict(
                version=executor.VERSION,
                run_id=self.run_id,
                mode=self.request["mode"],
                request=self.request,
                workspace=str(self.config.workspace),
                archive=str(self.config.archive),
                archive_reader_sha256=self.config.reader_sha256,
            )
            if self.prefix is not None:
                expected.update(
                    archive_prefix_sha256=self.prefix, preview_sha256=self.request_digest
                )
            if not isinstance(spec, dict) or any(spec.get(k) != v for k, v in expected.items()):
                raise ValueError("replay_spec_binding")
            # Publication is visible immediately after rename, before the publisher
            # finishes syncing its parent. Force that entry before emitting a
            # PostgreSQL recovery checkpoint referring to it.
            history.sync(self.dest.parent)
            self.spec_hash = executor.digest(spec)
            if saved is not None and (
                self.spec_hash != saved["spec_sha256"]
                or (saved["committed_units"] == 0 and saved["head_sha256"] is not None)
            ):
                raise ValueError("replay_spec_changed")
        units = self.dest / "units"
        # Atomic rename publishes each complete result directory. A snapshot can
        # see any contiguous prefix, including zero before the first publication.
        folder = history.safe(units)
        if not folder.is_dir():
            raise ValueError("replay_units_directory")
        if not executing:
            names = sorted(p.name for p in islice(folder.iterdir(), self.total + 1))
            if len(names) > self.total or names != [f"{i:06d}" for i in range(len(names))]:
                raise ValueError("replay_prefix")
            if len(names) < self.count:
                raise ValueError("replay_prefix_truncated")
        cap = (32 if self.request["mode"] == "historical" else 24) * history.MIB
        start = self.count
        for index in range(self.count, self.total):
            target = units / f"{index:06d}"
            if not target.exists():
                break
            commit = history.verified(target / "commit.json")
            body = history.read(target / "result.json", cap)
            if commit != dict(
                index=index,
                run_id=self.run_id,
                spec_sha256=self.spec_hash,
                result_sha256=history.sha(body),
                result_bytes=len(body),
                previous_sha256=self.previous,
            ):
                raise ValueError("replay_result_integrity")
            self.previous = executor.digest(commit)
            self.count += 1
            if (
                saved is not None
                and self.count == saved["committed_units"]
                and self.previous != saved["head_sha256"]
            ):
                raise ValueError("replay_prefix_changed")
        if self.count > start:
            history.sync(folder)
        if saved is not None and self.count < saved["committed_units"]:
            raise ValueError("replay_prefix_truncated")


def run_replay(config: ReplayConfig, job_id, arguments, report_progress, previous_checkpoint=None):
    try:
        digest = arguments["request_sha256"]
        if str(UUID(job_id)) != job_id or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError
        data = read_request(config.requests / (digest + ".json"), digest)
        request, prefix = unpack_request(data)
        if request["mode"] != arguments["mode"]:
            raise ValueError
    except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise OperationError("replay_request_invalid") from None

    progress = ReplayProgress(config, job_id, request, prefix=prefix, request_digest=digest)
    reported: tuple | None = None

    def observe(*, executing=False):
        nonlocal reported
        try:
            progress.observe(previous_checkpoint, executing=executing)
        except (ValueError, KeyError, TypeError, FileNotFoundError, NotADirectoryError):
            raise OperationError("replay_integrity_failed") from None
        marker = (progress.count, progress.spec_hash)
        if reported != marker:
            checkpoint = progress.checkpoint()
            if checkpoint is None:
                report_progress(progress.snapshot())
            else:
                report_progress(progress.snapshot(), replay_checkpoint=checkpoint)
            reported = marker

    observe()
    context = multiprocessing.get_context("spawn")
    received, sending = context.Pipe(duplex=False)
    child = context.Process(target=execute, args=(config, job_id, data, sending))
    with received, sending:
        child.start()
        sending.close()
        try:
            while child.is_alive():
                child.join(timeout=0.5)
                observe(executing=child.is_alive())
            if child.exitcode != 0:
                raise OperationUnavailable("operation_unavailable")
            try:
                receipt, error = received.recv()
            except EOFError:
                raise OperationUnavailable("operation_unavailable") from None
        finally:
            if child.is_alive():
                child.terminate()
                child.join()
            child.close()
    if error is not None:
        raise OperationError(error)
    if receipt is None:
        raise OperationUnavailable("operation_unavailable")
    observe()
    if progress.count != progress.total or receipt != dict(
        status="complete", mode=request["mode"], run_id=job_id, units=progress.total
    ):
        raise OperationError("replay_integrity_failed")
    return receipt
