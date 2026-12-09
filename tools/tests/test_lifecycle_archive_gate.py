import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import classify_changes as classifier
from check_gate import CONDITIONAL


class LifecycleArchiveGateTest(unittest.TestCase):
    def test_profile_selects_consumers(self):
        for path in (
            "tools/lifecycle_archive_graph.py",
            "tools/lifecycle_replay.py",
            "packages/lifecycle-archive/build.gradle.kts",
        ):
            for check in (
                classifier.needs_integration,
                classifier.needs_activation,
                classifier.needs_archive,
                classifier.needs_historical,
                classifier.needs_current,
                classifier.needs_maintenance,
            ):
                with self.subTest(path=path, consumer=check.__name__):
                    self.assertTrue(check([path]))

    def test_preservation_changes_execute_real_required_workflow(self):
        for path in (
            "tools/lifecycle_preservation.py",
            "tools/lifecycle_preservation_verify.py",
            "tools/tests/test_lifecycle_preservation.py",
        ):
            self.assertTrue(classifier.needs_activation([path]))
        workflow = Path(__file__).resolve().parents[2] / ".github/workflows/hygiene.yml"
        jobs = json.loads(workflow.read_bytes())["jobs"]
        self.assertIn("lifecycle-archive-verification", jobs["required-checks"]["needs"])
        steps = jobs["lifecycle-archive-verification"]["steps"]
        self.assertIn(
            "uv run --locked python tools/lifecycle_preservation_verify.py",
            [s.get("run") for s in steps],
        )

    def test_native_job_required(self):
        self.assertEqual(CONDITIONAL.get("lifecycle-archive-verification"), "lifecycle_archive")
