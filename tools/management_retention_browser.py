"""Read real managed-archive receipt snapshots through a browser and a P13c fixture hit."""

import json
import os
import secrets
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import historical
from lifecycle_runtime_cases import packet, require
from management_api import make_server, secret
from management_browser_verify import browser
from management_qualification import private_file
from management_retention import RetentionReceipts
from management_search import INDEX, Search
from management_store import Store


def verify(case, source, snapshots):
    """The OpenSearch transport is fixed; search mapping, enrichment, HTTP and UI are real."""
    raw = case["admissions"][0]["raw"]
    record = raw["record_id"]
    evidence = raw["evidence"]["sha256"]
    event = case["expected"]["event_id"]
    processing = "sha256:" + historical.sha(historical.encoded([case["run_id"], event]))
    expected_case = next(
        row for row in packet("expectations")["cases"] if row["case_id"] == case["id"]
    )
    decision = expected_case["bundles"]["A"]
    document = dict(
        event_id=event,
        processing_id=processing,
        run_id=case["run_id"],
        source=raw["source"],
        original_timestamp="2026-11-12T12:00:00Z",
        counts=decision["counts"],
        matches=[
            dict(
                rule,
                detection_id="sha256:" + historical.sha(historical.encoded([processing, rule])),
            )
            for rule in decision["matched"]
        ],
        versions=dict(bundle_sha256="a" * 64),
        evidence=[dict(record_id=record, sha256=evidence)],
        evidence_source=source,
        time=dict(basis="source"),
    )
    hit = dict(_index=INDEX, _id=processing, _source=document)
    identity = historical.sha(historical.encoded(hit))

    def transport(path, body, *, snapshot=False):
        if "/_search/point_in_time?" in path:
            return {"pit_id": "retention-fixture"}
        if body.get("size") == 0:
            return {
                "aggregations": {
                    "window": {"points": {"buckets": []}},
                    "unprojectable": {"doc_count": 0},
                }
            }
        require(
            path == "/_search" and body["pit"] == {"id": "retention-fixture"},
            "fixture_search_scope",
        )
        if "ids" in body["query"]:
            require(body["query"]["ids"]["values"] == [processing], "fixture_search_identity")
        return {"hits": {"hits": [deepcopy(hit)]}}

    checks = []
    phases = (
        "before_retirement",
        "after_retirement",
        "retained_duplicate",
        "failed_collector_refresh",
    )
    require(len(snapshots) == len(phases), "missing_receipt_phase")
    with tempfile.TemporaryDirectory(prefix="p19-retention-browser-") as temp:
        folder = Path(temp).resolve()
        token = secrets.token_hex(32)
        private_file(folder / "bearer", token)
        private_file(
            folder / "search",
            json.dumps(
                dict(host="127.0.0.1", port=1, ca=None, username="fixture", password="fixture")
            ),
        )
        receipts = folder / "receipts"
        receipts.mkdir(mode=0o700)
        tracker = RetentionReceipts(receipts)
        reader = Search(folder / "search")
        store = Store(secret(os.environ["DETECTBRIDGE_TEST_PG_DSN_FILE"]))
        store.migrate()
        with (
            patch.object(reader, "request", side_effect=transport),
            make_server(store, folder / "bearer", 0, search=reader, retention=tracker) as server,
        ):
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                with browser(SimpleNamespace(port=server.server_port, token=token)) as ui:
                    ui("link", label="Events & detections")
                    ui("select", label="Evidence profile", value="search")
                    ui("input", label="From (UTC)", value="2026-11-12T12:00:00")
                    ui("input", label="Until (UTC, exclusive)", value="2026-11-12T12:01:00")
                    ui("press", label="Apply filters")
                    for i, data in enumerate(snapshots):
                        # Each file is the collector's original synced output from this run.
                        stage = receipts / "next"
                        historical.write(stage, data)
                        os.replace(stage, tracker.path)
                        body = json.loads(data)["body"]
                        expected = [{**r, **body["binding"]} for r in body["occurrences"]]
                        observed = ui(
                            "retention",
                            open_trace=i == 0,
                            event=event,
                            record=record,
                            evidence=evidence,
                            expected=expected,
                        )
                        checks.append(dict(phase=phases[i], **observed))
                    # Withhold only the browser's copy. Missing proof leaves the projection usable.
                    tracker.path.unlink()
                    checks.append(
                        dict(
                            phase="missing_receipts",
                            **ui(
                                "retention",
                                event=event,
                                record=record,
                                evidence=evidence,
                                expected=[],
                            ),
                        )
                    )
            finally:
                server.shutdown()
                thread.join()
    require(historical.sha(historical.encoded(hit)) == identity, "projection_mutated")
    return dict(projection_fixture_sha256=identity, transport="synthetic P13c hit", stages=checks)
