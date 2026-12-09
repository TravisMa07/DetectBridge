"""Independent target-attribution cases for P17b's view of the verified P15 journal."""

import contextlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lifecycle_runtime import Runtime
from management_activation import _outcome, _registrations, advance_activation, validate_arguments
from management_store import OperationError, OperationPending

DEPLOYMENT = "71500000-0000-4000-8000-000000000010"
PROPOSAL = "71500000-0000-4000-8000-000000000020"
WORKER = "71500000-0000-4000-8000-000000000030"
INCARNATION = "71500000-0000-4000-8000-000000000040"


class ActivationProjection(unittest.TestCase):
    def setUp(self):
        self.args = dict(
            deployment_id=DEPLOYMENT,
            proposal_id=PROPOSAL,
            expected_revision=0,
            expected_command_sha256=None,
        )
        self.entry = dict(
            request_id=PROPOSAL,
            bundle_sha256="b" * 64,
            revision=1,
            command_sha256="a" * 64,
            receipt={"offset": 0},
        )
        self.worker = dict(
            worker_id=WORKER,
            incarnation=INCARNATION,
            durable=True,
            rejected=False,
            phases=["durable"],
        )
        self.status = dict(
            deployment_id=DEPLOYMENT,
            revision=1,
            command_sha256="a" * 64,
            publication="broker_published",
            converged=True,
            participants=[self.worker],
        )

    def test_args_bind_revision_to_predecessor_and_exclude_registration(self):
        self.assertTrue(validate_arguments("activate", self.args))
        self.assertTrue(
            validate_arguments(
                "rollback",
                self.args | dict(expected_revision=4095, expected_command_sha256="f" * 64),
            )
        )
        change: dict

        for change in (
            dict(expected_revision=True),
            dict(expected_revision=4096),
            dict(expected_revision=1),
            dict(expected_command_sha256="f" * 64),
            dict(proposal_id=PROPOSAL.replace("-", "")),
            dict(registrations=[]),
        ):
            with self.subTest(change=change):
                self.assertFalse(validate_arguments("activate", self.args | change))

    def test_success_requires_receipt_and_every_exact_obligation(self):
        ready = _outcome(self.entry, self.status)
        self.assertEqual((ready["state"], ready["command_sha256"]), ("converged", "a" * 64))
        self.assertEqual(
            set(ready["participants"][0]), {"worker_id", "incarnation", "rejected", "durable"}
        )
        with self.assertRaises(OperationPending):
            _outcome(self.entry | dict(receipt=None), self.status)
        with self.assertRaises(OperationPending):
            _outcome(self.entry, self.status | dict(participants=[]))
        with self.assertRaises(OperationPending) as partial:
            _outcome(
                self.entry,
                self.status
                | dict(
                    participants=[
                        self.worker,
                        self.worker | dict(worker_id=str(uuid4()), durable=False),
                    ]
                ),
            )
        self.assertEqual(partial.exception.progress["state"], "partial")

    def test_rejected_or_superseding_command_never_satisfies_old_job(self):
        with self.assertRaises(OperationError) as rejected:
            _outcome(
                self.entry, self.status | dict(participants=[self.worker | dict(rejected=True)])
            )
        self.assertEqual(rejected.exception.code, "activation_worker_rejected")
        self.assertEqual(rejected.exception.progress["state"], "rejected")
        with self.assertRaises(OperationError) as superseded:
            _outcome(self.entry, self.status | dict(revision=2, command_sha256="e" * 64))
        self.assertEqual(superseded.exception.code, "activation_superseded")
        self.assertEqual(superseded.exception.progress["participants"], [])
        self.assertEqual(superseded.exception.progress["command_sha256"], "a" * 64)

    def test_retry_uses_original_scope_even_if_worker_replaced(self):
        registrations = [dict(worker_id=WORKER, incarnation=INCARNATION, assigned_runs=[PROPOSAL])]
        current = registrations[0] | dict(incarnation=str(uuid4()), assigned_runs=[])
        runtime = SimpleNamespace(
            _locked=contextlib.nullcontext,
            _load=lambda: None,
            state=dict(
                publications=[self.entry | dict(registrations=registrations)],
                workers={WORKER: current},
            ),
        )
        proposal = dict(
            request_id=PROPOSAL, participants=[dict(worker_id=WORKER, incarnation=INCARNATION)]
        )
        self.assertEqual(_registrations(runtime, proposal, self.args), registrations)
        with self.assertRaises(OperationError) as error:
            _registrations(
                runtime,
                proposal,
                self.args | dict(expected_revision=1, expected_command_sha256="a" * 64),
            )
        self.assertEqual(error.exception.code, "activation_precondition_failed")

    def test_overlapping_registered_run_assignments_fail_before_publication(self):
        rows: list[dict] = [
            dict(
                worker_id=str(uuid4()),
                incarnation=str(uuid4()),
                assigned_runs=[PROPOSAL],
                public_key=str(i),
                input_topic="t" + str(i),
                input_topic_id=str(i),
            )
            for i in range(2)
        ]
        rows.sort(key=lambda row: row["worker_id"])
        proposal = dict(
            action="activate",
            request_id=PROPOSAL,
            deployment_id=DEPLOYMENT,
            authority_id=DEPLOYMENT,
            participants=[{k: row[k] for k in ("worker_id", "incarnation")} for row in rows],
        )
        fake: Any = SimpleNamespace(
            config=dict(authority_id=DEPLOYMENT, deployment_id=DEPLOYMENT),
            _locked=contextlib.nullcontext,
            _load=lambda: None,
            _control_syntax_example=lambda row: row,
            state=dict(publications=[], workers={r["worker_id"]: r for r in rows}, run_owners={}),
        )

        def publish(candidate, command, registrations, revision, previous):
            Runtime._registrations(fake, registrations)
            self.fail("incompatible run ownership reached adoption")

        fake.publish = publish
        candidate = SimpleNamespace(
            _locked=contextlib.nullcontext,
            _load=lambda: None,
            requests={PROPOSAL: (None, {"command": proposal})},
        )
        with (
            patch("management_activation.Runtime", return_value=fake),
            self.assertRaises(OperationError) as failed,
        ):
            advance_activation(candidate, None, "activate", self.args)
        self.assertEqual(failed.exception.code, "activation_precondition_failed")
        self.assertEqual(fake.state["publications"], [])
