"""Cursor isolation, physical drill-down, and digest-bound console preview contracts."""

import base64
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
from management_archive_console import ORIGINAL_PREVIEW, ArchiveConsole, Catalog, project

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
        self.server = ArchiveConsole(SimpleNamespace(requests=self.root, archive=self.root))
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

    def test_undecided_physical_inputs_have_only_proven_dispositions(self):
        header = dict(
            manifest=dict(
                common=dict(
                    cluster_id="c",
                    deployment_id="d",
                    topics={"output": {"name": "out", "id": "out-id"}},
                ),
                workers=[dict(worker_id=WORKER, input_topic=dict(name="in", id="in-id"))],
                objects=[],
            ),
            heads={"in": 5, "out": 3},
        )
        rows = []

        def wire(topic, offset, value):
            data = historical.encoded(value)
            rows.append(
                dict(
                    topic=topic,
                    topic_id=topic + "-id",
                    partition=0,
                    offset=offset,
                    timestamp=15000 + offset,
                    value=base64.b64encode(data).decode(),
                )
            )
            return dict(
                cluster_id="c",
                topic=topic,
                topic_id=topic + "-id",
                partition=0,
                offset=offset,
                value_sha256=historical.sha(data),
            )

        records: dict[tuple[str, int], dict] = {}
        source = {"namespace": "reviewed", "instance": "audit"}
        ctx = {"run_id": RUN}
        data = b"prefix-data" + b"abcdefg" + b"private-tail"
        content_digest = historical.sha(b"abcdefg")
        object_digest = historical.sha(data)
        objects = self.root / "objects"
        objects.mkdir()
        obj = objects / object_digest
        obj.write_bytes(data)
        for n, record_id in enumerate(("pending", "late", "repeat", "repeat")):
            raw = dict(
                record_id=record_id,
                source=source,
                first_observed="2020-01-01T00:00:00Z",
                evidence=dict(
                    sha256=content_digest,
                    reference={
                        "uri": "file:///private/fixture",
                        "object_sha256": object_digest,
                        "byte_range": {"offset": 11, "length": 7},
                    },
                ),
            )
            if n == 0:
                message = "x" * (ORIGINAL_PREVIEW - 1) + "✓"
                raw["evidence"] = dict(
                    sha256=historical.sha(message.encode()), inline=message, encoding="utf-8"
                )
            admission = dict(kind="record", raw=raw, context=ctx)
            records["in", n] = admission
            reference = wire("in", n, admission)
            if n == 1:
                late_ref = reference
        control = dict(kind="run_end", run_id=RUN)
        records["in", 4] = control
        wire("in", 4, control)
        outs = {}
        for n, record_id in ((0, "late"), (1, "repeat")):
            orig = records["in", 1 if n == 0 else 2]
            member = dict(
                record_id=record_id,
                raw_sha256=historical.sha(historical.encoded(orig["raw"])),
                context_sha256=historical.sha(historical.encoded(ctx)),
                evidence_sha256=orig["raw"]["evidence"]["sha256"],
            )
            diag = dict(
                code="late_evidence",
                member=member,
                run_id=RUN,
                source=source,
                original_event_id="closed-event",
                original_manifest_id="closed-manifest",
            )
            env = dict(
                kind="preservation",
                output_id="preservation-" + record_id,
                worker_id=WORKER,
                revision=7,
                command_sha256="c" * 64,
                bundle_sha256=BUNDLE,
                document=dict(diagnostic=diag, run_id=RUN, source=source),
            )
            outs["out", n] = env
            wire("out", n, env)
        env = dict(
            kind="receipt",
            output_id="receipt-late",
            worker_id=WORKER,
            revision=8,
            command_sha256="d" * 64,
            bundle_sha256=BUNDLE,
            document=dict(input=late_ref, record_id="late", action="record"),
        )
        outs["out", 2] = env
        wire("out", 2, env)
        catalog = project(
            header,
            rows,
            dict(inputs=records, outputs=outs, commands={}, bundles={}),
            "9" * 64,
            objects,
        )
        self.publish(catalog)
        self.assertEqual(self.server.events({})["items"], [])
        page = self.server.inputs(dict(worker=WORKER, run=RUN))
        by_offset = {r["members"][0]["reference"]["offset"]: r for r in page["items"]}
        self.assertEqual(set(by_offset), {0, 1, 2, 3})
        self.assertEqual(len({r["id"] for r in page["items"]}), 4)
        self.assertNotIn("file:///private", json.dumps(page))
        query = dict(snapshot=catalog.digest, member="0")
        inline = self.server.original(by_offset[0]["id"], query)
        self.assertTrue(inline["truncated"])
        self.assertEqual(inline["shown_bytes"], ORIGINAL_PREVIEW - 1)
        self.assertEqual(inline["content"], message[:-1])
        self.assertEqual(inline["byte_length"], len(message.encode()))
        self.assertEqual(by_offset[0]["log_excerpt"], "x" * 240)
        self.assertEqual(by_offset[1]["log_excerpt"], "abcdefg")
        self.assertEqual(
            self.server.detail(by_offset[0]["id"], {"snapshot": catalog.digest})["log_excerpt"],
            "x" * 240,
        )

        def original():
            return self.server.original(by_offset[1]["id"], query)

        self.assertEqual(original()["content"], "abcdefg")
        self.assertEqual(original()["shown_bytes"], 7)
        obj.write_bytes(b"edited")
        with self.assertRaises(RequestError) as damaged:
            original()
        self.assertEqual(damaged.exception.code, "original_integrity_failed")
        obj.unlink()
        with self.assertRaises(RequestError) as absent:
            original()
        self.assertEqual(absent.exception.code, "original_unavailable")
        with self.assertRaises(RequestError):
            self.server.original(by_offset[0]["id"], dict(query, member="1"))
        with self.assertRaises(RequestError):
            self.server.original(by_offset[0]["id"], dict(query, uri="file:///other"))
        self.assertIsNone(
            self.server.detail(by_offset[1]["id"], {"snapshot": catalog.digest})["log_excerpt"]
        )
        self.assertTrue(all(row["log_excerpt"] is None for row in self.server.inputs({})["items"]))
        obj.write_bytes(data)
        with self.assertRaises(RequestError):
            original()
        self.publish(catalog)
        self.assertEqual(original()["content"], "abcdefg")
        late = by_offset[1]
        self.assertEqual(late["members"][0]["reference"], late_ref)
        self.assertEqual(late["members"][0]["byte_range"], {"offset": 11, "length": 7})
        self.assertEqual(late["source"], "reviewed/audit")
        self.assertEqual(
            {d["id"] for d in late["dispositions"]}, {"receipt-late", "preservation-late"}
        )
        proof = next(d for d in late["dispositions"] if d["kind"] == "preservation")
        self.assertEqual(
            (proof["code"], proof["original_event_id"], proof["reference"]["offset"]),
            ("late_evidence", "closed-event", 0),
        )
        for n in (0, 2, 3):
            self.assertEqual(by_offset[n]["dispositions"], [])
        for r in page["items"]:
            self.assertIsNone(r["event_id"])
            self.assertIsNone(r["processing_id"])
            self.assertIsNone(r["unit_id"])
            self.assertEqual(r["outputs"], [])
            with self.assertRaises(RequestError) as exc:
                self.server.preview(
                    dict(snapshot=catalog.digest, mode="historical", units=[r["id"]])
                )
            self.assertEqual(exc.exception.status, 409)
        self.assertEqual(self.server.inputs(dict(outcome="unmatched"))["items"], [])

    def test_background_reader_retry_is_bounded_and_requires_verified_graph(self):
        transient = ValueError("lifecycle_replay_archive_reader")
        with patch.object(self.server.stop, "wait", return_value=False):
            with patch(
                "management_archive_console.load_catalog", side_effect=[transient, self.catalog]
            ) as load:
                self.assertEqual(self.server.refresh(retry_reader=True), self.catalog.digest)
                self.assertEqual(load.call_count, 2)
                self.assertIsNone(self.server.failure)
            with patch("management_archive_console.load_catalog", side_effect=transient) as load:
                with self.assertRaises(RequestError):
                    self.server.refresh(retry_reader=True)
                self.assertEqual(load.call_count, 2)
                self.assertEqual(self.server.failure, "archive_unavailable")
            with patch(
                "management_archive_console.load_catalog",
                side_effect=ValueError("lifecycle_archive_evidence_digest"),
            ) as load:
                with self.assertRaises(RequestError):
                    self.server.refresh(retry_reader=True)
                self.assertEqual(load.call_count, 1)
                self.assertEqual(self.server.failure, "archive_integrity_failed")

    def test_rule_explanation_requires_matching_detection_and_original_plan(self):
        rule_yaml = "title: Inspect executable\n"
        revision = historical.sha(rule_yaml.encode())
        rule = dict(
            id="rule",
            revision=revision,
            yaml=rule_yaml,
            logsource={"product": "linux"},
            expression={"op": "integer", "field": "process.pid", "value": 31},
        )
        evaluator = "detectbridge-java/2.0.0"
        source_ref = dict(id="windows-security-4688-xml", version="1.0.0", sha256="e" * 64)
        profile_ref = dict(id="security", version="1.0.0", sha256="f" * 64)
        profile = dict(
            profile_ref,
            source=source_ref,
            fields=[
                dict(target="process.pid", capability="conditional", source_path="/NewProcessId"),
            ],
        )
        plan = historical.encoded(
            dict(evaluator=evaluator, rules=[rule], mapping_profiles=[profile])
        )
        attribution: dict = dict(
            evaluator=evaluator, compiler="compiler", selector="selector", enrichment="enrichment"
        )
        attribution.update(mapping_profile=profile_ref, source_contract=source_ref)
        match = dict(id="rule", revision=revision, detection_id="detection")
        common = dict(
            worker_id=WORKER,
            command_sha256="command",
            bundle_sha256=BUNDLE,
            revision=1,
            origin_incarnation="incarnation",
            plan_sha256=historical.sha(plan),
            compatibility_sha256="compat",
        )
        original = {k: source_ref[k] for k in ("id", "version")}
        meta = dict(
            run_id=RUN,
            evidence=[],
            source_contract=original,
            source=dict(namespace="synthetic", instance="host"),
            time=dict(basis="source"),
            processing={},
            assembly={},
        )
        event = {
            "@timestamp": "2020-01-01T00:00:00Z",
            "event": {"id": "event"},
            "process": {"pid": 31},
            "source_fields": {"NewProcessId": "0x1f", "ProcessId": "0x22"},
            "detectbridge": meta,
        }
        tagged = dict(
            common,
            kind="tagged",
            inner_key="tagged",
            output_id="tagged",
            document=dict(
                event=event,
                processing_id="proc",
                manifest=None,
                matches=[match],
                attribution=attribution,
                counts=dict(quality_skipped=0, evaluation_error=0, configuration_blocked=0),
            ),
        )
        detection = dict(
            common,
            kind="detection",
            inner_key="detection",
            output_id="det",
            document=dict(
                run_id=RUN,
                processing_id="proc",
                event_id="event",
                detection_id="detection",
                rule=rule,
                attribution=attribution,
            ),
        )
        header = dict(
            manifest=dict(
                common=dict(cluster_id="cluster", deployment_id="deployment", topics={}),
                workers=[],
                objects=[],
            ),
            heads={},
        )

        def inspect(outputs):
            wires = [
                dict(
                    topic="out",
                    offset=i,
                    partition=0,
                    topic_id="out-id",
                    timestamp=1000 + i,
                    value=base64.b64encode(historical.encoded(output)).decode(),
                )
                for i, output in enumerate(outputs)
            ]
            graph = dict(
                inputs={},
                outputs={("out", i): out for i, out in enumerate(outputs)},
                commands={},
                bundles={BUNDLE: {"plan": plan}},
            )
            catalog = project(header, wires, graph, "1" * 64)
            self.publish(catalog)
            summary = self.server.events({})["items"][0]
            self.assertNotIn("explanation", summary["matches"][0])
            self.assertNotIn("rule_yaml", json.dumps(summary))
            detail = self.server.detail(summary["id"], {"snapshot": catalog.digest})
            return detail["matches"][0]["explanation"], [
                o["matched_detection_id"] for o in detail["outputs"] if "matched_detection_id" in o
            ]

        proof, links = inspect([tagged, detection])
        self.assertEqual(links, ["detection"])
        self.assertEqual(proof["condition"]["observed"], 31)
        self.assertEqual(proof["rule_yaml"], rule_yaml)
        self.assertEqual(
            proof["condition"]["source_field"],
            dict(contract="windows-security-4688-xml", name="NewProcessId", value="0x1f"),
        )
        attribution["mapping_profile"] = dict(profile_ref, sha256="0" * 64)
        other_profile, _ = inspect([tagged, detection])
        self.assertNotIn("source_field", other_profile["condition"])
        attribution["mapping_profile"] = profile_ref
        for records in (
            [tagged],
            [tagged, detection, detection],
            [dict(tagged, plan_sha256="unrelated"), detection],
            [tagged, dict(detection, command_sha256="other-command")],
            [tagged, dict(detection, document=dict(detection["document"], event_id="other-event"))],
            [tagged, dict(detection, document=dict(detection["document"], attribution={}))],
        ):
            unlinked, links = inspect(records)
            self.assertEqual(links, [])
            self.assertEqual(unlinked["status"], "unavailable")
            self.assertNotIn("condition", unlinked)
            self.assertNotIn("rule_yaml", unlinked)

    def test_large_match_set_preserves_all_identities_under_detail_limit(self):
        row, unit, times = occurrence("large", 1)
        matches = [dict(id=str(i), revision=BUNDLE, detection_id=str(i)) for i in range(20)]
        row.update(matches=matches, assembly={"details": "x" * (historical.MIB - 16000)})
        proof = dict(
            status="recorded_match",
            condition={"op": "string", "expected": "a" * 512},
            rule_yaml_status="verified",
            rule_yaml="source" * 2200,
        )
        catalog = replace(
            self.catalog,
            items={"large": (row, unit, times)},
            explanations={("large", m["id"]): proof for m in matches},
        )
        self.publish(catalog)
        detail = self.server.detail("large", {"snapshot": catalog.digest})
        self.assertEqual([m["id"] for m in detail["matches"]], [m["id"] for m in matches])
        self.assertTrue(detail["explanations_limited"])
        self.assertEqual(detail["matches"][0]["explanation"]["rule_yaml_status"], "size_limit")
        self.assertNotIn("rule_yaml", detail["matches"][0]["explanation"])
        self.assertLessEqual(len(historical.encoded(detail)), historical.MIB - 8192)

    def test_cached_prefixes_share_a_total_projection_budget(self):
        from management_archive_console import LIMIT

        prefixes = ["1" * 64, "2" * 64, "3" * 64]
        for digest in prefixes:
            self.publish(replace(self.catalog, digest=digest, projection_bytes=LIMIT))
        with self.assertRaises(RequestError) as expired:
            self.server.catalog(prefixes[0])
        self.assertEqual(expired.exception.status, 410)
        self.assertEqual(self.server.catalog(prefixes[1])[0].digest, prefixes[1])

    def test_original_binary_range_digest_and_identity(self):
        from management_archive_console import original_object

        payload = b"\xff\x00\x01"
        digest = historical.sha(payload)
        (self.root / digest).write_bytes(payload)
        locator = dict(object_sha256=digest, evidence_sha256=digest)
        binary = original_object(self.root, locator)
        self.assertEqual(binary["encoding"], "base64")
        self.assertEqual(base64.b64decode(binary["content"]), payload)
        changes: list[dict] = [
            dict(byte_range={"offset": 1, "length": 4}),
            dict(evidence_sha256="b" * 64),
            dict(object_sha256="../anything"),
        ]
        for change in changes:
            with self.assertRaises(RequestError) as bad:
                original_object(self.root, dict(locator, **change))
            self.assertEqual(bad.exception.code, "original_integrity_failed")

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
