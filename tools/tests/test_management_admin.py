"""Admission and recovery at the P18 boundary."""

import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lifecycle_validation import sha
from management_admin import execute_admin, input_bytes
from management_api import valid_job
from management_store import OperationError
from test_management_operation import imported_store


class AdminBoundaryTests(unittest.TestCase):
    def test_path_and_executor_selection_rejected(self):
        for args in (
            {"plan_sha256": "../candidate"},
            {"plan_sha256": "a" * 64, "path": "/tmp/source"},
            {"plan_sha256": "a" * 64, "executor": "local"},
        ):
            self.assertFalse(valid_job({"operation": "import_candidate", "arguments": args}))

    def test_content_bound_private_input(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        content = b"reviewed"
        ref = sha(content)
        path = root / (ref + ".json")
        path.touch(mode=0o600)
        path.write_bytes(content)
        self.assertEqual(input_bytes(root, ref, len(content)), content)
        with self.assertRaises(OperationError):
            input_bytes(root, ref, len(content) - 1)
        path.write_bytes(b"changed")
        with self.assertRaises(OperationError):
            input_bytes(root, ref, 100)
        path.write_bytes(content)
        path.chmod(0o644)
        with self.assertRaises(OperationError):
            input_bytes(root, ref, 100)
        path.rename(root / "original")
        path.symlink_to(root / "original")
        with self.assertRaises(OperationError):
            input_bytes(root, ref, 100)

    def test_committed_import_retry_reuses_original_lifecycle_record(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        store, target = imported_store(folder)
        inbox = folder / "inbox"
        inbox.mkdir(mode=0o700)
        content = (folder / "candidate" / "plan.json").read_bytes()
        digest = sha(content)
        path = inbox / (digest + ".json")
        path.touch(mode=0o600)
        path.write_bytes(content)
        job = str(uuid.uuid4())

        def run():
            return execute_admin(
                store, inbox, None, job, "import_candidate", {"plan_sha256": digest}
            )

        def interrupt(phase):
            if phase == "after_record_publication":
                raise OSError("interrupted")

        with patch("lifecycle.HOOK", interrupt), self.assertRaises(OSError):
            run()
        self.assertEqual(run()["bundle_sha256"], target)
        self.assertEqual(store.status()["records"], 2)
