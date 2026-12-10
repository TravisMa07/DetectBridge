"""Bind an explicitly provisioned P13 compiled plan to a tagged search projection."""

import hashlib
import json
from pathlib import Path

import yaml
from management_api import object_fields, secret
from management_rule_explanation import EVALUATOR, explain, unavailable


def digest(value):
    data = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(data.encode()).hexdigest()


def versioned(item):
    return item["id"] + "/" + item["version"]


class SearchPlan:
    def __init__(self, filename):
        path = Path(filename)
        if not path.is_absolute():
            raise ValueError("absolute_search_plan_required")
        plan = json.loads(secret(path, maximum=4 * 1024 * 1024), object_pairs_hook=object_fields)
        self.bundle = plan.pop("bundle_sha256")
        if (
            plan["version"] != "2.0.0"
            or plan["evaluator"] != EVALUATOR
            or digest(plan) != self.bundle
        ):
            raise ValueError("search_plan_mismatch")
        self.versions = {k: plan[k] for k in ("compiler", "evaluator", "mapping_version")}
        self.versions.update(bundle_sha256=self.bundle, selector="source-index/1.0.0")
        sources = {versioned(s): digest(s) for s in plan["sources"]}
        self.profiles = set()
        for mapping in plan["mapping_profiles"]:
            source = mapping["source"]
            ref = versioned(source)
            mapped = versioned(mapping)
            checksum = digest({k: v for k, v in mapping.items() if k != "sha256"})
            if sources[ref] != source["sha256"] or checksum != mapping["sha256"]:
                raise ValueError("search_mapping_mismatch")
            self.profiles.add((ref, source["sha256"], mapped, checksum, mapped))
        self.rules = {}
        ids = set()
        for rule in plan["rules"]:
            identity, revision = rule["id"], rule["revision"]
            if identity in ids or hashlib.sha256(rule["yaml"].encode()).hexdigest() != revision:
                raise ValueError("search_rule_mismatch")
            ids.add(identity)
            title = yaml.safe_load(rule["yaml"]).get("title")
            self.rules[(identity, revision)] = dict(
                expression=rule["expression"],
                evaluator=EVALUATOR,
                title=title[:256] if isinstance(title, str) else None,
                yaml=rule["yaml"],
                revision=revision,
                logsource=rule["logsource"],
            )

    def matches(self, row, versions):
        profile = tuple(
            versions.get(k)
            for k in (
                "source_contract",
                "source_sha256",
                "mapping_profile",
                "mapping_sha256",
                "mapping",
            )
        )
        compatible = (
            all(versions.get(k) == v for k, v in self.versions.items()) and profile in self.profiles
        )
        result = []
        remaining = 256 * 1024
        for match in row["matches"]:
            rule = self.rules.get((match["id"], match["revision"]))
            detection = "sha256:" + digest(
                [
                    "detectbridge.p13.detection/1",
                    row["processing_id"],
                    match["id"],
                    match["revision"],
                ]
            )
            explanation = unavailable(
                "The configured plan does not match this projection’s original processing versions."
            )
            if compatible:
                if detection != match["detection_id"]:
                    explanation = unavailable(
                        "The recorded match has an inconsistent detection reference."
                    )
                elif rule is None:
                    explanation = unavailable(
                        "The recorded rule ID and revision are absent from the configured plan."
                    )
                elif remaining <= 0:
                    explanation = unavailable("The explanation exceeds the event display limit.")
                else:
                    explanation = explain(rule, row["normalized"], versions["evaluator"], True)
                    tree = explanation.get("condition")
                    if tree and not projected_values(tree):
                        explanation.pop("condition")
                        explanation.update(
                            unavailable(
                                "The projected event omits a field needed to explain this recorded rule."
                            )
                        )
                    size = len(json.dumps(explanation).encode())
                    remaining -= size
                    if remaining < 0:
                        explanation = unavailable(
                            "The explanation exceeds the event display limit."
                        )
            result.append(
                dict(
                    match,
                    title=rule["title"]
                    if rule and compatible and detection == match["detection_id"]
                    else None,
                    explanation=explanation,
                )
            )
        return result


def projected_values(node):
    if "children" in node:
        return all(projected_values(child) for child in node["children"])
    return node.get("observed_status") == "present"
