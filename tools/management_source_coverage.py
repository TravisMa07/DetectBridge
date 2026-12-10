"""Physical arrival and decision coverage over a verified, bounded archive prefix."""

import re
from typing import TypedDict

from management_api import RequestError


class Issue(TypedDict):
    events: int
    rules: int
    example: str | None


def source_coverage(catalog, query, failure):
    if set(query) - {"start", "end", "source", "run"} or not all(
        isinstance(query.get(k), str) and re.fullmatch(r"0|[1-9][0-9]{0,10}", query[k])
        for k in ("start", "end")
    ):
        raise RequestError(400, "invalid_coverage_query")
    start, end = (int(query[k]) for k in ("start", "end"))
    if not 0 < end - start <= 86400 or any(
        not isinstance(value, str) or not 0 < len(value) <= 1536 for value in query.values()
    ):
        raise RequestError(400, "invalid_coverage_query")
    source, run = query.get("source"), query.get("run")
    low, high = start * 1000, end * 1000
    sources = set()
    topics = set()
    latest_input = None
    inputs = decisions = 0
    undated = dict(inputs=0, decisions=0)
    latest_decision = None
    processing_time = None
    issues = {
        code: Issue(events=0, rules=0, example=None)
        for code in ("evaluation_error", "configuration_blocked", "quality_skipped")
    }
    examples: dict[str, tuple[int, str]] = {}

    for name, admitted_run, topic, clock in catalog.coverage_inputs:
        if run and run != admitted_run:
            continue
        sources.add(name)
        if source and source != name:
            continue
        # Even a silent window can have backlog measurements for these shared partitions.
        topics.add(topic)
        if clock < 0:
            undated["inputs"] += 1
        elif low <= clock < high:
            inputs += 1
            latest_input = clock if latest_input is None else max(clock, latest_input)

    for row, _, wires in catalog.items.values():
        if run and run != row["run"]:
            continue
        sources.add(row["source"])
        if source and source != row["source"]:
            continue
        # A rule's original timestamp and the timestamps of other physical outputs
        # cannot establish when this particular tagged decision appeared.
        tagged = next(
            (o["reference"] for o in row.get("outputs", ()) if o["kind"] == "tagged"), None
        )
        clock = (
            next(
                (t for offset, t in wires.get(tagged["topic"], ()) if offset == tagged["offset"]),
                -1,
            )
            if tagged
            else -1
        )
        if clock < 0:
            undated["decisions"] += 1
        if not low <= clock < high:
            continue
        decisions += 1
        candidate = (clock, row["id"])
        if latest_decision is None or candidate > latest_decision:
            latest_decision = candidate
            processing_time = row.get("pipeline_diagnostics", {}).get("clock", {}).get("processed")
        for code, issue in issues.items():
            count = row["counts"].get(code, 0)
            if count:
                issue["rules"] += count
                issue["events"] += 1
                if code not in examples or candidate > examples[code]:
                    examples[code] = candidate
                    issue["example"] = row["id"]

    return dict(
        start=start,
        end=end,
        snapshot=catalog.digest,
        observed_at=catalog.observed_at,
        deployment=catalog.deployment,
        status=failure or "verified",
        sources=sorted(sources)[:100],
        source_count=len(sources),
        inputs=inputs,
        latest_input_ms=latest_input,
        decisions=decisions,
        latest_decision=dict(
            at_ms=latest_decision[0], id=latest_decision[1], processed=processing_time
        )
        if latest_decision
        else None,
        issues=issues,
        undated=undated,
        partitions=[dict(topic=t, topic_id=catalog.topics[t]) for t in sorted(topics)],
    )
