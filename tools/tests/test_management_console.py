"""Independent offset, retention, paging and authorization checks for the console."""

import http.client
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from management_api import RequestError, source_name
from management_log_fields import normalized_fields, pipeline_diagnostics
from management_observations import series
from management_reviewed import ReviewedInputs
from management_search import Search, filters, member
from test_management_api import LoopbackCase


def position(at, end, head):
    return dict(
        observed_at=at,
        sample={
            "worker-input": dict(
                topic_id="t", cluster_id="c", deployment_id="d", binding="b", end=end, head=head
            )
        },
    )


class PipelineDiagnostics(TestCase):
    def test_comparison_preserves_recorded_null_and_absence(self):
        self.assertEqual(
            normalized_fields({"process": {"parent": {"pid": None}}, "host": {}}),
            {"process": {"parent": {"pid": None}}},
        )

    def test_recorded_findings_clocks_and_bounded_detail(self):
        clock = {
            "quality": "missing",
            "basis": "first_observed",
            "first_observed": "2026-01-01T00:00:00Z",
        }
        findings = [
            {"code": "timestamp_missing", "field": "/@timestamp", "private": "withheld"}
        ] * 25
        result = pipeline_diagnostics(
            dict(
                time={**clock, "source_value": "private source text"},
                quality={
                    "integrity": "insufficient",
                    "eligibility": "skipped",
                    "diagnostics": findings,
                },
                assembly={"closure": "timeout"},
            )
        )
        self.assertEqual(result["clock"], clock)
        self.assertEqual(
            (result["closure"], result["eligibility"], result["integrity"]),
            ("timeout", "skipped", "insufficient"),
        )
        self.assertEqual(
            result["findings"], [dict(code="timestamp_missing", field="/@timestamp")] * 24
        )
        self.assertEqual(result["findings_total"], 25)
        self.assertNotIn("findings_total", pipeline_diagnostics({}))
        self.assertEqual(
            pipeline_diagnostics({"quality": {"diagnostics": []}})["findings_total"], 0
        )


class Observations(TestCase):
    def test_paused_archive_recovered_and_quiet(self):
        rows = [position(100, 40, 40), position(115, 46, 40), position(130, 46, 46)]
        data = series(rows, 100, 145, 135, None)
        self.assertEqual(data["status"], "observed")
        self.assertEqual([p["backlog"] for p in data["points"]], [0, 6, 0])
        self.assertEqual([p["arrivals"] for p in data["points"]], [None, 6, 0])
        peak = data["points"][1]
        self.assertEqual((peak["offset_start"], peak["offset_end"], peak["peak_at"]), (40, 46, 115))
        self.assertEqual(series(rows, 100, 200, 175, None)["status"], "observed")
        self.assertEqual(series(rows, 100, 200, 176, None)["status"], "stale")
        self.assertEqual(series(rows, 100, 200, 135, "unknown")["status"], "unknown")

    def test_interval_at_start_does_not_count_pre_window_arrivals(self):
        rows = [position(85, 40, 40), position(100, 46, 46), position(115, 46, 46)]
        early, late = series(rows, 100, 130, 130, None)["points"]
        self.assertIsNone(early["arrivals"])
        self.assertEqual(
            (late["arrivals"], late["arrival_start"], late["arrival_end"]), (0, 100, 115)
        )

    def test_failed_measurement_breaks_coverage(self):
        rows = [position(100, 40, 40), dict(observed_at=115, sample=None)]
        self.assertEqual(series(rows, 100, 140, 116, None)["status"], "unavailable")
        rows.append(position(130, 46, 40))
        self.assertIsNone(series(rows, 100, 140, 131, None)["points"][-1]["arrivals"])


class Routes(LoopbackCase):
    def test_observation_endpoint_uses_auth_and_bounded_window(self):
        store = Mock()
        self.start(store)
        path = "/v1/console/observations"
        self.assertEqual(self.request("GET", path)[0], 401)
        headers = {"Authorization": "Bearer " + self.token}
        self.assertEqual(
            self.request("GET", path, headers={**headers, "Origin": "https://invalid"})[0], 403
        )
        self.assertEqual(self.request("GET", path + "?start=0", headers=headers)[0], 400)
        self.assertEqual(store.mock_calls, [])
        now = int(time.time())
        store.observations.return_value = [position(now - 15, 46, 40)]
        status, result = self.request("GET", path, headers=headers)
        self.assertEqual((status, result["points"][0]["peak"]), (200, 6))

    def test_retention_witness_only_enriches_selected_search_trace(self):
        search, archive, receipts = Mock(), Mock(), Mock()
        self.start(Mock(), search=search, archive=archive, retention=receipts)
        event = "sha256:" + "b" * 64
        endpoint = "/v1/console/events/sha256%3A" + "b" * 64
        search.detail.return_value = {"id": event, "members": [{"record_id": "r"}]}
        receipts.enrich.return_value = {"id": event, "retention_status": "unavailable"}
        archive.detail.return_value = {"id": "verified-archive-id"}
        headers = {"Authorization": "Bearer " + self.token}
        self.assertEqual(
            self.request("GET", endpoint + "?profile=search&snapshot=page", headers=headers),
            (200, receipts.enrich.return_value),
        )
        search.detail.assert_called_once_with(event, {"profile": "search", "snapshot": "page"})
        receipts.enrich.assert_called_once_with(search.detail.return_value)
        self.assertEqual(
            self.request("GET", endpoint + "?profile=archive&snapshot=other", headers=headers),
            (200, archive.detail.return_value),
        )
        self.assertEqual(receipts.enrich.call_count, 1)

    def test_reviewed_catalog_cursor_survives_duplicate_names_and_refuses_drift(self):
        path = self.folder / "catalog"
        items = [dict(kind="suite", name="Authentication", digest=v * 64, revision=v) for v in "ab"]
        path.touch(mode=0o600)
        path.write_text(json.dumps(items))
        catalog = ReviewedInputs(path)
        query = dict(kind="suite", limit="1")
        first = catalog.page(query)
        self.assertEqual(first["items"][0]["digest"], "a" * 64)
        query["cursor"] = first["next_cursor"]
        self.assertEqual(catalog.page(query)["items"][0]["digest"], "b" * 64)
        path.write_text(json.dumps(items[:1]))
        with self.assertRaises(RequestError) as error:
            catalog.page(query)
        self.assertEqual(error.exception.status, 410)


class ConsoleCommand(LoopbackCase):
    @skipUnless(os.getenv("DETECTBRIDGE_TEST_PG_DSN_FILE"), "requires isolated PostgreSQL")
    def test_cli_preserves_reader_error_code(self):
        reviewed = self.folder / "reviewed"
        reviewed.touch(mode=0o600)
        reviewed.write_text("[]")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        server = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve().parents[1] / "management_api.py"),
                "--dsn-file",
                os.environ["DETECTBRIDGE_TEST_PG_DSN_FILE"],
                "serve",
                "--credential-file",
                str(self.credential),
                "--port",
                str(port),
                "--reviewed-catalog",
                str(reviewed),
            ]
        )
        try:
            deadline = time.monotonic() + 10
            while True:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    conn.request(
                        "GET",
                        "/v1/console/reviewed-inputs?kind=invalid",
                        headers={"Authorization": "Bearer " + self.token},
                    )
                    response = conn.getresponse()
                    self.assertEqual(
                        (response.status, json.load(response)),
                        (400, {"error": {"code": "invalid_page"}}),
                    )
                    break
                except ConnectionRefusedError:
                    if time.monotonic() > deadline or server.poll() is not None:
                        raise
                    time.sleep(0.05)
                finally:
                    conn.close()
        finally:
            server.terminate()
            server.wait(timeout=5)


class SearchPaging(TestCase):
    def test_source_components_and_private_object_locators(self):
        original = dict(namespace="ns/group", instance="host%2Fname")
        name = source_name(original)
        self.assertEqual(
            filters({"source": name}),
            [
                {"term": {"source.namespace": "ns/group"}},
                {"term": {"source.instance": "host%2Fname"}},
            ],
        )
        evidence = dict(
            record_id="r",
            sha256="a" * 64,
            reference={
                "object_sha256": "b" * 64,
                "uri": "file:///private/source",
                "byte_range": {"offset": 1, "length": 42},
            },
        )
        value = member(evidence, {"topic": "input", "local_path": "/private/reader"})
        self.assertEqual(
            value["reference"],
            {"object_sha256": "b" * 64, "byte_range": {"offset": 1, "length": 42}},
        )
        self.assertNotIn("private", json.dumps(value))

    def test_snapshot_and_filters_bound_to_same_search_after(self):
        search = Search.__new__(Search)
        search.snapshots = {}
        search.cursors = {}

        def hit(doc_id):
            return {
                "_id": doc_id,
                "_index": "detectbridge-tagged-events-v1",
                "sort": [1000, doc_id],
                "_source": dict(
                    event_id=doc_id,
                    processing_id=doc_id,
                    run_id="r",
                    source=dict(namespace="s", instance="i"),
                    original_timestamp="1970-01-01T00:00:01Z",
                    event={"action": "process-start", "id": doc_id},
                    process={"name": "whoami", "parent": {"pid": 5}, "unknown": "secret"},
                    counts={"unmatched": 1},
                    matches=[],
                    versions={"bundle_sha256": "a" * 64},
                ),
            }

        request = Mock(
            side_effect=[
                {"pit_id": "pit-A"},
                {"hits": {"hits": [hit("A"), hit("B"), hit("C")]}},
                {"hits": {"hits": [hit("C")]}},
            ]
        )
        self.enterContext(patch.object(search, "request", request))
        query = dict(limit="2", source="s/i", start="1", end="100", outcome="unmatched")
        first = search.events(query)
        self.assertEqual(
            first["items"][0]["normalized"],
            {
                "event": {"action": "process-start"},
                "process": {"name": "whoami", "parent": {"pid": 5}},
            },
        )
        cursor = first["next_cursor"]
        self.assertEqual([x["id"] for x in first["items"]], ["A", "B"])
        with self.assertRaises(RequestError) as error:
            search.events(dict(query, cursor=cursor, source="s/j"))
        self.assertEqual(error.exception.status, 400)
        second = search.events(dict(query, cursor=cursor))
        self.assertEqual([x["id"] for x in second["items"]], ["C"])
        body = request.call_args.args[1]
        self.assertEqual(body["pit"], {"id": "pit-A"})
        self.assertEqual(body["search_after"], [1000, "B"])
