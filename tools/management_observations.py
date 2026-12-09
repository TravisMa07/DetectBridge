"""Record P16 offsets off the HTTP request path and summarize scoped observations."""

import time
from typing import Any


def collect(runtime, store, once=False):
    while True:
        started = time.monotonic()
        try:
            status = runtime.preservation_status(0)
            broker = status["broker"]
            sample = {
                name: dict(
                    topic_id=broker["topics"][name]["id"],
                    cluster_id=broker["cluster_id"],
                    deployment_id=runtime.config["deployment_id"],
                    binding=status["binding"],
                    end=broker["topics"][name]["end"],
                    head=head,
                )
                for name, head in status["heads"].items()
            }
        except Exception:
            # A failed inspection is a durable gap. Keep deployment diagnostics private.
            sample = None
        store.record_observation(int(time.time()), sample)
        if once:
            if sample is None:
                raise ValueError("archive_observation_failed")
            return sample
        time.sleep(max(0, 15 - (time.monotonic() - started)))


def series(rows, start, end, now, topic):
    """At most 96 buckets per topic. Preserve extrema and their real observation times."""
    width = max(15, (end - start + 95) // 96)
    prior: dict[tuple, tuple[int, int]] = {}
    buckets: dict[tuple, dict[str, Any]] = {}
    last = None
    for entry in rows:
        at, sample = entry["observed_at"], entry["sample"]
        if sample is None:
            prior.clear()
            continue
        for name, value in sample.items():
            if topic and name != topic:
                continue
            key = (name, value["binding"], value["topic_id"], value["cluster_id"])
            last = at
            if at < start:
                prior[key] = (at, value["end"])
                continue
            bucket = (key, (at - start) // width)
            count = value["end"] - value["head"]
            point = buckets.setdefault(
                bucket,
                dict(
                    topic=name,
                    topic_id=value["topic_id"],
                    deployment_id=value["deployment_id"],
                    partition=0,
                    start=start + bucket[1] * width,
                    end=min(end, start + (bucket[1] + 1) * width),
                    peak=count,
                    peak_at=at,
                    offset_start=value["head"],
                    offset_end=value["end"],
                    arrivals=None,
                    arrival_start=None,
                    arrival_end=None,
                    coverage_complete=True,
                ),
            )
            previous = prior.get(key)
            if (
                previous
                and start <= previous[0]
                and 0 < at - previous[0] <= 45
                and value["end"] >= previous[1]
            ):
                if point["arrival_start"] is None:
                    point["arrival_start"] = previous[0]
                point["arrival_end"] = at
                point["arrivals"] = (point["arrivals"] or 0) + value["end"] - previous[1]
            else:
                point["coverage_complete"] = False
            if count > point["peak"]:
                point.update(
                    peak=count, peak_at=at, offset_start=value["head"], offset_end=value["end"]
                )
            point.update(backlog=count, observed_at=at)
            prior[key] = (at, value["end"])
    failed = bool(rows and rows[-1]["sample"] is None)
    status = "unavailable" if failed else "unknown"
    if last is not None and not failed:
        status = "stale" if min(now, end) - last > 45 else "observed"
    return dict(status=status, last_observed_at=last, points=list(buckets.values()))
