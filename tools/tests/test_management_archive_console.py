"""Cursor isolation, physical drill-down, and digest-bound console preview contracts."""

import json
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import historical
from management_api import RequestError
from management_archive_console import ArchiveConsole, Catalog

RUN = "eeee0000-0000-4000-8000-000000000001"
WORKER = "eeee0000-0000-4000-8000-000000000002"
BUNDLE = "b" * 64


def occurrence(uid, offset):
    ref = dict(topic="input", offset=offset, value_sha256="a" * 64)
    out = dict(topic="output", offset=offset, value_sha256="d" * 64)
    unit = dict(kind="windows", inputs=[ref], outputs=[out])
    row = dict(
        id=uid,
        unit_id=uid,
        kind="windows",
        event_id="event-" + uid,
        processing_id="process-" + uid,
        run=RUN,
        worker=WORKER,
        source="source/instance",
        time="2020-01-01T00:00:00.000000000005Z",
        arrival_time="2025-01-01T00:00:00Z",
        counts=dict(
            matched=0,
            unmatched=1,
            inapplicable=0,
            quality_skipped=0,
            evaluation_error=0,
            configuration_blocked=0,
        ),
        matches=[],
        bundle_sha256=BUNDLE,
        revision=1,
        command_sha256="c" * 64,
        members=[dict(record_id="record-" + uid, evidence_sha256="a" * 64, reference=ref)],
        outputs=[dict(kind="tagged", id="output-" + uid, reference=out)],
        policies=[dict(bundle_sha256=BUNDLE, revision=2)],
        availability="verified",
    )
    return row, unit, {"input": [(offset, 1735689600000)], "output": [(offset, 1735689601000)]}


class ArchiveConsoleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.server = ArchiveConsole(SimpleNamespace(requests=self.root))
        self.catalog = Catalog(
            "f" * 64,
            "deployment",
            {c: occurrence(c, i) for i, c in enumerate("ABC")},
            int(time.time()),
            (),
            {"input": 3},
            {"input": "bound-id"},
        )
        self.publish(self.catalog)

    def publish(self, catalog):
        with patch("management_archive_console.load_catalog", return_value=catalog):
            self.server.refresh()

    def test_cursor_ignores_new_prefix_and_fails_closed_on_expiry_or_filter_change(self):
        page = self.server.events({"limit": "2"})
        self.assertEqual([x["id"] for x in page["items"]], ["A", "B"])
        self.publish(
            replace(
                self.catalog,
                digest="d" * 64,
                items={**self.catalog.items, "AA": occurrence("AA", 3)},
            )
        )
        query = dict(cursor=page["next_cursor"], limit="2")
        self.assertEqual([x["id"] for x in self.server.events(query)["items"]], ["C"])
        self.assertEqual(
            [x["id"] for x in self.server.events({"limit": "2"})["items"]], ["A", "AA"]
        )
        for args in [
            dict(query, source="other"),
            dict(query, cursor="garbage"),
            dict(query, limit="1"),
        ]:
            with self.assertRaises(RequestError) as raised:
                self.server.events(args)
            self.assertEqual(raised.exception.status, 400)
        with patch("time.time", return_value=self.catalog.observed_at + 301):
            with self.assertRaises(RequestError) as expired:
                self.server.events(query)
            self.assertEqual(expired.exception.status, 410)

    def test_observation_clock_drilldown_uses_exact_physical_interval(self):
        query = dict(
            start="1800000000",
            end="1800000015",
            time_basis="arrival",
            topic="input",
            offset_start="1",
            offset_end="3",
        )
        page = self.server.events(query)
        self.assertEqual([x["id"] for x in page["items"]], ["B", "C"])
        self.assertEqual(page["coverage"]["archive_head"], 3)
        self.assertEqual(self.server.events(dict(query, topic="other"))["items"], [])

    def test_historical_and_current_preserve_exact_scope_and_immutable_request(self):
        body = dict(units=["B", "A"], mode="historical", snapshot=self.catalog.digest)
        first = self.server.preview(body)
        self.assertEqual(self.server.preview(body), first)
        self.assertEqual((first["input_count"], first["output_count"], first["units"]), (2, 2, 2))

        def read(info):
            data = (self.root / (info["request_sha256"] + ".json")).read_bytes()
            self.assertEqual(historical.sha(data), info["request_sha256"])
            wrapper = json.loads(data)
            self.assertEqual(wrapper["archive_prefix_sha256"], self.catalog.digest)
            return wrapper["request"]

        req = read(first)
        self.assertEqual([u["inputs"][0]["offset"] for u in req["units"]], [1, 0])
        current = dict(
            body,
            mode="current",
            bundle_sha256=BUNDLE,
            schedule=[
                dict(action="input", at_ms=0, unit="A", member=0),
                dict(action="input", at_ms=1, unit="B", member=0),
                dict(action="end", at_ms=2),
            ],
        )
        second = self.server.preview(current)
        self.assertNotEqual(second["request_sha256"], first["request_sha256"])
        self.assertEqual([s["input"]["offset"] for s in read(second)["schedule"][:-1]], [0, 1])
        with self.assertRaises(RequestError):
            self.server.preview(dict(current, schedule=current["schedule"][1:]))
        self.assertEqual(len(list(self.root.glob("*.json"))), 2)

    def test_existing_preview_retries_at_capacity_and_new_preview_is_refused(self):
        request = dict(snapshot=self.catalog.digest, mode="historical", units=["A"])
        with patch("management_archive_console.PREVIEW_DIRECTORY_ENTRIES", 1):
            first = self.server.preview(request)
            self.assertEqual(
                self.server.preview(request)["request_sha256"], first["request_sha256"]
            )
            with self.assertRaises(RequestError) as full:
                self.server.preview(dict(request, units=["B"]))
            self.assertEqual(full.exception.status, 507)
            self.assertEqual(len(list(self.root.glob("*.json"))), 1)

    def test_stale_preview_rejected_and_failed_refresh_keeps_recorded_pointer(self):
        self.publish(replace(self.catalog, digest="e" * 64))
        with self.assertRaises(RequestError) as stale:
            self.server.preview(dict(mode="historical", units=["A"], snapshot=self.catalog.digest))
        self.assertEqual(stale.exception.status, 409)
        with patch("management_archive_console.load_catalog", side_effect=OSError):
            with self.assertRaises(RequestError):
                self.server.refresh()
        row = self.server.detail("A", dict(snapshot=self.catalog.digest))
        self.assertEqual(row["availability"], "archive_unavailable")
        self.assertEqual(row["members"][0]["reference"]["offset"], 0)
        self.assertEqual(self.server.inputs({})["items"][0]["availability"], "archive_unavailable")

    def test_missing_and_corrupt_original_are_distinguishable_from_retention_expiry(self):
        data = b"synthetic original"
        digest = historical.sha(data)
        self.server.config.archive = self.root / "archive"
        objects = self.server.config.archive / "objects"
        objects.mkdir(parents=True)
        second = historical.sha(b"retained")
        (objects / second).write_bytes(b"retained")
        self.catalog.items["A"][0]["members"][0]["object_sha256"] = digest
        self.catalog.items["B"][0]["members"][0]["object_sha256"] = second
        self.publish(replace(self.catalog, objects=(("original", digest), ("original", second))))
        for value, expected in (
            (None, "original_unavailable"),
            (b"damaged", "archive_integrity_failed"),
        ):
            if value:
                (objects / digest).write_bytes(value)
            with patch("management_archive_console.load_catalog", side_effect=ValueError("reader")):
                with self.assertRaises(RequestError):
                    self.server.refresh()
            row = self.server.detail("A", {"snapshot": self.catalog.digest})
            self.assertEqual(row["availability"], expected)
            self.assertEqual(row["members"][0]["record_id"], "record-A")
            # B references an intact object; C has an inline original. A failed graph
            # inspection prevents an up-to-date attestation for both of these units.
            for uid in ("B", "C"):
                other = self.server.detail(uid, {"snapshot": self.catalog.digest})
                self.assertEqual(other["availability"], "archive_verification_unavailable")
                self.assertEqual(other["observed_at"], self.catalog.observed_at)
            for listing in (self.server.inputs({}), self.server.events({})):
                statuses = {item["id"]: item["availability"] for item in listing["items"]}
                self.assertEqual(
                    statuses,
                    dict(
                        A=expected,
                        B="archive_verification_unavailable",
                        C="archive_verification_unavailable",
                    ),
                )
            with self.assertRaises(RequestError):
                self.server.preview(
                    dict(snapshot=self.catalog.digest, mode="historical", units=["B"])
                )
            with self.assertRaises(RequestError):
                self.server.preview(
                    dict(snapshot=self.catalog.digest, mode="historical", units=["A"])
                )

    def test_drilldown_rejects_recreated_topic_and_foreign_deployment(self):
        for args in (dict(topic_id="recreated"), dict(deployment="different")):
            with self.assertRaises(RequestError):
                self.server.events(
                    dict(
                        topic="input",
                        time_basis="arrival",
                        offset_start="0",
                        offset_end="2",
                        **args,
                    )
                )
