"""Independent conditions, exact revisions and projection limits for the P13 console reader."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from management_search_plan import SearchPlan


def sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class SearchPlanTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "plan"
        self.path.touch(mode=0o600)
        yaml_path = (
            Path(__file__).resolve().parents[2]
            / "packages/linux-adapters/fixtures/rules/image-match.yml"
        )
        source_yaml = yaml_path.read_text()
        self.rule: dict[str, Any] = dict(
            id="72000000-0000-4000-8000-000000000001",
            revision=hashlib.sha256(source_yaml.encode()).hexdigest(),
            expression=dict(
                op="string",
                field="process.executable",
                tokens=[dict(kind="literal", text=i) for i in "/usr/bin/whoami"],
            ),
            yaml=source_yaml,
            logsource=dict(product="linux", category="process_creation"),
        )
        source = dict(id="source", version="1")
        mapping = dict(id="mapping", version="1", source=dict(**source, sha256=sha(source)))
        mapping["sha256"] = sha(mapping)
        self.plan = dict(
            version="2.0.0",
            compiler="detectbridge/2.0.0",
            evaluator="detectbridge-java/2.0.0",
            mapping_version="source-mappings/1.0.0",
            sources=[source],
            mapping_profiles=[mapping],
            rules=[self.rule],
        )
        self.plan["bundle_sha256"] = sha(self.plan)
        self.path.write_text(json.dumps(self.plan))
        self.versions = dict(
            bundle_sha256=self.plan["bundle_sha256"],
            compiler=self.plan["compiler"],
            evaluator=self.plan["evaluator"],
            mapping_version=self.plan["mapping_version"],
            selector="source-index/1.0.0",
            source_contract="source/1",
            source_sha256=sha(source),
            mapping_profile="mapping/1",
            mapping_sha256=mapping["sha256"],
            mapping="mapping/1",
        )
        process = "sha256:" + "0" * 64
        self.match = dict(
            id=self.rule["id"],
            revision=self.rule["revision"],
            detection_id="sha256:"
            + sha(
                ["detectbridge.p13.detection/1", process, self.rule["id"], self.rule["revision"]]
            ),
        )
        self.row = dict(
            processing_id=process,
            matches=[self.match],
            normalized=dict(process=dict(executable="/usr/bin/whoami")),
        )

    def test_exact_original_and_partial_projection(self):
        plan = SearchPlan(self.path)
        item = plan.matches(self.row, self.versions)[0]
        self.assertEqual(item["title"], "Synthetic P12 whoami image")
        self.assertEqual(item["explanation"]["condition"]["expected"], "/usr/bin/whoami")
        self.assertEqual(item["explanation"]["condition"]["observed"], "/usr/bin/whoami")
        missing = plan.matches(dict(self.row, normalized={}), self.versions)[0]["explanation"]
        self.assertEqual(missing["status"], "unavailable")
        self.assertNotIn("condition", missing)
        self.assertEqual(missing["rule_yaml"], self.rule["yaml"])
        self.assertEqual(missing["logsource"], self.rule["logsource"])

    def test_unrelated_or_unverifiable_match(self):
        plan = SearchPlan(self.path)
        for key in self.versions:
            with self.subTest(key=key):
                result = plan.matches(self.row, dict(self.versions, **{key: "other"}))[0]
                self.assertEqual(result["detection_id"], self.match["detection_id"])
                self.assertNotIn("rule_yaml", result["explanation"])
                self.assertEqual(result["explanation"]["status"], "unavailable")
        self.match["revision"] = "b" * 64
        item = plan.matches(self.row, self.versions)[0]
        self.assertNotIn("condition", item["explanation"])
        self.assertIsNone(item["title"])

    def test_declared_digest_and_yaml_are_independently_checked(self):
        self.rule["yaml"] += "# changed\n"
        self.path.write_text(json.dumps(self.plan))
        with self.assertRaisesRegex(ValueError, "search_plan_mismatch"):
            SearchPlan(self.path)
        del self.plan["bundle_sha256"]
        self.plan["bundle_sha256"] = sha(self.plan)
        self.path.write_text(json.dumps(self.plan))
        with self.assertRaisesRegex(ValueError, "search_rule_mismatch"):
            SearchPlan(self.path)
