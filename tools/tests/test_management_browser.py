"""P18 browser acceptance against PostgreSQL, the worker and the retained Java evaluator."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lifecycle_validation as v
import test_lifecycle as fixture_module
from lifecycle import Store
from management_browser_verify import browser
from management_qualification import management_harness
from test_lifecycle import AUTHORITY, FIXTURES, JAR


@unittest.skipUnless(
    os.environ.get("DETECTBRIDGE_BROWSER_REQUIRED"), "requires browser qualification"
)
class AdminBrowserTests(unittest.TestCase):
    def test_operator_workflow(self):
        Fixture = fixture_module.LifecycleTests
        Fixture.setUpClass()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            inbox = root / "inputs"
            inbox.mkdir(mode=0o700)
            store = Store.initialize(root / "store", AUTHORITY, JAR, Fixture.manifest["profile"])

            def install(data):
                key = v.sha(data)
                path = inbox / (key + ".json")
                path.touch(mode=0o600)
                path.write_bytes(data)
                return key

            plan = install(Fixture.plan_bytes)
            missing = install(v.encoded({**Fixture.plan, "mapping_profiles": []}))
            incompatible = json.loads(Fixture.plan_bytes)
            incompatible["mapping_profiles"][0]["version"] = "9.0.0"
            other = install(v.encoded(incompatible))
            suite = (FIXTURES / "cases.json").read_bytes()
            passing = install(suite)
            bad = json.loads(suite)
            bad["cases"][0]["event"] = bad["cases"][1]["event"]
            failing = install(v.encoded(bad))
            with management_harness(store) as h, browser(h) as ui:
                h.worker_command.extend(["--admin-inbox", str(inbox)])

                def run(label, outcome):
                    job = ui("job", label=label)
                    h.dispatch_once()
                    ui("text", text=outcome)
                    return h.get(job)

                self.assertEqual(ui("deniedMutation"), 401)
                self.assertEqual(h.audit(), [])
                self.assertEqual(store.status()["records"], 0)
                ui("press", label="Inspect source")
                ui("alert", text="Enter a 64-character")
                for key, error in [(missing, "mapping missing"), (other, "profile incompatible")]:
                    ui("input", label="Reviewed plan SHA-256", value=key)
                    run("Inspect source", error)
                ui("input", label="Reviewed plan SHA-256", value=plan)
                run("Inspect source", "profile_compatible")
                ui("drop")
                ui("press", label="Import candidate")
                ui("alert", text="Failed to fetch")
                uncertain = h.store.list_jobs()[0]["id"]
                ui("reload")
                ui("login", token=h.token)
                imported = run("Retry outstanding submission", "imported")
                self.assertEqual(imported["id"], uncertain)
                self.assertEqual(
                    sum(j["operation"] == "import_candidate" for j in h.store.list_jobs()), 1
                )
                target = Fixture.manifest["bundle_sha256"]
                self.assertEqual(imported["result"]["bundle_sha256"], target)
                self.assertEqual(
                    (store.root / "bundles" / target / "plan.json").read_bytes(), Fixture.plan_bytes
                )
                run("Validate", "validated")
                ui("input", label="Reviewed sample suite SHA-256", value=failing)
                run("Run samples", "Sample report · Failed")
                run("Stage", "candidate precondition failed")
                ui("input", label="Reviewed sample suite SHA-256", value=passing)
                report = run("Run samples", "Sample report · Passed")["result"]["report"]
                self.assertTrue(all(c["category"] == "ok" for c in report["cases"]))
                self.assertEqual(report["evaluator_sha256"], v.PIN)
                job = run("Stage", "staged")
                self.assertEqual(store.status()["preparation_revision"], 0)
                ui("reload")
                ui("login", token=h.token)
                ui("text", text=job["id"], exact=True)
                ui("text", text="staged", exact=True)
                # Rotate the real credential while the tab still holds its previous bearer.
                import secrets

                from management_qualification import private_file

                credential = Path(
                    h.worker_command[h.worker_command.index("--dsn-file") + 1]
                ).with_name("credential")
                replacement = credential.with_suffix(".new")
                token = secrets.token_hex(32)
                private_file(replacement, token)
                replacement.replace(credential)
                before = len(h.store.list_jobs())
                ui("press", label="Stage")
                ui("alert", text="Credential expired")
                self.assertEqual(len(h.store.list_jobs()), before)
                ui("login", token=token)
                ui("text", text=job["id"], exact=True)
