"""Real PostgreSQL qualification for management identities, audit and recovery."""

import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from management_store import (
    IdempotencyConflict,
    OperationError,
    OperationPending,
    SchemaError,
    Store,
)

DSN_FILE = os.getenv("DETECTBRIDGE_TEST_PG_DSN_FILE")
ARGUMENTS = {"bundle_sha256": "a" * 64}
OPERATION = "validate_candidate"
SQL = Path(__file__).resolve().parents[1] / "management_sql"


@unittest.skipUnless(DSN_FILE, "requires a dedicated PostgreSQL test database")
class ManagementStoreTests(unittest.TestCase):
    def setUp(self):
        self.admin = Path(str(DSN_FILE)).read_text().strip()
        self.schema = "p17_" + uuid4().hex
        with psycopg.connect(self.admin) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.addCleanup(self.drop_schema)
        self.dsn = make_conninfo(self.admin, options=f"-c search_path={self.schema}")
        self.store = Store(self.dsn)

    def drop_schema(self):
        with psycopg.connect(self.admin) as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema))
            )

    def submit(self, key=None):
        return self.store.submit(OPERATION, ARGUMENTS, key or str(uuid4()))

    def test_existing_v1_job_and_audit_survive_upgrade(self):
        job_id = str(uuid4())
        key = str(uuid4())
        with psycopg.connect(self.dsn) as connection:
            connection.execute((SQL / "001_jobs.sql").read_text())
            connection.execute(
                "INSERT INTO management_jobs(id, idempotency_key, operation, arguments) "
                "VALUES (%s, %s, 'validate_candidate', %s)",
                (job_id, key, psycopg.types.json.Jsonb(ARGUMENTS)),
            )
            connection.execute(
                "INSERT INTO management_audit(job_id, operation, principal, state) "
                "VALUES (%s, 'validate_candidate', 'admin', 'queued')",
                (job_id,),
            )
        self.store.migrate()
        self.store.migrate()
        upgraded, created = self.submit(key)
        self.assertFalse(created)
        self.assertEqual((upgraded["id"], upgraded["attempts"]), (job_id, 0))
        self.assertEqual([row["job_id"] for row in self.store.list_audit()], [job_id])
        result = self.store.run_next(lambda *_: {"state": "validated"})
        self.assertEqual(
            (result["id"], result["state"], result["attempts"]), (job_id, "succeeded", 1)
        )

    def test_failed_upgrade_rolls_back_ddl_and_version(self):
        with psycopg.connect(self.dsn) as connection:
            connection.execute((SQL / "001_jobs.sql").read_text())
            connection.execute("CREATE TABLE management_unfinished(sentinel integer)")
        with self.assertRaises(psycopg.errors.DuplicateTable):
            self.store.migrate()
        with psycopg.connect(self.dsn) as connection:
            self.assertEqual(
                connection.execute("SELECT version FROM management_schema").fetchone(), (1,)
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() "
                    "AND table_name='management_jobs' AND column_name='attempts'"
                ).fetchone()
            )
            connection.execute("DROP TABLE management_unfinished")
        self.store.migrate()
        self.assertEqual(self.submit()[0]["attempts"], 0)

    def test_observation_slots_and_retention(self):
        self.store.migrate()
        self.store.record_observation(100, {"sample": "first"})
        self.store.record_observation(104, {"sample": "latest"})
        self.store.record_observation(101, None)
        self.assertEqual(
            self.store.observations(90, 105), [{"observed_at": 104, "sample": {"sample": "latest"}}]
        )
        self.store.record_observation(86505, None)
        self.assertEqual(self.store.observations(90, 106), [])
        self.assertEqual(
            self.store.observations(86505, 86506), [{"observed_at": 86505, "sample": None}]
        )

    def test_concurrent_fresh_migrations(self):
        barrier = Barrier(3)

        def migrate(_):
            barrier.wait(timeout=10)
            self.store.migrate()

        with ThreadPoolExecutor(max_workers=3) as executor:
            list(executor.map(migrate, range(3)))
        self.assertEqual(self.submit()[0]["state"], "queued")

    def test_worker_restarts_require_same_lifecycle_journal(self):
        self.store.migrate()
        original = str(uuid4())
        self.store.bind_candidate_store(original)
        Store(self.dsn).bind_candidate_store(original)
        with self.assertRaisesRegex(SchemaError, "candidate_store_changed"):
            Store(self.dsn).bind_candidate_store(str(uuid4()))
        self.store.bind_candidate_store(original)

    def test_v2_upgrade_preserves_running_job_and_candidate_binding(self):
        store_id, job_id, key = (str(uuid4()) for _ in range(3))
        with psycopg.connect(self.dsn) as connection:
            for name in ("001_jobs.sql", "002_job_attempts.sql"):
                connection.execute((SQL / name).read_text())
            connection.execute(
                "INSERT INTO management_candidate_store(store_id) VALUES (%s)", (store_id,)
            )
            connection.execute(
                "INSERT INTO management_jobs(id,idempotency_key,operation,arguments,state,attempts)"
                " VALUES (%s,%s,%s,%s,'running',2)",
                (job_id, key, OPERATION, psycopg.types.json.Jsonb(ARGUMENTS)),
            )
            connection.execute(
                "INSERT INTO management_audit(job_id,operation,principal,state) VALUES "
                "(%s,%s,'worker','running')",
                (job_id, OPERATION),
            )
        self.store.migrate()
        previous, created = self.submit(key)
        self.assertFalse(created)
        self.assertIn("progress", previous)
        self.assertEqual(
            (previous["id"], previous["state"], previous["attempts"], previous["progress"]),
            (job_id, "running", 2, None),
        )
        self.assertEqual([row["job_id"] for row in self.store.list_audit()], [job_id])
        self.store.bind_candidate_store(store_id)
        with self.assertRaises(SchemaError):
            self.store.bind_candidate_store(str(uuid4()))
        self.assertEqual(self.store.run_next(lambda *_: {"state": "validated"})["attempts"], 3)

    def test_future_schema_rejected(self):
        self.store.migrate()
        with psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE management_schema SET version = 5")
        with self.assertRaises(SchemaError):
            self.store.migrate()
        with psycopg.connect(self.dsn) as connection:
            self.assertEqual(
                connection.execute("SELECT version FROM management_schema").fetchone(), (5,)
            )

    def test_simultaneous_submit_and_post_restart_retry(self):
        self.store.migrate()
        key = str(uuid4())
        barrier = Barrier(4)

        def concurrent_submit(_):
            barrier.wait(timeout=10)
            return self.submit(key)

        with ThreadPoolExecutor(max_workers=4) as executor:
            replies = list(executor.map(concurrent_submit, range(4)))
        self.assertEqual(sum(created for _, created in replies), 1)
        self.assertEqual(len({job["id"] for job, _ in replies}), 1)
        resumed = Store(self.dsn)
        self.assertEqual(resumed.submit(OPERATION, ARGUMENTS, key), (replies[0][0], False))
        with self.assertRaises(IdempotencyConflict):
            resumed.submit(OPERATION, {"bundle_sha256": "b" * 64}, key)
        self.assertEqual(len(resumed.list_jobs()), 1)
        self.assertEqual(len(resumed.list_audit()), 1)

    def test_running_job_visible_exclusive_and_recoverable(self):
        self.store.migrate()
        queued, _ = self.submit()
        observed = []

        def interrupted(job_id, operation, arguments):
            observed.append((job_id, operation, arguments))
            self.assertEqual(Store(self.dsn).get_job(job_id)["state"], "running")
            self.assertIsNone(Store(self.dsn).run_next(lambda *_: self.fail("duplicate dispatch")))
            raise OSError("synthetic credential sentinel")

        with self.assertRaises(OSError):
            self.store.run_next(interrupted)
        resumed = Store(self.dsn)

        def finish(job_id, operation, arguments):
            observed.append((job_id, operation, arguments))
            return {"state": "validated"}

        finished = resumed.run_next(finish)
        self.assertEqual(observed, [(queued["id"], OPERATION, ARGUMENTS)] * 2)
        self.assertEqual((finished["state"], finished["attempts"]), ("succeeded", 2))
        self.assertEqual(finished["result"], {"state": "validated"})
        self.assertIsNone(resumed.run_next(finish))
        audit = resumed.list_audit()
        self.assertEqual(
            [row["state"] for row in audit], ["succeeded", "running", "running", "queued"]
        )
        self.assertNotIn("sentinel", repr(audit) + repr(finished))

    def test_replay_binding_survives_restart(self):
        self.store.migrate()
        self.store.bind_worker_config("replay", "a" * 64)
        Store(self.dsn).bind_worker_config("replay", "a" * 64)
        with self.assertRaisesRegex(SchemaError, "worker_config_changed"):
            Store(self.dsn).bind_worker_config("replay", "b" * 64)
        self.store.bind_worker_config("replay", "a" * 64)

    def test_distinct_pending_snapshot_and_fair_ready_dispatch(self):
        self.store.migrate()
        ids = {"deployment_id": str(uuid4()), "proposal_id": str(uuid4())}
        job, _ = self.store.submit("activate", ids, str(uuid4()))
        worker = {
            "worker_id": str(uuid4()),
            "incarnation": str(uuid4()),
            "durable": False,
            "rejected": False,
        }
        waiting = {
            **ids,
            "bundle_sha256": "a" * 64,
            "revision": 1,
            "command_sha256": "b" * 64,
            "publication": "broker_published",
            "participants": [worker],
            "state": "pending",
        }

        def observe(*_):
            raise OperationPending(waiting)

        def make_due():
            with psycopg.connect(self.dsn) as connection:
                connection.execute(
                    "UPDATE management_jobs SET available_at='-infinity' WHERE id=%s", (job["id"],)
                )

        self.assertEqual(self.store.run_next(observe)["state"], "running")
        self.assertIsNone(self.store.run_next(lambda *_: self.fail("immediate poll")))
        make_due()
        validation, _ = self.submit()
        self.assertEqual(self.store.run_next(observe)["id"], job["id"])
        make_due()
        self.assertEqual(
            self.store.run_next(lambda *_: {"state": "validated"})["id"], validation["id"]
        )
        before = [r for r in self.store.list_audit() if r["job_id"] == job["id"]]
        self.assertEqual([r["progress"] for r in before], [waiting, None, None])
        self.assertEqual(Store(self.dsn).run_next(observe)["progress"], waiting)
        self.assertEqual([r for r in self.store.list_audit() if r["job_id"] == job["id"]], before)
        make_due()
        complete = {**waiting, "state": "converged", "participants": [{**worker, "durable": True}]}
        final = self.store.run_next(lambda *_: complete)
        self.assertEqual(
            (final["state"], final["progress"], final["result"]), ("succeeded", complete, complete)
        )

    def test_replay_progress_committed_before_worker_interruption(self):
        self.store.migrate()
        job, _ = self.store.submit(
            "replay", {"mode": "historical", "request_sha256": "a" * 64}, str(uuid4())
        )
        snapshot = {
            "mode": "historical",
            "run_id": job["id"],
            "committed_units": 1,
            "total_units": 2,
        }

        checkpoint = {"spec_sha256": "b" * 64, "committed_units": 1, "head_sha256": "c" * 64}

        def interrupt(job_id, operation, arguments, report):
            report(dict(snapshot), replay_checkpoint=checkpoint)
            self.assertEqual(Store(self.dsn).replay_checkpoint(job_id), checkpoint)
            self.assertNotIn("spec_sha256", repr(Store(self.dsn).get_job(job_id)))
            self.assertEqual(Store(self.dsn).get_job(job_id)["progress"], snapshot)
            raise OSError("opaque private interruption")

        with self.assertRaises(OSError):
            self.store.run_next(interrupt, with_progress=True)

        def resume(job_id, operation, arguments, report):
            # A fresh validation pass rechecks the same prefix before extending it.
            report({**snapshot, "committed_units": 0})
            self.assertEqual(Store(self.dsn).get_job(job_id)["progress"], snapshot)
            report(dict(snapshot))
            raise OperationError("replay_integrity_failed")

        final = Store(self.dsn).run_next(resume, with_progress=True)
        self.assertEqual(
            (final["state"], final["progress"], final["result"], final["attempts"]),
            ("failed", snapshot, None, 2),
        )
        self.assertNotIn("opaque private", repr(self.store.list_audit()) + repr(final))

    def test_disallowed_progress_never_enters_audit_or_job(self):
        self.store.migrate()
        args = {"mode": "historical", "request_sha256": "a" * 64}
        job, _ = self.store.submit("replay", args, str(uuid4()))
        good = {"mode": "historical", "run_id": job["id"], "committed_units": 0, "total_units": 2}

        for extra in (
            {"payload": "private"},
            {"run_id": str(uuid4())},
            {"committed_units": True},
            {"total_units": 129},
        ):
            with (
                self.subTest(extra=extra),
                self.assertRaisesRegex(ValueError, "invalid_operation_progress"),
            ):
                self.store.run_next(
                    lambda _j, _op, _a, report: report(good | extra), with_progress=True
                )
        self.assertIsNone(self.store.get_job(job["id"])["progress"])
        self.assertTrue(all(row["progress"] is None for row in self.store.list_audit()))

    def test_worker_claims_only_configured_operations(self):
        self.store.migrate()
        replay, _ = self.store.submit(
            "replay", {"mode": "historical", "request_sha256": "a" * 64}, str(uuid4())
        )
        validation, _ = self.submit()
        claimed = self.store.run_next(lambda *_: {"state": "validated"}, operations=[OPERATION])
        self.assertEqual(claimed["id"], validation["id"])
        self.assertIsNone(
            self.store.run_next(lambda *_: self.fail("unsupported job"), operations=[])
        )
        self.assertEqual(self.store.get_job(replay["id"])["attempts"], 0)
        final = self.store.run_next(
            lambda *_: {
                "status": "complete",
                "mode": "historical",
                "run_id": replay["id"],
                "units": 1,
            },
            operations=["replay"],
        )
        self.assertEqual(
            final["progress"],
            {"run_id": replay["id"], "mode": "historical", "committed_units": 1, "total_units": 1},
        )

    def test_terminal_failure_and_keyset_pages(self):
        self.store.migrate()
        ids = [self.submit()[0]["id"] for _ in range(4)]
        top = self.store.list_jobs(limit=2)
        rest = self.store.list_jobs(limit=2, before=top[-1]["sequence"])
        self.assertEqual([r["id"] for r in top + rest], list(reversed(ids)))

        def missing(*_):
            raise OperationError("candidate_not_imported")

        failed = self.store.run_next(missing)
        self.assertEqual(
            (failed["id"], failed["state"], failed["error"]),
            (ids[0], "failed", "candidate_not_imported"),
        )
        self.assertIsNone(failed["result"])
        audit = self.store.list_audit(limit=2)
        self.assertEqual([r["state"] for r in audit], ["failed", "running"])
        self.assertEqual(len(self.store.list_audit(before=audit[-1]["sequence"])), 4)
