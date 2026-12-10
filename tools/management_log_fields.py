"""Operator-facing ECS fields present in both tagged events and P13c projections."""

PROCESS = ("name", "pid", "executable", "command_line", "args", "working_directory")
GROUPS = {
    "event": ("kind", "category", "type", "code", "action", "outcome", "provider", "dataset"),
    "host": ("hostname", "name", "ip"),
    "user": ("name", "domain"),
    "process": PROCESS,
}
SEARCH_FIELDS = [f"{group}.{key}" for group, keys in GROUPS.items() for key in keys]
SEARCH_FIELDS += [f"process.parent.{key}" for key in PROCESS]


def selected(values, keys):
    if not isinstance(values, dict):
        return {}
    return {
        key: values[key]
        for key in keys
        if key in values
        and (values[key] is None or isinstance(values[key], (str, int, list)))
        and (not isinstance(values[key], list) or all(isinstance(v, str) for v in values[key]))
    }


def normalized_fields(document):
    groups = {name: selected(document.get(name), keys) for name, keys in GROUPS.items()}
    process = document.get("process")
    if isinstance(process, dict) and (parent := selected(process.get("parent"), PROCESS)):
        groups["process"]["parent"] = parent
    return {name: value for name, value in groups.items() if value}


def pipeline_diagnostics(document):
    """Bound the producer's quality findings and clocks for an occurrence detail."""

    def strings(group, keys):
        return {
            key: group[key]
            for key in keys
            if isinstance(group.get(key), str) and len(group[key]) <= 128
        }

    def group(key):
        value = document.get(key)
        return value if isinstance(value, dict) else {}

    quality = group("quality")
    clock = group("time")
    assembly = group("assembly")
    result = {
        **strings(quality, ("eligibility", "integrity")),
        **strings(assembly, ("closure",)),
        "clock": strings(
            clock, ("basis", "quality", "source_utc", "first_observed", "received", "processed")
        ),
    }
    findings = quality.get("diagnostics")
    if isinstance(findings, list):
        rows = []
        for item in findings[:24]:
            if isinstance(item, dict) and isinstance(item.get("code"), str):
                value = strings(item, ("code",))
                if value:
                    field = item.get("field")
                    if isinstance(field, str):
                        value["field"] = field if len(field) <= 256 else field[:255] + "…"
                    rows.append(value)
        result.update(findings=rows, findings_total=len(findings))
    return result
