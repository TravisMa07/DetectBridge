"""Check P17 results against the immutable P15 candidate and journal."""

import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_contracts import load_json
from detection_compile import compile_rules
from lifecycle import Store
from lifecycle_validation import bundle, encoded, sha
from management_operation import OperationUnavailable, validate_candidate
from management_store import OperationError

ROOT = Path(__file__).resolve().parents[2]
JAR = ROOT / "packages/integration-job/build/libs/integration-job.jar"


def imported_store(folder: Path, *, forged=False, malformed=False) -> tuple[Store, str]:
    """Import the original P10 synthetic candidate and its reviewed provenance."""
    if not JAR.is_file() and os.environ.get("DETECTBRIDGE_LIFECYCLE_REQUIRED") != "1":
        raise unittest.SkipTest("build the pinned lifecycle evaluator to exercise validation")
    fixtures = ROOT / "contracts/detection/v2/fixtures"
    plan = compile_rules(
        [ROOT / "contracts/detection/v1/fixtures/rules/process.yml"],
        [load_json(ROOT / "contracts/v1/examples/windows-security-4688.source.json")],
        mappings=[load_json(fixtures / "windows-security-4688.mapping.json")],
        provenance=load_json(fixtures / "candidates.json"),
    )
    if forged:
        plan["rules"][0]["expression"]["op"] = "or"
    if malformed:
        plan["rules"] = 0
    if forged or malformed:
        del plan["bundle_sha256"]
        plan["bundle_sha256"] = sha(encoded(plan))
    plan_bytes = encoded(plan)
    manifest = bundle(plan_bytes)
    manifest_bytes = encoded(manifest)
    candidate = folder / "candidate"
    candidate.mkdir()
    (candidate / "manifest.json").write_bytes(manifest_bytes)
    (candidate / "plan.json").write_bytes(plan_bytes)
    store = Store.initialize(folder / "store", str(uuid.uuid4()), JAR, manifest["profile"])
    target = manifest["bundle_sha256"]
    store.execute(
        dict(
            version="1.0.0",
            authority_id=store.authority,
            request_id=str(uuid.uuid4()),
            operation="import",
            bundle_sha256=target,
            arguments=dict(manifest_sha256=sha(manifest_bytes), plan_sha256=sha(plan_bytes)),
        ),
        bundle_directory=candidate,
    )
    return store, target


class ValidationOperationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(folder).resolve()
        self.job_id = str(uuid.uuid4())

    def test_uncertain_post_publication_repeats_one_actual_validation(self):
        store, target = imported_store(self.folder)

        def interrupted(phase):
            if phase == "after_record_publication":
                raise OSError("private-administrator-path")

        with patch("lifecycle.HOOK", interrupted), self.assertRaises(OperationUnavailable) as error:
            validate_candidate(store, self.job_id, target)
        self.assertEqual(str(error.exception), "operation_unavailable")
        reopened = Store(store.root, store.authority, store.jar)
        self.assertEqual(
            validate_candidate(reopened, self.job_id, target),
            dict(version="1.0.0", operation="validate", bundle_sha256=target, state="validated"),
        )
        status = reopened.status()
        self.assertEqual(status["records"], 2)
        self.assertEqual(status["preparation_revision"], 0)
        self.assertEqual(
            status["bundles"][target],
            dict(
                imported=True,
                validated=True,
                tested=False,
                staged=False,
                retired=False,
                prepared=False,
            ),
        )

    def test_self_hashed_forged_expression_fails_real_recompilation(self):
        store, target = imported_store(self.folder, forged=True)
        with self.assertRaises(OperationError) as error:
            validate_candidate(store, self.job_id, target)
        self.assertEqual(error.exception.code, "candidate_validation_failed")
        status = store.status()
        self.assertFalse(status["bundles"][target]["validated"])
        self.assertEqual(status["records"], 1)

    def test_non_array_rule_list_is_a_terminal_failure(self):
        store, target = imported_store(self.folder, malformed=True)
        with self.assertRaises(OperationError) as error:
            validate_candidate(store, self.job_id, target)
        self.assertEqual(error.exception.code, "candidate_validation_failed")
        self.assertEqual(store.status()["records"], 1)

    def test_absent_candidate_leaves_journal_unchanged(self):
        store, _ = imported_store(self.folder)
        with self.assertRaises(OperationError) as error:
            validate_candidate(store, self.job_id, "0" * 64)
        self.assertEqual(error.exception.code, "candidate_not_imported")
        self.assertEqual(store.status()["records"], 1)
