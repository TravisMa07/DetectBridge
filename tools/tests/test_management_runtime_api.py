"""Closed public inputs, stable retry keys, and side-effect-free denial for P17b."""

import json
import sys
import uuid
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_management_api import LoopbackCase

ACTIVATION = {
    "deployment_id": "71500000-0000-4000-8000-000000000001",
    "proposal_id": "71500000-0000-4000-8000-000000000002",
    "expected_revision": 0,
    "expected_command_sha256": None,
}
REPLAY = {"mode": "historical", "request_sha256": "f" * 64}


class RuntimeRequests(LoopbackCase):
    def setUp(self):
        super().setUp()
        self.database = Mock()
        self.database.submit.return_value = ({"state": "queued"}, True)
        self.start(self.database)
        self.key = str(uuid.uuid4())

    def submit(self, op, args, **headers):
        return self.request(
            "POST",
            "/v1/jobs",
            json.dumps({"operation": op, "arguments": args}),
            {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.token,
                "Idempotency-Key": self.key,
                **headers,
            },
        )

    def test_new_operations_forward_exact_closed_metadata(self):
        for op, args in (
            ("activate", ACTIVATION),
            ("rollback", ACTIVATION),
            ("replay", REPLAY),
            ("replay", REPLAY | {"mode": "current"}),
        ):
            with self.subTest(op=op, args=args):
                self.assertEqual(self.submit(op, args)[0], 202)
                self.database.submit.assert_called_with(op, args, self.key)

    def test_denied_mutations_do_not_access_store(self):
        for op, args in (("activate", ACTIVATION), ("rollback", ACTIVATION), ("replay", REPLAY)):
            self.assertEqual(self.submit(op, args, Authorization="")[0], 401)
            self.assertEqual(self.submit(op, args, Origin="null")[0], 403)
        self.assertEqual(self.database.mock_calls, [])

    def test_invalid_closed_inputs_never_reach_store(self):
        for op, args in (
            ("activate", ACTIVATION | {"expected_revision": False}),
            ("rollback", ACTIVATION | {"expected_revision": 1}),
            (
                "activate",
                ACTIVATION | {"expected_revision": 4096, "expected_command_sha256": "0" * 64},
            ),
            ("activate", ACTIVATION | {"proposal_id": "../proposal"}),
            ("activate", ACTIVATION | {"registrations": []}),
            ("replay", REPLAY | {"request_sha256": "F" * 64}),
            ("replay", REPLAY | {"mode": "latest"}),
            ("replay", REPLAY | {"workspace": "/tmp"}),
            (["activate"], ACTIVATION),
            ("replay", None),
        ):
            with self.subTest(op=op, args=args):
                self.assertEqual(self.submit(op, args)[0], 400)
        self.assertEqual(self.database.mock_calls, [])
