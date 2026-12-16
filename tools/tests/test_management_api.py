"""Real loopback requests against PostgreSQL and the pinned lifecycle validator."""

import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock

import psycopg
from psycopg.conninfo import make_conninfo

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import management_api


class LoopbackCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.token = secrets.token_hex(32)
        self.credential = self.folder / "credential"
        self.credential.touch(mode=0o600)
        self.credential.write_text(self.token)

    def start(self, store, **readers):
        self.server = management_api.make_server(store, self.credential, 0, **readers)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, json.load(response)
        finally:
            conn.close()


class HttpBoundary(LoopbackCase):
    def test_capacity_requires_authentication_and_has_no_controls(self):
        self.start(Mock())
        path = "/v1/console/capacity"
        auth = {"Authorization": "Bearer " + self.token}
        self.assertEqual(self.request("GET", path)[0], 401)
        self.assertEqual(self.request("POST", path, headers=auth)[0], 404)
        self.assertEqual(self.request("GET", path + "?path=private", headers=auth)[0], 404)
        self.assertEqual(self.request("GET", path, headers=auth)[0], 200)

    def test_missing_credential_rejected_before_access(self):
        store = Mock()
        self.start(store)
        self.assertEqual(self.request("POST", "/v1/jobs")[0], 401)
        self.assertEqual(store.mock_calls, [])

    def test_invalid_pages_leave_store_untouched(self):
        store = Mock()
        self.start(store)
        for query in ("limit=", "unknown=", "before=0", "limit=101", "limit=1&limit=2"):
            with self.subTest(query=query):
                self.assertEqual(
                    self.request(
                        "GET",
                        "/v1/jobs?" + query,
                        headers={"Authorization": "Bearer " + self.token},
                    )[0],
                    400,
                )
        self.assertEqual(store.mock_calls, [])

    def test_rotation_and_invalid_secret_fail_closed(self):
        store = Mock()
        store.list_jobs.return_value = []
        self.start(store)
        headers = {"Authorization": "Bearer " + self.token}
        self.assertEqual(self.request("GET", "/v1/jobs", headers=headers)[0], 200)
        self.credential.write_text(secrets.token_hex(32))
        self.assertEqual(self.request("GET", "/v1/jobs", headers=headers)[0], 401)
        self.credential.chmod(0o644)
        self.assertEqual(self.request("GET", "/v1/jobs", headers=headers)[0], 503)
        self.assertEqual(store.list_jobs.call_count, 1)


@unittest.skipUnless(os.getenv("DETECTBRIDGE_TEST_PG_DSN_FILE"), "requires isolated PostgreSQL")
class OperationWorkflow(LoopbackCase):
    def test_validation_through_operator_entry_points(self):
        from management_store import Store
        from test_management_operation import imported_store

        admin = Path(os.environ["DETECTBRIDGE_TEST_PG_DSN_FILE"]).read_text().strip()
        schema = "http_" + uuid.uuid4().hex
        conn = psycopg.connect(admin, autocommit=True)
        self.addCleanup(conn.close)
        conn.execute("CREATE SCHEMA " + schema)  # type: ignore[arg-type]
        self.addCleanup(conn.execute, "DROP SCHEMA " + schema + " CASCADE")
        dsn = make_conninfo(admin, options="-csearch_path=" + schema)
        dsn_file = self.folder / "database"
        dsn_file.touch(mode=0o600)
        dsn_file.write_text(dsn)
        database = Store(dsn)
        database.migrate()
        candidate, digest = imported_store(self.folder)
        self.start(database)
        request = json.dumps(
            {"operation": "validate_candidate", "arguments": {"bundle_sha256": digest}}
        )
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + self.token,
            "Idempotency-Key": str(uuid.uuid4()),
        }

        def submit(data=request, **changes):
            return self.request("POST", "/v1/jobs", data, headers | changes)

        self.assertEqual(submit(Authorization="Bearer invalid")[0], 401)
        self.assertEqual(submit(Origin="https://example.invalid")[0], 403)
        self.assertEqual(submit(data=request.replace("arguments", "private_input"))[0], 400)
        self.assertEqual(database.list_audit(), [])
        self.assertEqual(database.list_jobs(), [])
        sequence = candidate.status()["records"]
        status, job = submit()
        self.assertEqual((status, job["state"]), (202, "queued"))
        self.assertEqual(submit()[1]["id"], job["id"])
        self.assertEqual(submit(request.replace(digest, "0" * 64))[0], 409)
        self.assertEqual(candidate.status()["records"], sequence)
        # Terminate the dispatching process after P15 publishes the record. PostgreSQL
        # has already committed "running", but has no terminal transition.
        crash = """
import os, sys
from pathlib import Path
import lifecycle
from management_operation import validate_candidate
from management_store import Store
candidate = lifecycle.Store(sys.argv[2], sys.argv[3], sys.argv[4])
def interrupt(phase):
    if phase == "after_record_publication":
        os._exit(71)
lifecycle.HOOK = interrupt
database = Store(Path(sys.argv[1]).read_text())
database.bind_candidate_store(candidate.status()["store_id"])
database.run_next(
    lambda job, op, args: validate_candidate(candidate, job, args["bundle_sha256"])
)
"""
        stopped = subprocess.run(
            [
                sys.executable,
                "-c",
                crash,
                dsn_file,
                candidate.root,
                candidate.authority,
                candidate.jar,
            ],
            cwd=TOOLS,
            timeout=90,
        )
        self.assertEqual(stopped.returncode, 71)
        self.assertEqual(database.get_job(job["id"])["state"], "running")
        self.assertEqual(candidate.status()["records"], sequence + 1)
        worker = [
            sys.executable,
            TOOLS / "management_api.py",
            "--dsn-file",
            dsn_file,
            "worker",
            "--once",
            "--root",
            candidate.root,
            "--authority",
            candidate.authority,
            "--evaluator-jar",
            candidate.jar,
        ]
        subprocess.run(worker, check=True, timeout=90)
        status, final = self.request("GET", "/v1/jobs/" + job["id"], headers=headers)
        self.assertEqual(
            (status, final["state"], final["result"]["state"]), (200, "succeeded", "validated")
        )
        self.assertEqual(candidate.status()["records"], sequence + 1)
        self.assertEqual(final["attempts"], 2)
        status, audit = self.request("GET", "/v1/audit?limit=2", headers=headers)
        self.assertEqual([r["state"] for r in audit["items"]], ["succeeded", "running"])
        cursor = audit["items"][-1]["sequence"]
        _, rest = self.request("GET", f"/v1/audit?before={cursor}", headers=headers)
        self.assertEqual([r["state"] for r in rest["items"]], ["running", "queued"])
        status, missing = submit(
            request.replace(digest, "0" * 64), **{"Idempotency-Key": str(uuid.uuid4())}
        )
        self.assertEqual(status, 202)
        subprocess.run(worker, check=True, timeout=90)
        _, failed = self.request("GET", "/v1/jobs/" + missing["id"], headers=headers)
        self.assertEqual((failed["state"], failed["error"]), ("failed", "candidate_not_imported"))
        self.assertEqual(candidate.status()["records"], sequence + 1)
