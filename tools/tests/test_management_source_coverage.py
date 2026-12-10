"""Independent clock, scope and diagnostic expectations for the archive coverage view."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from management_api import RequestError
from management_source_coverage import source_coverage


class SourceCoverageTests(unittest.TestCase):
    def test_independent_receive_and_decision_clocks_with_boundaries(self):
        def event(key, source, offset, published, errors):
            ref = dict(topic="out", offset=offset)
            row = dict(
                id=key,
                source=source,
                run="original",
                time="1970-01-01T00:00:01Z",
                pipeline_diagnostics={"clock": {"processed": "1970-01-01T00:00:05Z"}},
                counts={"evaluation_error": errors},
                outputs=[dict(kind="tagged", reference=ref)],
            )
            # A detection output has a later clock than the tagged decision.
            return row, None, {"out": [(offset, published), (offset + 20, 19999)]}

        self.cat = SimpleNamespace(
            digest="pinned",
            observed_at=42,
            topics={"in": "input-id"},
            deployment="deployment",
            coverage_inputs=[
                ("s/one", "original", "in", 9999),
                ("s/one", "original", "in", 10000),
                ("s/one", "original", "in", 19001),
                ("s/one", "original", "in", 20000),
                ("s/one", "original", "in", -1),
                ("s/two", "original", "in", 19999),
                ("s/one", "other-run", "in", 19998),
            ],
            items={
                "early": event("early", "s/one", 1, 10001, 2),
                "late": event("late", "s/one", 2, 18000, 3),
                "outside": event("outside", "s/one", 3, 20000, 8),
                "foreign": event("foreign", "s/two", 4, 19999, 4),
                "undated": event("undated", "s/one", 5, -1, 1),
            },
        )
        query = dict(source="s/one", run="original", start="10", end="20")
        result = source_coverage(self.cat, query, None)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["sources"], ["s/one", "s/two"])
        self.assertEqual(result["inputs"], 2)
        self.assertEqual(result["latest_input_ms"], 19001)
        self.assertEqual(result["decisions"], 2)
        self.assertEqual(
            result["latest_decision"],
            dict(id="late", at_ms=18000, processed="1970-01-01T00:00:05Z"),
        )
        self.assertEqual(
            result["issues"]["evaluation_error"], dict(events=2, rules=5, example="late")
        )
        self.assertEqual(result["issues"]["quality_skipped"]["rules"], 0)
        self.assertEqual(result["undated"], {"inputs": 1, "decisions": 1})
        self.assertEqual(result["partitions"], [{"topic": "in", "topic_id": "input-id"}])
        self.assertEqual(result["snapshot"], "pinned")

        empty = source_coverage(self.cat, dict(query, source="s/absent"), "archive_unavailable")
        self.assertEqual(empty["status"], "archive_unavailable")
        self.assertEqual(empty["inputs"], 0)
        self.assertIsNone(empty["latest_decision"])

        for bad in [dict(start="0", end="86401"), dict(start="3", end="3"), dict(query, out="x")]:
            with self.assertRaises(RequestError):
                source_coverage(self.cat, bad, None)
