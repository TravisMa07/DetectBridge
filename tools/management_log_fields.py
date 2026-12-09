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
        if isinstance(values.get(key), (str, int, list))
        and (not isinstance(values[key], list) or all(isinstance(v, str) for v in values[key]))
    }


def normalized_fields(document):
    groups = {name: selected(document.get(name), keys) for name, keys in GROUPS.items()}
    process = document.get("process")
    if isinstance(process, dict) and (parent := selected(process.get("parent"), PROCESS)):
        groups["process"]["parent"] = parent
    return {name: value for name, value in groups.items() if value}
