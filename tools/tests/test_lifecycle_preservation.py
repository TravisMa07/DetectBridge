import base64
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lifecycle_preservation import CAP, RESERVE, SLOT, budget, pinned_reader, reconcile


class Preservation(unittest.TestCase):
    def setUp(self):
        self.profile = dict(
            version="preservation/1",
            archive="/archive",
            binding="a" * 64,
            input_slots=4,
            total_slots=8,
            archive_cap=CAP,
        )
        self.heads = {"input": 10, "output": 0}
        self.broker = {"input": dict(earliest=3, end=12), "output": dict(earliest=0, end=0)}

    def observe(self, proposed=2, used=0, archive_free=CAP, broker_free=CAP):
        return budget(
            self.profile,
            ["input"],
            self.heads,
            self.broker,
            proposed,
            used,
            archive_free,
            broker_free,
        )

    def test_pinned_reader_uses_physical_temp_root_for_checked_export(self):
        with tempfile.TemporaryDirectory() as private:
            root = Path(private).resolve()
            alias = root / "temp-alias"
            alias.symlink_to(root, target_is_directory=True)
            jar = root / "input.jar"
            jar.write_bytes(b"test reader")
            with (
                patch("lifecycle_preservation.tempfile.gettempdir", return_value=str(alias)),
                patch("lifecycle_preservation.READER", jar),
                patch(
                    "lifecycle_preservation.READER_SHA",
                    hashlib.sha256(jar.read_bytes()).hexdigest(),
                ),
                pinned_reader() as reader,
            ):
                self.assertEqual(reader, reader.resolve(strict=True))
                self.assertEqual(reader.read_bytes(), jar.read_bytes())

    def test_capacity_at_each_boundary(self):
        required = 18 * SLOT
        for field, exact in [
            ("archive_free", required + RESERVE),
            ("broker_free", required + RESERVE),
            ("used", CAP - required),
        ]:
            for delta in (-1, 0, 1):
                with self.subTest(field=field, delta=delta):
                    value = exact - delta if field == "used" else exact + delta
                    self.assertEqual(self.observe(**{field: value})["allowed"], delta >= 0)

    def test_lag_and_invalid_progress(self):
        self.assertTrue(self.observe()["allowed"])
        self.assertEqual(self.observe(3)["reasons"], ["input_lag"])
        self.broker["output"]["end"] = 5
        self.assertEqual(self.observe()["reasons"], ["total_lag"])
        for earliest, end in [(11, 12), (3, 9), (-1, 12)]:
            self.broker["input"].update(earliest=earliest, end=end)
            with self.assertRaisesRegex(ValueError, "offset_gap"):
                self.observe()
        del self.broker["output"]
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.observe()

    def test_distinct_offsets_and_retrievable_originals(self):
        manifest = dict(
            common=dict(cluster_id="cluster"), workers=[dict(input_topic=dict(name="in", id="id"))]
        )
        rows = [
            dict(
                topic="in",
                topic_id="id",
                partition=0,
                offset=i,
                value=base64.b64encode(b"same").decode(),
            )
            for i in (0, 1)
        ]
        receipts = [
            {k: v for k, v in row.items() if k != "value"}
            | dict(cluster_id="cluster", value_sha256=hashlib.sha256(b"same").hexdigest())
            for row in rows
        ]
        self.assertEqual(reconcile(manifest, receipts, rows), receipts)
        for wrong, wires in [
            (receipts[:1], rows),
            (receipts, rows[:1]),
            ([receipts[0]] * 2, rows),
            (receipts, [rows[0]] * 2),
            ([receipts[0] | dict(cluster_id="foreign")], rows),
            (receipts, [rows[0], rows[1] | dict(value="")]),
        ]:
            with self.assertRaises(ValueError):
                reconcile(manifest, wrong, wires)
