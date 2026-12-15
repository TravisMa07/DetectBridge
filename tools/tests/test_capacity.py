"""Independent arithmetic and negative evidence checks from the P20 freeze."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import capacity as c


def sample(at, one, two):
    return dict(at=at * 10**9, memory=2**20, topics=[[2, one], [2, two], [0, 0], [0, 0]])


def burst():
    return dict(
        start=0,
        requested=2,
        offered=2,
        sizes=[100, 100],
        offer=0,
        ack=10**9,
        offsets=[0, 1],
        samples=[sample(3, 1, 0), sample(7, 2, 2)],
        outputs=6,
        documents=4,
        utc="2026-12-15T00:00:00Z",
        inputs="a" * 64,
        readback="b" * 64,
    )


class Capacity(unittest.TestCase):
    def test_frozen_vector(self):
        result = c.summarize(burst(), 0, 2, 1)
        for field, value in dict(
            status="passed",
            peak=3,
            growth=0,
            recovery=0,
            sink=6,
            latency=7,
            completed=0.1,
            bytes=10,
            memory=1,
        ).items():
            self.assertEqual(result[field], value)
        self.assertEqual(c.percentiles([v * 10**6 for v in range(100, 0, -1)]), [50, 95, 99])

    def test_half_open_and_recovery(self):
        for end in (20, 22):
            p = burst()
            p["samples"][-1] = sample(end, 2, 2)
            r = c.summarize(p, 0, 2, 1)
            self.assertEqual(
                (r["status"], r["completed"], r["growth"], r["recovery"]), ("late", 0, 3, end - 20)
            )

    def test_reject_failed_sink_duplicate_and_false_drain(self):
        for k, v in [
            ("documents", 3),
            ("outputs", 7),
            ("offsets", [1, 1]),
            ("samples", []),
            ("samples", [sample(7, 2, 1)]),
            ("ack", 8 * 10**9),
        ]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                c.summarize(dict(burst(), **{k: v}), 0, 2, 1)

    def test_gap_or_limited_generator(self):
        p = burst()
        p["samples"][0]["topics"][1] = None
        r = c.summarize(p, 0, 2, 1)
        self.assertEqual(r["status"], "inconclusive")
        self.assertIsNone(r["peak"])
        self.assertTrue(c.summarize(dict(burst(), offer=101_000_000), 0, 2, 1)["generator_limited"])
        self.assertTrue(c.summarize(burst(), 0, 2, 10**9 + 1)["generator_limited"])

    def test_approval_is_bounded_and_content_addressed(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(c, "ROOT", Path(tmp)),
            patch.dict(os.environ, DETECTBRIDGE_CAPACITY_RUNS=""),
        ):
            self.assertEqual(c.approved(), {"items": []})
            key = "a" * 64
            os.environ["DETECTBRIDGE_CAPACITY_RUNS"] = key
            self.assertEqual(c.approved()["items"][0]["error"], "unavailable")
            path = Path(tmp) / (key + ".json")
            path.touch(mode=0o600)
            for raw in ['{"version":1}', '{"version":1,"version":1}', "x" * 262145]:
                path.write_text(raw)
                self.assertEqual(c.approved()["items"][0]["error"], "invalid or incomplete")
            with self.assertRaises(ValueError):
                c.report({"version": 1, "failure": "timeout"})
            for bad in ("../../secret", " ".join([key] * 9)):
                os.environ["DETECTBRIDGE_CAPACITY_RUNS"] = bad
                with self.assertRaises(ValueError):
                    c.approved()

    def test_report_requires_two_independent_repeats(self):
        bursts = []
        start = 0
        for i, n in enumerate([1, 2, 8, 24, 2, 8, 24]):
            end = start + n
            row = dict(
                burst(),
                start=start,
                utc=f"2026-12-15T00:0{i}:00Z",
                requested=n,
                offered=n,
                sizes=[100] * n,
                offsets=list(range(start, end)),
                outputs=3 * end,
                documents=2 * end,
                samples=[
                    dict(
                        at=7 * 10**9, memory=2**20, topics=[[end, end], [end, end], [0, 0], [0, 0]]
                    )
                ],
            )
            bursts.append(row)
            start = end
        run = dict(
            version=1,
            profile="standard",
            docker_ram=123,
            docker_cpus=4,
            collector="d" * 64,
            completed="2026-12-15T00:07:00Z",
            bursts=bursts,
            limits={
                s: [1, 1, "sha256:" + "a" * 64]
                for s in ["jobmanager", "taskmanager", "writer", "kafka", "opensearch"]
            },
            components=dict(
                catalog="c" * 64,
                cases="a" * 64,
                samples=[dict(stage=s, ns=[10**6] * 100) for s in c.STAGES],
            ),
            revision="a" * 40,
            plan="a" * 64,
            jar="b" * 64,
            rules=[[str(i) * 36, str(i) * 64] for i in range(9)],
            os="test",
            cpu="test",
            docker="test",
            java="test",
            python="test",
            ram=1,
            cores=1,
            disk_free=2**35,
            prepare_ns=1,
            load=[0, 0, 0],
        )
        self.assertEqual(c.report(run)["highest"], 24)
        bursts[-1]["samples"][0]["at"] = 22 * 10**9
        report = c.report(run)
        self.assertEqual(report["highest"], 8)
        self.assertEqual(report["points"][-1]["recovery"], 2)
        self.assertEqual(report["components"][0]["rates"], [1000, 1000])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            path.touch(mode=0o600)
            path.write_bytes(c.canonical(run))
            self.assertEqual(c.read_run(path, report["id"]), report)
            bursts[-1]["samples"][0]["at"] = 9 * 10**9
            path.write_bytes(c.canonical(run))
            with self.assertRaises(ValueError):
                c.read_run(path, report["id"])
        partial = dict(run)
        partial.pop("completed")
        partial["failure"] = "StackError"
        partial["bursts"] = [*bursts[:2], dict(requested=8, samples=[], offsets=[])]
        diagnostic = c.diagnostic(partial)
        self.assertEqual(len(diagnostic["reconciled"]), 2)
        self.assertIsNone(diagnostic["pending"]["last_observation"])
        self.assertNotIn("highest", diagnostic)
        with self.assertRaises(ValueError):
            c.report(partial)
        bursts.pop()
        with self.assertRaises(ValueError):
            c.report(run)
