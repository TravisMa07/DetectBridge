"""The stack and its two authoritative runtime qualifications must stay selectable."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from classify_changes import needs_activation, needs_management


class ManagementGateTests(unittest.TestCase):
    def test_component_paths_select_runtime_gates(self):
        for path in (
            "packages/admin-ui/src.tsx",
            "package-lock.json",
            "tools/management_progress.py",
            "tools/management_sql/003_progress.sql",
            "tools/tests/test_management_store.py",
            "tools/management_test_postgres.sh",
            "deploy/management/requirements.txt",
        ):
            with self.subTest(path=path):
                self.assertTrue(needs_management([path]))
                self.assertTrue(needs_activation([path]))

    def test_required_runtime_jobs_exercise_real_management_paths(self):
        workflow = json.loads((ROOT / ".github/workflows/hygiene.yml").read_text())
        self.assertIn("feat/p17-management-api", workflow["on"]["pull_request"]["branches"])
        self.assertIn("feat/p19-operator-console", workflow["on"]["pull_request"]["branches"])
        jobs = workflow["jobs"]
        for name, command, summary in (
            (
                "activation-verification",
                "lifecycle_runtime_verify.py --management-activation",
                ".cache/management-activation-qualification/summary.json",
            ),
            (
                "lifecycle-archive-verification",
                "management_replay_verify.py",
                ".cache/management-replay-qualification/latest.json",
            ),
        ):
            self.assertIn(name, jobs["required-checks"]["needs"])
            steps = jobs[name]["steps"]
            native = next(s for s in steps if s.get("id") == "management-qualification")
            self.assertIn("management_test_postgres.sh", native["run"])
            self.assertTrue(native["run"].endswith(command))
            upload = next(s for s in steps if s.get("with", {}).get("path") == summary)
            self.assertEqual(upload["with"]["if-no-files-found"], "error")
        for name in ("activation-verification", "lifecycle-verification"):
            steps = jobs[name]["steps"]
            browser = next(
                s for s in steps if s.get("env", {}).get("DETECTBRIDGE_BROWSER_REQUIRED") == "1"
            )
            self.assertIn("management_test_postgres.sh", browser["run"])
            self.assertTrue(
                any(
                    "playwright/cli.js install" in s.get("run", "")
                    for s in steps[: steps.index(browser)]
                )
            )
        commands = [s.get("run", "") for s in jobs["lifecycle-archive-verification"]["steps"]]
        positions = [
            next(i for i, cmd in enumerate(commands) if cmd.endswith(tool))
            for tool in (
                "lifecycle_archive_verify.py",
                "management_replay_verify.py",
                "lifecycle_preservation_verify.py",
            )
        ]
        self.assertEqual(positions, sorted(positions))
