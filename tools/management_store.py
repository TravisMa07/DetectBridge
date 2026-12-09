"""PostgreSQL owner of management jobs, idempotency and administrative audit."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

_SQL = Path(__file__).with_name("management_sql")
_MIGRATIONS = ("001_jobs.sql", "002_job_attempts.sql")
# Database-local advisory keys reserved for management schema changes and execution.
_SCHEMA_LOCK = 0x44425031374D
_WORKER_LOCK = 0x444250313757
_JOB_FIELDS = "sequence, id::text, operation, arguments, state, attempts, result, error, created_at"
_AUDIT_FIELDS = "sequence, job_id::text, operation, principal, state, created_at"


class IdempotencyConflict(ValueError):
    """An existing key binds a different logical request."""


class SchemaError(ValueError):
    """An installed management schema is unsupported."""


class OperationError(Exception):
    """A verified terminal outcome safe for publication to the operator."""

    def __init__(self, code: str):
        if code not in {
            "candidate_not_imported",
            "candidate_retired",
            "candidate_validation_failed",
        }:
            raise ValueError("unknown_operation_error")
        self.code = code
        super().__init__(code)


def _public(row):
    return {**row, "created_at": row["created_at"].isoformat()}


def _audit(connection, job, principal):
    connection.execute(
        "INSERT INTO management_audit(job_id, operation, principal, state) VALUES (%s,%s,%s,%s)",
        (job["id"], job["operation"], principal, job["state"]),
    )


class Store:
    def __init__(self, dsn: str):
        self._dsn = dsn

    def _connect(self):
        return psycopg.connect(self._dsn, row_factory=dict_row, autocommit=True)

    def migrate(self):
        with self._connect() as connection, connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK,))
            has_schema = connection.execute(
                "SELECT to_regclass('management_schema') IS NOT NULL AS present"
            ).fetchone()["present"]
            version = 0
            if has_schema:
                row = connection.execute(
                    "SELECT version FROM management_schema WHERE singleton"
                ).fetchone()
                if row is None or not 1 <= row["version"] <= len(_MIGRATIONS):
                    raise SchemaError("unsupported_schema")
                version = row["version"]
            for filename in _MIGRATIONS[version:]:
                connection.execute((_SQL / filename).read_text(encoding="utf-8"))

    def bind_candidate_store(self, store_id: str):
        """Refuse to replay a durable job against a different lifecycle journal."""
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "INSERT INTO management_candidate_store(store_id) VALUES (%s) "
                "ON CONFLICT(singleton) DO NOTHING",
                (store_id,),
            )
            bound = connection.execute(
                "SELECT store_id::text FROM management_candidate_store WHERE singleton"
            ).fetchone()
            if bound["store_id"] != store_id:
                raise SchemaError("candidate_store_changed")

    def submit(self, operation: str, arguments: dict, key: str):
        with self._connect() as connection, connection.transaction():
            job = connection.execute(
                f"INSERT INTO management_jobs(id, idempotency_key, operation, arguments) "
                f"VALUES (%s,%s,%s,%s) ON CONFLICT(idempotency_key) DO NOTHING "
                f"RETURNING {_JOB_FIELDS}",
                (uuid4(), key, operation, Jsonb(arguments)),
            ).fetchone()
            if job is not None:
                _audit(connection, job, "admin")
                return _public(job), True
            job = connection.execute(
                f"SELECT {_JOB_FIELDS} FROM management_jobs WHERE idempotency_key=%s", (key,)
            ).fetchone()
            if job["operation"] != operation or job["arguments"] != arguments:
                raise IdempotencyConflict("idempotency_conflict")
            return _public(job), False

    def get_job(self, job_id: str):
        with self._connect() as connection:
            job = connection.execute(
                f"SELECT {_JOB_FIELDS} FROM management_jobs WHERE id=%s", (job_id,)
            ).fetchone()
            return _public(job) if job else None

    def _list(self, table, fields, limit, before):
        if not 1 <= limit <= 100:
            raise ValueError("invalid_limit")
        params = [limit]
        predicate = sql.SQL("")
        if before is not None:
            predicate = sql.SQL("WHERE sequence < %s")
            params.insert(0, before)
        statement = sql.SQL("SELECT {} FROM {} {} ORDER BY sequence DESC LIMIT %s").format(
            sql.SQL(fields), sql.Identifier(table), predicate
        )
        with self._connect() as connection:
            return [_public(row) for row in connection.execute(statement, params).fetchall()]

    def list_jobs(self, limit=25, before=None):
        return self._list("management_jobs", _JOB_FIELDS, limit, before)

    def list_audit(self, limit=25, before=None):
        return self._list("management_audit", _AUDIT_FIELDS, limit, before)

    def run_next(self, execute: Callable[[str, str, dict], dict[str, Any]]):
        # Closing this dedicated session releases its execution lock, including on interruption.
        with self._connect() as connection:
            if not connection.execute(
                "SELECT pg_try_advisory_lock(%s) AS acquired", (_WORKER_LOCK,)
            ).fetchone()["acquired"]:
                return None
            with connection.transaction():
                job = connection.execute(
                    "UPDATE management_jobs SET state='running', attempts=attempts+1 WHERE id=("
                    "SELECT id FROM management_jobs WHERE state IN ('running','queued') "
                    f"ORDER BY sequence LIMIT 1) RETURNING {_JOB_FIELDS}"
                ).fetchone()
                if job is None:
                    return None
                _audit(connection, job, "worker")
            error: str | None = None
            try:
                result = Jsonb(execute(job["id"], job["operation"], job["arguments"]))
            except OperationError as failure:
                state, result_value, error = "failed", None, failure.code
            else:
                state, result_value, error = "succeeded", result, None
            with connection.transaction():
                job = connection.execute(
                    "UPDATE management_jobs SET state=%s, result=%s, error=%s WHERE id=%s "
                    f"RETURNING {_JOB_FIELDS}",
                    (state, result_value, error, job["id"]),
                ).fetchone()
                _audit(connection, job, "worker")
                return _public(job)
