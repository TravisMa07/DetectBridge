"""The optional managed archive observer cannot replace or obscure a recorded search decision."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import historical
from management_retention import INPUT, VERSION, RetentionReceipts, retirement_proofs

RUN = "02000000-0000-4000-8000-000000000001"
MANAGED = "02000000-0000-4000-8000-000000000002"


class RetentionEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.reader = RetentionReceipts(self.directory)
        self.source = dict(cluster_id="cluster", topic=INPUT, topic_id="input-uuid")
        self.member = dict(
            record_id="sha256:" + "a" * 64, evidence_sha256="b" * 64, evidence_source=self.source
        )
        self.row = dict(
            run=RUN, source="system/host", members=[self.member], counts=dict(unmatched=1)
        )
        self.occurrence = dict(
            self.source,
            partition=0,
            offset=5,
            run=RUN,
            source="system/host",
            record_id=self.member["record_id"],
            evidence_sha256=self.member["evidence_sha256"],
            value_sha256="c" * 64,
            state="retired",
            observed_at=90,
            retirement_sequence=1,
            retained_floor=6,
            segment_sha256="d" * 64,
            retired_by_sequence=1,
            retirement_id="sha256:" + "e" * 64,
        )
        self.binding = dict(managed_id=MANAGED, archive_binding_sha256="f" * 64)
        self.body = dict(version=VERSION, binding=self.binding, occurrences=[self.occurrence])
        self.reader.path.touch(mode=0o600)

    def write(self, body):
        self.reader.path.write_text(
            json.dumps(dict(body=body, sha256=historical.sha(historical.encoded(body))))
        )

    def test_same_record_other_topic_run_or_evidence_does_not_match(self):
        self.write(self.body)
        original = copy.deepcopy(self.row)
        result = self.reader.enrich(self.row)
        self.assertEqual(result["members"][0]["retention_occurrences"][0]["offset"], 5)
        self.assertEqual(self.row, original)
        cases: list[dict[str, Any]] = [
            dict(run=MANAGED),
            dict(source="system/other"),
            dict(members=[self.member | dict(evidence_sha256="0" * 64)]),
            dict(
                members=[self.member | dict(evidence_source=self.source | dict(topic_id="other"))]
            ),
        ]
        for update in cases:
            self.assertEqual(
                self.reader.enrich(self.row | update)["members"][0]["retention_occurrences"], []
            )

    def test_corrupt_or_unreadable_provenance_leaves_projection_available(self):
        for bad in [
            self.body | dict(binding=self.binding | dict(unapproved="never export")),
            self.body | dict(occurrences=[self.occurrence | dict(retirement_id=None)]),
            self.body | dict(occurrences=[self.occurrence | dict(retained_floor=5)]),
            self.body | dict(occurrences=[self.occurrence | dict(segment_sha256=[])]),
            self.body | dict(occurrences=[self.occurrence | dict(extra="unexpected")]),
        ]:
            self.write(bad)
            row = self.reader.enrich(self.row)
            self.assertEqual(row["counts"], self.row["counts"])
            self.assertEqual(row["members"], self.row["members"])
            self.assertEqual(row["retention_status"], "unavailable")
            self.assertGreater(row["retention_checked_at"], 0)
        self.reader.path.unlink()
        self.assertEqual(self.reader.enrich(self.row)["retention_status"], "unavailable")

    def test_another_segment_below_same_floor_is_insufficient(self):
        directory = self.directory / "maintenance/retirements/00000000000000000001"
        directory.mkdir(parents=True)
        plan = dict(self.binding, candidates=[dict(topic=INPUT, segment_sha256="0" * 64)])
        historical.metadata(directory / "plan.json", plan)
        historical.metadata(
            directory / "retirement.json",
            dict(
                managed_id=MANAGED,
                id="sha256:" + "e" * 64,
                sequence=1,
                plan_sha256=historical.sha(historical.encoded(plan)),
            ),
        )
        tracked = self.occurrence | dict(
            state="retained", retired_by_sequence=None, retirement_sequence=0
        )
        with self.assertRaisesRegex(ValueError, "tracked_segment_not_retired"):
            retirement_proofs(self.directory, {5: tracked}, 6, 1, self.binding)
