"""Isolated PostgreSQL schema and real loopback API for native management qualification."""

import contextlib
import dataclasses
import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

import psycopg
from management_api import make_server, secret
from management_reviewed import ReviewedInputs
from management_store import Store
from psycopg import sql
from psycopg.conninfo import make_conninfo


class ManagementHarness:
    def __init__(self, store, port, token, command):
        self.store = store
        self.port = port
        self.token = token
        self.worker_command = command

    def request(self, method, path, body=None, *, key=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Authorization": "Bearer " + self.token}
        if key is not None:
            headers.update({"Idempotency-Key": key, "Content-Type": "application/json"})
        try:
            connection.request(
                method, path, json.dumps(body) if body is not None else None, headers
            )
            response = connection.getresponse()
            data = json.load(response)
            if response.status not in (200, 202):
                raise ValueError("qualification_http_failure")
            return data
        finally:
            connection.close()

    def submit(self, operation, args, key=None):
        return self.request(
            "POST",
            "/v1/jobs",
            {"operation": operation, "arguments": args},
            key=key or str(uuid.uuid4()),
        )

    def get(self, job_id):
        return self.request("GET", "/v1/jobs/" + job_id)

    def audit(self):
        return self.request("GET", "/v1/audit?limit=100")["items"]

    def dispatch_once(self):
        subprocess.run(self.worker_command, check=True, timeout=900)


def private_file(path, value):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as handle:
        handle.write(value)


@contextlib.contextmanager
def management_harness(
    candidate, *, runtime_root=None, replay_config=None, reviewed_catalog=None, archive=None
):
    admin = secret(os.environ["DETECTBRIDGE_TEST_PG_DSN_FILE"])
    schema = sql.Identifier("management_verify_" + uuid.uuid4().hex)
    with psycopg.connect(admin, autocommit=True) as conn, contextlib.ExitStack() as stack:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        stack.callback(conn.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
        dsn = make_conninfo(admin, options="-csearch_path=" + schema.as_string(conn))
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        token = secrets.token_hex(32)
        private_file(directory / "credential", token)
        private_file(directory / "database", dsn)
        store = Store(dsn)
        store.migrate()
        command = [
            sys.executable,
            str(Path(__file__).with_name("management_api.py")),
            "--dsn-file",
            str(directory / "database"),
            "worker",
            "--once",
            "--root",
            str(candidate.root),
            "--authority",
            candidate.authority,
            "--evaluator-jar",
            str(candidate.jar),
        ]
        if runtime_root is not None:
            command += ["--runtime-root", str(runtime_root)]
        if replay_config is not None:
            private_file(
                directory / "replay.json",
                json.dumps(dataclasses.asdict(replay_config), default=str),
            )
            command += ["--replay-config", str(directory / "replay.json")]
        reviewed = ReviewedInputs(reviewed_catalog) if reviewed_catalog is not None else None
        with make_server(
            store,
            directory / "credential",
            0,
            reviewed=reviewed,
            archive=archive,
            replay_config=replay_config,
        ) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                yield ManagementHarness(store, server.server_port, token, command)
            finally:
                server.shutdown()
                thread.join()
