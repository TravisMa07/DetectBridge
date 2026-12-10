"""Independent bounds and logical implications for original archived rule explanations."""

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from management_rule_explanation import explain

VERSION = "detectbridge-java/2.0.0"
SOURCE = "title: Test rule\nlogsource:\n  product: linux\n"


def matched(expr, event=None, **overrides):
    rule = dict(
        evaluator=VERSION,
        expression=expr,
        yaml=SOURCE,
        revision=hashlib.sha256(SOURCE.encode()).hexdigest(),
        logsource={"product": "linux", "category": "process_creation"},
    )
    rule.update(overrides)
    return explain(rule, event or {}, VERSION, True)


def literal_string(value):
    return dict(
        op="string",
        field="process.executable",
        tokens=[dict(kind="literal", text=ch) for ch in value],
    )


class ExplanationTests(unittest.TestCase):
    def test_bound_source_and_observed_original(self):
        proof = matched(
            literal_string("/usr/bin/whoami"), {"process": {"executable": "/usr/bin/WHOAMI"}}
        )
        self.assertEqual(proof["rule_yaml"], SOURCE)
        self.assertEqual(proof["rule_yaml_status"], "verified")
        self.assertEqual(proof["logsource"], {"category": "process_creation", "product": "linux"})
        self.assertEqual(
            proof["condition"],
            dict(
                op="string",
                field="process.executable",
                truth="true",
                expected="/usr/bin/whoami",
                observed="/usr/bin/WHOAMI",
                observed_status="present",
                comparison="equals (case-insensitive)",
            ),
        )
        missing = matched(literal_string("A"), revision="0" * 64)
        self.assertEqual(missing["rule_yaml_status"], "unverified")
        self.assertNotIn("rule_yaml", missing)
        large = "#" * 16385
        limited = matched(
            literal_string("A"), yaml=large, revision=hashlib.sha256(large.encode()).hexdigest()
        )
        self.assertEqual(limited["rule_yaml_status"], "size_limit")
        self.assertNotIn("rule_yaml", limited)

    def test_boolean_implications_and_short_circuit_uncertainty(self):
        a = literal_string("ſ")
        b = literal_string("s")
        leaf = dict(op="integer", field="process.pid", value=784)
        # A successful disjunction does not prove even a similarly spelled branch was visited.
        expr = dict(
            op="and",
            args=[
                dict(op="or", args=[a, b]),
                dict(op="not", arg=dict(op="or", args=[leaf, dict(op="not", arg=a)])),
            ],
        )
        tree = matched(expr, {"process": {"executable": "s", "pid": 34}})["condition"]
        conjunction, negation = tree["children"]
        self.assertEqual([n["truth"] for n in conjunction["children"]], ["unproven", "unproven"])
        alternatives = negation["children"][0]
        self.assertEqual(alternatives["truth"], "false")
        self.assertEqual([n["truth"] for n in alternatives["children"]], ["false", "false"])
        self.assertEqual(alternatives["children"][0]["observed"], 34)
        self.assertEqual(alternatives["children"][1]["children"][0]["truth"], "true")

    def test_precise_tokens_and_field_value_limits(self):
        expr = literal_string("*?")
        expr["tokens"].extend([dict(kind="any", text=""), dict(kind="star", text="")])
        result = matched(expr, {"process": {"executable": ["A", "B"]}})["condition"]
        self.assertEqual(result["expected"], r"\*\??*")
        self.assertEqual(result["comparison"], "matches wildcard (case-insensitive)")
        self.assertEqual(result["observed"], ["A", "B"])
        self.assertEqual(matched(expr)["condition"]["observed_status"], "missing")
        withheld = matched(expr, {"process": {"executable": "x" * 513}})["condition"]
        self.assertEqual(withheld["observed_status"], "withheld")
        self.assertNotIn("observed", withheld)
        literal = literal_string("*?")
        self.assertEqual(matched(literal)["condition"]["comparison"], "equals (case-insensitive)")
        number = 2**60 + 1
        huge = matched(
            dict(op="integer", field="process.pid", value=number), {"process": {"pid": number}}
        )
        self.assertEqual(huge["condition"]["observed"], str(number))
        self.assertEqual(huge["condition"]["expected"], str(number))

    def test_unsupported_versions_missing_detection_and_display_bounds(self):
        for expr in (
            dict(op="regex", field="process.executable"),
            literal_string("x" * 257),
            dict(op="and", args=[literal_string("x")] * 49),
            dict(op="integer", field="private.secret", value=9),
        ):
            proof = matched(expr, {"private": {"secret": "private value"}})
            self.assertEqual(proof["status"], "unavailable")
            self.assertNotIn("condition", proof)
            self.assertNotIn("private value", str(proof))
        unsupported = matched(literal_string("x"), evaluator="future")
        self.assertEqual(unsupported["status"], "unavailable")
        self.assertNotIn("condition", unsupported)
        for rule, proven in ((None, True), ({}, False)):
            result = explain(rule, {}, VERSION, proven)
            self.assertEqual(result["status"], "unavailable")
            self.assertNotIn("rule_yaml", result)
