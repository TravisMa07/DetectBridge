"""Explain an archived match from its original compiled rule and normalized event."""

import hashlib
import re

from detection_mapping import MAPPING

# The supported operator and string semantics belong to this evaluator version.
EVALUATOR = "detectbridge-java/2.0.0"
FIELDS = frozenset(MAPPING.values())


def unavailable(reason):
    return {"status": "unavailable", "reason": reason}


def observed(field, event):
    value = event
    for part in field.split("."):
        if not isinstance(value, dict) or part not in value:
            return {"observed_status": "missing"}
        value = value[part]

    def scalar(item):
        return (
            item is None or type(item) is int or isinstance(item, str) and len(item.encode()) <= 512
        )

    def exact(item):
        # JavaScript cannot preserve larger integer literals in JSON numbers.
        return str(item) if type(item) is int and abs(item) > 2**53 - 1 else item

    if scalar(value):
        return {"observed_status": "present", "observed": exact(value)}
    if isinstance(value, list) and len(value) <= 16 and all(scalar(item) for item in value):
        return {"observed_status": "present", "observed": [exact(item) for item in value]}
    return {"observed_status": "withheld"}


def mapped_fields(profiles, attribution):
    """Bind producer field names to the exact compiled mapping recorded on the decision."""
    for profile in profiles:
        if profile["source"] == attribution.get("source_contract") and {
            k: profile[k] for k in ("id", "version", "sha256")
        } == attribution.get("mapping_profile"):
            return {
                field["target"]: (profile["source"]["id"], field)
                for field in profile["fields"]
                if field["capability"] != "unsupported"
            }
    return {}


def source_value(field, mapping, event):
    if field not in mapping:
        return {}
    contract, declaration = mapping[field]
    path = declaration.get("source_path", "")
    # Only expose bounded direct scalar fields declared by the recorded profile.
    if not re.fullmatch(r"/[a-zA-Z][a-zA-Z0-9_]{0,63}", path):
        return {}
    key = path[1:]
    value = event.get("source_fields", {}).get(key)
    if not isinstance(value, str) or not value or len(value.encode()) > 512:
        return {}
    return {"source_field": dict(name=key, value=value, contract=contract)}


def condition(node, event, truth, budget, mapping, depth=0):
    # A recorded true conjunction or false disjunction implies every child was visited.
    # A successful disjunction does not identify which alternative was evaluated.
    budget[0] -= 1
    if not isinstance(node, dict) or depth > 8 or budget[0] < 0:
        raise ValueError("The original condition exceeds the explanation display limit.")
    op = node.get("op")
    if op in ("and", "or", "not"):
        args = [node.get("arg")] if op == "not" else node.get("args")
        if not isinstance(args, list) or not args:
            raise ValueError("The archived logical operator is unsupported.")
        child_truth = "unproven"
        if op == "not":
            child_truth = {"true": "false", "false": "true", "unproven": "unproven"}[truth]
        elif len(args) == 1 or (op, truth) in {("and", "true"), ("or", "false")}:
            child_truth = truth
        return dict(
            op=op,
            truth=truth,
            children=[
                condition(child, event, child_truth, budget, mapping, depth + 1) for child in args
            ],
        )
    field = node.get("field")
    if not isinstance(field, str) or field not in FIELDS or op not in ("integer", "string"):
        raise ValueError("The archived operator or field is unsupported.")
    if op == "integer" and type(node.get("value")) is int:
        expected, comparison = str(node["value"]), "equals integer"
    elif op == "string":
        tokens = node.get("tokens")
        if not isinstance(tokens, list) or len(tokens) > 256:
            raise ValueError("The original string pattern exceeds the explanation display limit.")
        if not all(isinstance(token, dict) for token in tokens):
            raise ValueError("The archived string token is unsupported.")
        parts = []
        wildcard = any(t.get("kind") in ("any", "star") for t in tokens)
        for token in tokens:
            kind, text = token.get("kind"), token.get("text")
            if kind == "literal" and isinstance(text, str) and len(text) == 1:
                parts.append(("\\" if wildcard and text in "\\*?" else "") + text)
            elif kind in ("any", "star") and text == "":
                parts.append("?" if kind == "any" else "*")
            else:
                raise ValueError("The archived string token is unsupported.")
        expected = "".join(parts)
        comparison = (
            "matches wildcard (case-insensitive)" if wildcard else "equals (case-insensitive)"
        )
    else:
        raise ValueError("The archived integer operand is unsupported.")
    return dict(
        op=op,
        truth=truth,
        field=field,
        expected=expected,
        comparison=comparison,
        **observed(field, event),
        **source_value(field, mapping, event),
    )


def rule_source(rule):
    source = rule.get("yaml")
    logsource = rule.get("logsource", {})
    fields = {
        key: value
        for key, value in logsource.items()
        if key in {"product", "category", "service"}
        and isinstance(value, str)
        and len(value) <= 256
    }
    info = dict(logsource=fields, rule_yaml_status="unverified")
    if isinstance(source, str):
        data = source.encode()
        if hashlib.sha256(data).hexdigest() == rule.get("revision"):
            if len(data) <= 16 * 1024:
                info.update(rule_yaml_status="verified", rule_yaml=source)
            else:
                info["rule_yaml_status"] = "size_limit"
    return info


def explain(rule, event, evaluator, detection_verified, mapping=None):
    if not detection_verified:
        return unavailable("A unique matching detection output is unavailable.")
    if rule is None:
        return unavailable("The original compiled rule and revision are unavailable.")
    source = rule.get("source_details") or rule_source(rule)
    if evaluator != EVALUATOR or rule["evaluator"] != evaluator:
        return dict(unavailable("The archived evaluator version is unsupported."), **source)
    try:
        tree = condition(rule["expression"], event, "true", [48], mapping or {})
    except ValueError as error:
        return dict(unavailable(str(error)), **source)
    return {"status": "recorded_match", "condition": tree, **source}
