"""Digest-bound input and checked resume evidence for managed lifecycle replay."""

import fcntl
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import historical
import lifecycle_replay
from management_archive_read import archive_read
from management_replay import (
    ReplayConfig,
    ReplayProgress,
    classify_failure,
    read_request,
    run_replay,
)
from management_store import OperationError


class ReplayInputTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config = ReplayConfig(
            self.root / "archive",
            self.root / "work",
            self.root / "requests",
            self.root / "reader",
            "a" * 64,
            self.root / "hist",
            self.root / "current",
        )
        self.config.requests.mkdir(mode=0o700)
        self.run_id = str(uuid.uuid4())
        self.request: dict[str, Any] = dict(
            version="lifecycle-replay/1",
            mode="historical",
            worker_id=str(uuid.uuid4()),
            original_run_id=str(uuid.uuid4()),
            units=[
                dict(
                    kind="windows",
                    inputs=[dict(topic="input", offset=0, value_sha256="b" * 64)],
                    outputs=[dict(topic="output", offset=1, value_sha256="c" * 64)],
                )
            ],
        )
        self.data = historical.encoded(self.request)
        digest = historical.sha(self.data)
        self.path = self.config.requests / (digest + ".json")
        self.path.touch(mode=0o600)
        self.path.write_bytes(self.data)
        self.args = dict(mode="historical", request_sha256=digest)
        self.dest = self.config.workspace / "runs" / self.run_id
        self.dest.mkdir(parents=True)
        self.spec = dict(
            version=lifecycle_replay.VERSION,
            run_id=self.run_id,
            mode="historical",
            request=self.request,
            workspace=str(self.config.workspace),
            archive=str(self.config.archive),
            archive_reader_sha256=self.config.reader_sha256,
        )
        historical.metadata(self.dest / "run.json", self.spec)
        self.unit = self.dest / "units/000000"
        self.unit.mkdir(parents=True)
        self.commit(b"unit result\n")

    def commit(self, body):
        self.unit.joinpath("result.json").write_bytes(body)
        for file in self.unit.glob("commit.*"):
            file.unlink()
        historical.metadata(
            self.unit / "commit.json",
            dict(
                index=0,
                run_id=self.run_id,
                spec_sha256=lifecycle_replay.digest(self.spec),
                result_sha256=historical.sha(body),
                result_bytes=len(body),
                previous_sha256=None,
            ),
        )

    def checkpoint(self):
        verified = ReplayProgress(self.config, self.run_id, self.request)
        verified.observe(None)
        self.assertEqual(verified.count, 1)
        return verified.checkpoint()

    def rejects(self, code, saved=None):
        reporter = Mock()
        with self.assertRaises(OperationError) as failure:
            run_replay(self.config, self.run_id, self.args, reporter, saved)
        self.assertEqual(failure.exception.code, code)
        reporter.assert_not_called()

    def test_management_reads_coordinate_on_archive_and_release_on_failure(self):
        self.config.archive.mkdir()
        fd = os.open(self.config.archive, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        with self.assertRaisesRegex(ValueError, "reader failed"), archive_read(self.config.archive):
            with self.assertRaises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raise ValueError("reader failed")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual(list(self.config.archive.iterdir()), [])

    def test_valid_json_replacement_cannot_rebind_digest(self):
        self.path.write_bytes(self.data + b"\n")
        with self.assertRaises(ValueError):
            read_request(self.path, self.args["request_sha256"])

    def test_request_limited_to_private_owner_file_and_mode(self):
        self.path.chmod(0o644)
        self.rejects("replay_request_invalid")
        self.path.chmod(0o600)
        self.args["mode"] = "current"
        self.rejects("replay_request_invalid")

    def test_missing_run_and_truncated_prefix_refused_on_restart(self):
        saved = self.checkpoint()
        shutil.rmtree(self.unit)
        self.rejects("replay_integrity_failed", saved)
        shutil.rmtree(self.dest)
        self.rejects("replay_integrity_failed", saved)

    def test_replacement_even_if_rehashed_cannot_change_saved_chain(self):
        saved = self.checkpoint()
        self.commit(b"other payload\n")
        self.rejects("replay_integrity_failed", saved)

    def test_observed_zero_prefix_still_pins_spec(self):
        saved = self.checkpoint() | dict(committed_units=0, head_sha256=None)
        for p in self.dest.glob("run.*"):
            p.unlink()
        historical.metadata(self.dest / "run.json", self.spec | dict(selection_sha256="f" * 64))
        self.rejects("replay_integrity_failed", saved)

    def test_unchecked_result_and_non_directory_fail_closed(self):
        (self.unit / "result.json").write_text("unverified")
        self.rejects("replay_integrity_failed")
        shutil.rmtree(self.unit.parent)
        self.rejects("replay_integrity_failed")
        self.unit.parent.write_text("wrong kind")
        self.rejects("replay_integrity_failed")

    def test_reject_malformed_run_spec(self):
        for p in self.dest.glob("run.*"):
            p.unlink()
        historical.metadata(self.dest / "run.json", [])
        self.rejects("replay_integrity_failed")

    def test_selection_and_ambiguous_execution_have_distinct_outcomes(self):
        self.assertEqual(
            classify_failure(ValueError("lifecycle_replay_duplicate_output")),
            "replay_selection_invalid",
        )
        self.assertEqual(
            classify_failure(ValueError("historical_helper_failed")), "replay_execution_failed"
        )
        self.assertIsNone(classify_failure(ValueError("unknown_sensitive_diagnostic")))

    def test_preview_prefix_binds_exact_verified_export(self):
        from management_replay import unpack_request

        pin = "1" * 64
        preview = {
            "version": "console-replay/1",
            "request": self.request,
            "archive_prefix_sha256": pin,
        }
        self.assertEqual(unpack_request(historical.encoded(preview)), (self.request, pin))
        from management_replay_bound import require_prefix

        with self.assertRaisesRegex(ValueError, "replay_preview_changed"):
            require_prefix("2" * 64, pin)
        self.assertEqual(unpack_request(self.data), (self.request, None))
        with self.assertRaises(ValueError):
            unpack_request(historical.encoded({**preview, "archive_prefix_sha256": "not-a-digest"}))

    def test_browse_only_commits_anchored_by_management_checkpoint(self):
        from management_replay_results import page

        result = dict(
            version=lifecycle_replay.VERSION,
            run_id=self.run_id,
            mode="historical",
            index=0,
            inputs=self.request["units"][0]["inputs"],
            outputs=[],
            original_outputs=[],
        )
        self.commit(historical.encoded(result))
        store = Mock()
        store.get_job.return_value = dict(
            id=self.run_id, operation="replay", state="running", arguments=self.args, error=None
        )
        store.replay_checkpoint.return_value = None
        self.assertEqual(page(self.config, store, self.run_id)["items"], [])
        store.replay_checkpoint.return_value = self.checkpoint()
        before = page(self.config, store, self.run_id)
        self.assertEqual(
            before["items"][0]["result_sha256"], historical.sha(historical.encoded(result))
        )
        self.assertEqual(before["items"][0]["inputs"], result["inputs"])
        self.assertNotIn(str(self.config.workspace), str(before))
        self.commit(historical.encoded({**result, "index": 1}))
        from management_api import RequestError

        with self.assertRaises(RequestError) as bad:
            page(self.config, store, self.run_id)
        self.assertEqual(bad.exception.code, "replay_integrity_failed")

    def test_only_replay_jobs_can_browse_orphan_workspaces(self):
        from management_api import RequestError
        from management_replay_results import page

        store = Mock()
        for job in [None, {"operation": "activate"}]:
            store.get_job.return_value = job
            with self.assertRaises(RequestError) as err:
                page(self.config, store, self.run_id)
            self.assertEqual(err.exception.status, 404)
        store.replay_checkpoint.assert_not_called()

    def test_missing_result_and_uncertain_request_are_distinct(self):
        from management_api import RequestError
        from management_replay_results import page

        store = Mock()
        store.get_job.return_value = dict(
            id=self.run_id, operation="replay", state="running", arguments=self.args, error=None
        )
        store.replay_checkpoint.return_value = self.checkpoint()
        (self.unit / "result.json").unlink()
        with self.assertRaises(RequestError) as err:
            page(self.config, store, self.run_id)
        self.assertEqual(
            (err.exception.status, err.exception.code), (410, "replay_evidence_unavailable")
        )
        self.path.unlink()
        store.replay_checkpoint.return_value = None
        self.assertEqual(
            page(self.config, store, self.run_id)["evidence_status"], "request_unavailable"
        )

    def test_existing_spec_must_match_preview_and_original_request_digest(self):
        preview = dict(
            version="console-replay/1", request=self.request, archive_prefix_sha256="1" * 64
        )
        data = historical.encoded(preview)
        key = historical.sha(data)
        path = self.config.requests / (key + ".json")
        path.touch(mode=0o600)
        path.write_bytes(data)
        self.args["request_sha256"] = key
        self.rejects("replay_integrity_failed")
