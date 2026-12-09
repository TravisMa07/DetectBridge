"""Digest-bound input and checked resume evidence for managed lifecycle replay."""

import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import historical
import lifecycle_replay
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
        self.request = dict(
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
