"""P18 browser acceptance against PostgreSQL, the worker and the retained Java evaluator."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lifecycle_validation as v
import test_lifecycle as fixture_module
from lifecycle import Store
from management_browser_verify import browser
from management_qualification import management_harness, private_file
from test_lifecycle import AUTHORITY, FIXTURES, JAR


@unittest.skipUnless(
    os.environ.get("DETECTBRIDGE_BROWSER_REQUIRED"), "requires browser qualification"
)
class AdminBrowserTests(unittest.TestCase):
    def test_operator_workflow(self):
        Fixture = fixture_module.LifecycleTests
        Fixture.setUpClass()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            inbox = root / "inputs"
            inbox.mkdir(mode=0o700)
            store = Store.initialize(root / "store", AUTHORITY, JAR, Fixture.manifest["profile"])

            def install(data):
                key = v.sha(data)
                path = inbox / (key + ".json")
                path.touch(mode=0o600)
                path.write_bytes(data)
                return key

            plan = install(Fixture.plan_bytes)
            missing = install(v.encoded({**Fixture.plan, "mapping_profiles": []}))
            incompatible = json.loads(Fixture.plan_bytes)
            incompatible["mapping_profiles"][0]["version"] = "9.0.0"
            other = install(v.encoded(incompatible))
            suite = (FIXTURES / "cases.json").read_bytes()
            passing = install(suite)
            bad = json.loads(suite)
            bad["cases"][0]["event"] = bad["cases"][1]["event"]
            failing = install(v.encoded(bad))
            catalog = root / "reviewed.json"
            target = Fixture.manifest["bundle_sha256"]
            private_file(
                catalog,
                json.dumps(
                    [
                        dict(kind="plan", name="Security 4688 plan", revision="v1", digest=plan),
                        dict(
                            kind="candidate",
                            name="Security 4688 candidate",
                            revision="v1",
                            digest=target,
                        ),
                        dict(
                            kind="suite", name="Security 4688 cases", revision="v1", digest=passing
                        ),
                    ]
                ),
            )
            with management_harness(store, reviewed_catalog=catalog) as h, browser(h) as ui:
                ui("link", label="Sources & rules")
                h.worker_command.extend(["--admin-inbox", str(inbox)])

                def run(label, outcome):
                    job = ui("job", label=label)
                    h.dispatch_once()
                    ui("text", text=outcome)
                    return h.get(job)

                self.assertEqual(ui("deniedMutation"), 401)
                self.assertEqual(h.audit(), [])
                self.assertEqual(store.status()["records"], 0)
                ui("press", label="Inspect source")
                ui("alert", text="Enter a 64-character")
                for key, error in [(missing, "mapping missing"), (other, "profile incompatible")]:
                    ui("input", label="Reviewed plan SHA-256", value=key)
                    run("Inspect source", error)
                ui("press", label="Browse reviewed plans")
                self.assertIn(
                    "Security 4688 plan · v1", ui("select", label="Reviewed plan", value=plan)
                )
                run("Inspect source", "profile_compatible")
                ui("drop")
                ui("press", label="Import candidate")
                ui("alert", text="Failed to fetch")
                uncertain = h.store.list_jobs()[0]["id"]
                ui("reload")
                ui("login", token=h.token)
                imported = run("Retry outstanding submission", "imported")
                self.assertEqual(imported["id"], uncertain)
                self.assertEqual(
                    sum(j["operation"] == "import_candidate" for j in h.store.list_jobs()), 1
                )
                target = Fixture.manifest["bundle_sha256"]
                self.assertEqual(imported["result"]["bundle_sha256"], target)
                self.assertEqual(
                    (store.root / "bundles" / target / "plan.json").read_bytes(), Fixture.plan_bytes
                )
                ui("press", label="Browse reviewed candidates")
                self.assertIn(
                    "Security 4688 candidate · v1",
                    ui("select", label="Reviewed candidate", value=target),
                )
                run("Validate", "validated")
                ui("input", label="Reviewed sample suite SHA-256", value=failing)
                run("Run samples", "Sample report · Failed")
                run("Stage", "candidate precondition failed")
                ui("press", label="Browse reviewed suites")
                self.assertIn(
                    "Security 4688 cases · v1", ui("select", label="Reviewed suite", value=passing)
                )
                report = run("Run samples", "Sample report · Passed")["result"]["report"]
                self.assertTrue(all(c["category"] == "ok" for c in report["cases"]))
                self.assertEqual(report["evaluator_sha256"], v.PIN)
                job = run("Stage", "staged")
                self.assertEqual(store.status()["preparation_revision"], 0)
                ui("reload")
                ui("login", token=h.token)
                ui("text", text=job["id"], exact=True)
                ui("text", text="staged", exact=True)
                # Rotate the real credential while the tab still holds its previous bearer.
                import secrets

                credential = Path(
                    h.worker_command[h.worker_command.index("--dsn-file") + 1]
                ).with_name("credential")
                replacement = credential.with_suffix(".new")
                token = secrets.token_hex(32)
                private_file(replacement, token)
                replacement.replace(credential)
                before = len(h.store.list_jobs())
                ui("press", label="Stage")
                ui("alert", text="Credential expired")
                self.assertEqual(len(h.store.list_jobs()), before)
                ui("login", token=token)
                ui("text", text=job["id"], exact=True)

    def test_console_paging_navigation_and_observation_states(self):
        """Synthetic catalog and observation facts through the production listener and Chromium."""
        from datetime import UTC, datetime
        from time import time
        from unittest.mock import patch

        from management_archive_console import ArchiveConsole, Catalog, display_original

        Fixture = fixture_module.LifecycleTests
        Fixture.setUpClass()
        now = int(time())
        topic = "fixture-input"
        run = "715b0000-0000-4000-8000-000000000110"
        worker = "715b0000-0000-4000-8000-000000000001"
        source = "reviewed/synthetic"
        observed = dict(
            topic_id="fixture-topic",
            cluster_id="fixture-cluster",
            deployment_id=worker,
            binding="a" * 64,
            end=40,
            head=40,
        )

        late_line = "type=EOE msg=audit(1767225600.000:100)"

        xml = '<Event><EventData><Data Name="SubjectUserName">ALICE</Data><Data Name="TargetUserName">Bob</Data></EventData></Event>'
        xml_member = dict(
            record_id="record-4",
            evidence_sha256=v.sha(xml.encode()),
            reference=dict(topic=topic, partition=0, offset=4),
        )

        def catalog(prefix, keys):
            items: dict[str, tuple[dict, None, dict]] = {}
            for n in keys:
                identity = f"{n:064x}"
                row: dict = dict(
                    id=identity,
                    unit_id=identity,
                    event_id="sha256:" + identity,
                    processing_id="sha256:" + identity,
                    source=source,
                    time="2026-01-01T00:00:00Z",
                    run=run,
                    worker=worker,
                    arrival_time=None,
                    counts=dict(
                        matched=1,
                        unmatched=0,
                        inapplicable=1,
                        quality_skipped=0,
                        configuration_blocked=0,
                        evaluation_error=0,
                    ),
                    matches=[
                        dict(id="test-rule", revision="b" * 64, detection_id="sha256:" + identity)
                    ],
                    revision=1,
                    bundle_sha256="b" * 64,
                    availability="verified",
                    kind="windows",
                    members=[
                        dict(record_id=f"record-{n}", evidence_sha256="a" * 64, reference=None)
                    ],
                    versions=dict(parser="reviewed/1"),
                    command_sha256="a" * 64,
                    assembly=dict(mode="standalone"),
                    time_basis="source",
                )
                if n == 4:
                    row.update(members=[xml_member], linked_member_indices=[0])

                    # A display fixture with alternatives and negation. The recorded match
                    # alone does not establish which alternative was used by the evaluator.
                    def predicate(field, expected, observed, status, truth):
                        return dict(
                            op="string",
                            comparison="equals (case-insensitive)",
                            field=field,
                            expected=expected,
                            observed=observed,
                            observed_status=status,
                            truth=truth,
                        )

                    row["matches"][0].update(
                        title="Synthetic account activity",
                        explanation=dict(
                            status="recorded_match",
                            logsource={"product": "windows", "category": "process_creation"},
                            rule_yaml_status="verified",
                            rule_yaml="title: Synthetic account activity\ndetection:\n  principal:\n    User: Alice\n",
                            condition=dict(
                                op="and",
                                truth="true",
                                children=[
                                    dict(
                                        predicate("user.name", "Alice", "ALICE", "present", "true"),
                                        source_field=dict(
                                            name="SubjectUserName",
                                            value="ALICE",
                                            contract="windows-security-4688-xml",
                                        ),
                                    ),
                                    dict(
                                        op="or",
                                        truth="true",
                                        children=[
                                            dict(
                                                predicate(
                                                    "process.name",
                                                    "task*",
                                                    ["task-a", "task-b"],
                                                    "present",
                                                    "unproven",
                                                ),
                                                comparison="matches wildcard (case-insensitive)",
                                            ),
                                            dict(
                                                op="not",
                                                truth="unproven",
                                                children=[
                                                    predicate(
                                                        "host.name",
                                                        "lab",
                                                        None,
                                                        "missing",
                                                        "unproven",
                                                    )
                                                ],
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ),
                    )
                    row["counts"]["matched"] = 2
                    row["matches"].append(
                        dict(
                            id="test-rule-2",
                            revision="c" * 64,
                            detection_id="sha256:" + "e" * 64,
                            title="Second recorded rule",
                            explanation=dict(
                                status="unavailable",
                                reason="The original detection output is unavailable.",
                            ),
                        )
                    )
                if n in (5, 6):
                    # P13c windows_skipped and auth_negative count predictions.
                    row["counts"] = dict(
                        matched=0,
                        unmatched=int(n == 6),
                        inapplicable=6 if n == 5 else 8,
                        quality_skipped=3 if n == 5 else 0,
                        configuration_blocked=0,
                        evaluation_error=0,
                    )
                    row["matches"] = []
                    if n == 5:
                        row["availability"] = "original_unavailable"
                items[identity] = (row, None, {})
            member = dict(
                record_id="synthetic-late",
                evidence_sha256=v.sha(late_line.encode()),
                reference=dict(topic=topic, partition=0, offset=7),
            )
            late: dict = dict(
                id="7" * 64,
                unit_id=None,
                event_id=None,
                processing_id=None,
                kind="retained input",
                run=run,
                worker=worker,
                source=source,
                time=None,
                arrival_time="2026-01-01T00:01:00Z",
                counts={},
                matches=[],
                availability="decision_unavailable",
                log_excerpt=late_line,
                members=[member],
                dispositions=[dict(kind="preservation", code="late_evidence")],
            )
            proofs = {
                (key, match["detection_id"]): match.pop("explanation")
                for key, (item, _, _) in items.items()
                for match in item["matches"]
                if "explanation" in match
            }
            return Catalog(
                prefix,
                worker,
                items,
                now,
                (),
                {topic: 40},
                {topic: "fixture-topic"},
                {late["id"]: (late, None, {})},
                {
                    (topic, 4): (
                        xml_member,
                        display_original(xml.encode(), xml_member["evidence_sha256"]),
                    ),
                    (topic, 7): (
                        member,
                        display_original(late_line.encode(), member["evidence_sha256"]),
                    ),
                },
                explanations=proofs,
            )

        archive = ArchiveConsole(None)
        before = catalog("1" * 64, [1, 3, 4, 5, 6])
        after = catalog("2" * 64, [1, 2, 3, 4, 5, 6])

        def install(snapshot):
            with patch("management_archive_console.load_catalog", return_value=snapshot):
                archive.refresh()

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            store = Store.initialize(folder / "store", AUTHORITY, JAR, Fixture.manifest["profile"])
            install(before)
            with management_harness(store, archive=archive) as h:
                # Persist a stale sample. Other states are subsequent observations for this fixture.
                h.store.record_observation(now - 100, {topic: observed})
                with browser(h) as ui:
                    ui("text", text="Log explorer", exact=True)
                    ui("link", label="Retained inputs")
                    ui("link", label=late_line)
                    ui("undecided", expected=late_line)
                    ui("link", label="Evaluated events")
                    ui("link", label="Overview")
                    ui("text", text="Stale observations", exact=True)
                    h.store.record_observation(now - 47, {topic: observed})
                    h.store.record_observation(now - 30, {topic: observed})
                    ui("press", label="Refresh observations")
                    ui("text", text="Observed", exact=True)
                    ui("quiet", start=now - 47, end=now - 30)
                    h.store.record_observation(now - 10, None)
                    ui("press", label="Refresh observations")
                    ui("text", text="Observation failed", exact=True)
                    with patch.object(h.store, "observations", side_effect=ConnectionError):
                        ui("press", label="Refresh observations")
                        ui("text", text="Management query failed.")
                    ui("link", label="Events & detections")
                    ui("select", label="Page size", value="2")
                    ui("input", label="Source", value=source)
                    ui("input", label="Original run", value=run)
                    ui("input", label="Matched rule ID", value="test-rule")
                    ui("select", label="Recorded outcome", value="matched")
                    ui("input", label="From (UTC)", value="2026-01-01T00:00:00")
                    ui("input", label="Until (UTC, exclusive)", value="2026-01-01T01:00:00")
                    ui("press", label="Apply filters")
                    first = ui("timeline")

                    def keys(page):
                        return [int(x["id"], 16) for x in page["rows"]]

                    self.assertEqual(keys(first), [1, 3])
                    install(after)
                    ui("link", label="Next page")
                    second = ui("timeline")
                    self.assertEqual(keys(second), [4])
                    ui("link", label=second["rows"][0]["event"])
                    ui("text", text="Processing trace", exact=True)
                    ui("ruleExplanation")
                    ui("link", label="Sources & rules")
                    ui("back")
                    ui("text", text="Processing trace", exact=True)
                    restored = ui("timeline")
                    for key in (
                        "cursor",
                        "snapshot",
                        "run",
                        "source",
                        "rule",
                        "outcome",
                        "start",
                        "end",
                    ):
                        self.assertEqual(restored["query"][key], second["query"][key])
                    self.assertEqual(restored["query"]["event"], second["rows"][0]["id"])
                    self.assertEqual(
                        int(restored["query"]["start"]),
                        int(datetime(2026, 1, 1, tzinfo=UTC).timestamp()),
                    )
                    ui("press", label="Refresh timeline")
                    fresh = ui("timeline")
                    self.assertEqual(keys(fresh), [1, 2])
                    self.assertEqual(fresh["query"]["snapshot"], after.digest)
                    ui("input", label="Matched rule ID", value="")
                    for outcome, n, counts in (
                        ("quality_skipped", 5, ["quality skipped · 3", "unmatched · 0"]),
                        ("unmatched", 6, ["unmatched · 1", "quality skipped · 0"]),
                    ):
                        ui("select", label="Recorded outcome", value=outcome)
                        ui("press", label="Apply filters")
                        events = ui("timeline")
                        self.assertEqual(keys(events), [n])
                        ui("link", label=events["rows"][0]["event"])
                        for count in counts:
                            ui("text", text=count, exact=True)
                        if n == 5:
                            ui("text", text="original unavailable", exact=True)
                            ui("text", text="record-5", exact=True)
                        ui("link", label="Close trace")
