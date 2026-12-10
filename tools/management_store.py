"""PostgreSQL owner of management jobs, idempotency and administrative audit."""

import re
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import psycopg
from management_progress import checked_progress, completion_progress
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

_SQL = Path(__file__).with_name("management_sql")
_MIGRATIONS = ("001_jobs.sql", "002_job_attempts.sql", "003_progress.sql", "004_observations.sql")
# Database-local advisory keys reserved for management schema changes and execution.
_SCHEMA_LOCK = 0x44425031374D
_WORKER_LOCK = 0x444250313757
_JOB_FIELDS = (
    "sequence, id::text, operation, arguments, state, attempts, result, error, progress, created_at"
)
_AUDIT_FIELDS = "sequence, job_id::text, operation, principal, state, progress, created_at"


class IdempotencyConflict(ValueError):
    """An existing key binds a different logical request."""


class SchemaError(ValueError):
    """An installed management schema is unsupported."""


class OperationError(Exception):
    """A verified terminal outcome safe for publication to the operator."""

    def __init__(self, code: str, progress=None):
        if code not in {
            "candidate_not_imported",
            "reviewed_input_invalid",
            "candidate_precondition_failed",
            "profile_incompatible",
            "mapping_missing",
            "source_missing",
            "candidate_retired",
            "candidate_validation_failed",
            "activation_proposal_missing",
            "activation_proposal_mismatch",
            "activation_precondition_failed",
            "activation_worker_rejected",
            "activation_superseded",
            "replay_request_invalid",
            "replay_preview_changed",
            "replay_selection_invalid",
            "replay_integrity_failed",
            "replay_execution_failed",
        }:
            raise ValueError("unknown_operation_error")
        self.progress = progress
        self.code = code
        super().__init__(code)


class OperationPending(Exception):
    """An observed activation is still waiting for durable worker acknowledgment."""

    def __init__(self, progress):
        self.progress = progress
        super().__init__("operation_pending")


def _public(row):
    return {**row, "created_at": row["created_at"].isoformat()}


def _audit(connection, job, principal):
    connection.execute(
        "INSERT INTO management_audit(job_id, operation, principal, state, progress) "
        "VALUES (%s,%s,%s,%s,%s)",
        (
            job["id"],
            job["operation"],
            principal,
            job["state"],
            Jsonb(job["progress"]) if job["progress"] is not None else None,
        ),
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

    def record_observation(self, observed_at, sample):
        slot = observed_at // 15
        with self._connect() as connection, connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK,))
            connection.execute(
                "INSERT INTO management_archive_observations VALUES (%s,%s,%s) "
                "ON CONFLICT (slot) DO UPDATE SET observed_at=EXCLUDED.observed_at, "
                "sample=EXCLUDED.sample WHERE management_archive_observations.observed_at "
                "<= EXCLUDED.observed_at",
                (slot, observed_at, Jsonb(sample) if sample is not None else None),
            )
            connection.execute(
                "DELETE FROM management_archive_observations WHERE slot <= "
                "(SELECT max(slot) FROM management_archive_observations) - 5760"
            )

    def observations(self, start, end):
        with self._connect() as connection, connection.transaction():
            connection.execute("SET LOCAL statement_timeout = '4s'")
            prior = connection.execute(
                "SELECT observed_at, sample FROM management_archive_observations "
                "WHERE observed_at < %s AND observed_at >= %s ORDER BY slot DESC LIMIT 1",
                (start, end - 86400),
            ).fetchall()
            return (
                prior
                + connection.execute(
                    "SELECT observed_at, sample FROM management_archive_observations "
                    "WHERE slot BETWEEN %s AND %s AND observed_at >= %s AND observed_at < %s "
                    "ORDER BY slot",
                    (start // 15, end // 15, start, end),
                ).fetchall()
            )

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

    def bind_worker_config(self, group: str, digest: str):
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "INSERT INTO management_worker_config(operation_group, digest) VALUES (%s, %s) "
                "ON CONFLICT(operation_group) DO NOTHING",
                (group, digest),
            )
            bound = connection.execute(
                "SELECT digest FROM management_worker_config WHERE operation_group=%s", (group,)
            ).fetchone()
            if bound["digest"] != digest:
                raise SchemaError("worker_config_changed")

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

    def replay_checkpoint(self, job_id: str):
        with self._connect() as connection:
            return connection.execute(
                "SELECT replay_checkpoint FROM management_jobs WHERE id=%s AND operation='replay'",
                (job_id,),
            ).fetchone()["replay_checkpoint"]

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

    def run_next(self, execute, *, with_progress=False, operations=None):
        # On process loss PostgreSQL releases this session's advisory lock. The next
        # worker reuses the durable job ID and validates progress at its actual owner.
        with self._connect() as connection:
            if not connection.execute(
                "SELECT pg_try_advisory_lock(%s) AS acquired", (_WORKER_LOCK,)
            ).fetchone()["acquired"]:
                return None
            supported = list(operations) if operations is not None else None
            with connection.transaction():
                job = connection.execute(
                    "UPDATE management_jobs SET state='running', attempts=attempts+1, "
                    "dispatch_order=nextval('management_dispatch_order') WHERE id=("
                    "SELECT id FROM management_jobs WHERE state IN ('running','queued') "
                    "AND (available_at IS NULL OR available_at <= clock_timestamp()) "
                    "AND (%s::text[] IS NULL OR operation = ANY(%s::text[])) "
                    f"ORDER BY dispatch_order LIMIT 1) RETURNING {_JOB_FIELDS}, "
                    "available_at IS NOT NULL AS is_poll",
                    (supported, supported),
                ).fetchone()
                if job is None:
                    return None
                if not job.pop("is_poll"):
                    _audit(connection, job, "worker")

            def report(snapshot, *, replay_checkpoint=None):
                verified = checked_progress(job, snapshot)
                checkpoint = None
                if replay_checkpoint is not None:
                    if (
                        job["operation"] != "replay"
                        or replay_checkpoint.keys()
                        != {"spec_sha256", "committed_units", "head_sha256"}
                        or replay_checkpoint["committed_units"] != verified["committed_units"]
                        or not re.fullmatch("[0-9a-f]{64}", replay_checkpoint["spec_sha256"])
                        or (
                            not re.fullmatch("[0-9a-f]{64}", replay_checkpoint["head_sha256"])
                            if verified["committed_units"]
                            else replay_checkpoint["head_sha256"] is not None
                        )
                    ):
                        raise ValueError("invalid_replay_checkpoint")
                    checkpoint = Jsonb(replay_checkpoint)
                if verified != job["progress"] or checkpoint is not None:
                    with connection.transaction():
                        connection.execute(
                            "UPDATE management_jobs SET progress=%s, "
                            "replay_checkpoint=COALESCE(%s, replay_checkpoint) WHERE id=%s",
                            (Jsonb(verified), checkpoint, job["id"]),
                        )
                        if verified != job["progress"]:
                            job["progress"] = deepcopy(verified)
                            _audit(connection, job, "worker")

            args = (job["id"], job["operation"], job["arguments"])
            error = None
            try:
                result = execute(*args, report) if with_progress else execute(*args)
            except OperationPending as pending:
                if job["operation"] not in ("activate", "rollback") or (
                    checked_progress(job, pending.progress)["state"] not in ("pending", "partial")
                ):
                    raise ValueError("invalid_pending_operation") from None
                with connection.transaction():
                    report(pending.progress)
                    connection.execute(
                        "UPDATE management_jobs SET available_at=clock_timestamp()+interval "
                        "'1 second', dispatch_order=nextval('management_dispatch_order') WHERE id=%s",
                        (job["id"],),
                    )
                return _public(job)
            except OperationError as failure:
                progress = (
                    checked_progress(job, failure.progress)
                    if failure.progress is not None
                    else job["progress"]
                )
                state, result_value, error = "failed", None, failure.code
            else:
                progress = completion_progress(job, result)
                state, result_value = "succeeded", Jsonb(result)
            with connection.transaction():
                job = connection.execute(
                    "UPDATE management_jobs SET state=%s, result=%s, error=%s, progress=%s, "
                    f"available_at=NULL WHERE id=%s RETURNING {_JOB_FIELDS}",
                    (
                        state,
                        result_value,
                        error,
                        Jsonb(progress) if progress is not None else None,
                        job["id"],
                    ),
                ).fetchone()
                _audit(connection, job, "worker")
                return _public(job)
