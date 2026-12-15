"""Reproduce bounded P20 reports without starting or contacting any services."""

import hashlib
import json
import math
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".cache/capacity"
SECOND = 10**9
WINDOW = 20 * SECOND
STAGES = [
    "Windows XML",
    "Audit assembly",
    "Windows evaluation",
    "Recorded OpenSSH",
    "Recorded evaluation",
]


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def check(condition):
    if not condition:
        raise ValueError("invalid_capacity_evidence")


def number(x):
    check(type(x) is int and 0 <= x < 2**53)
    return x


def fingerprint(x):
    check(re.fullmatch("[0-9a-f]{64}", x))
    return x


def percentiles(samples):
    values = sorted(number(x) for x in samples)
    check(values and values[0] > 0)
    return [values[math.ceil(len(values) * p / 100) - 1] / 1e6 for p in (50, 95, 99)]


def summarize(point, start, n, prepare):
    check(
        set(point)
        == {
            "start",
            "requested",
            "offsets",
            "outputs",
            "documents",
            "sizes",
            "offered",
            "offer",
            "ack",
            "samples",
            "utc",
            "inputs",
            "readback",
        }
    )
    check(number(point["start"]) == start and number(point["requested"]) == n)
    end = start + n
    check(
        point["offsets"] == list(range(start, end))
        and all(type(o) is int for o in point["offsets"])
    )
    check(number(point["outputs"]) == 3 * end and number(point["documents"]) == 2 * end)
    check(len(point["sizes"]) == n and all(number(x) > 0 for x in point["sizes"]))
    offered = number(point["offered"])
    offer, ack = number(point["offer"]), number(point["ack"])
    check(offer <= ack and offered <= n)
    limited = offer > 100_000_000 or prepare > SECOND or offered != n
    previous = [[start, start], [start, start], [0, 0], [0, 0]]
    at = ack
    peak = memory = lag = 0
    missing = False
    drained = False
    check(0 < len(point["samples"]) <= 120)
    for sample in point["samples"]:
        check(set(sample) == {"at", "topics", "memory"})
        check(not drained and at < number(sample["at"]) <= 60 * SECOND)
        at = sample["at"]
        topics = sample["topics"]
        check(len(topics) == 4)
        if sample["memory"] is None:
            missing = True
        else:
            check(number(sample["memory"]) > 0)
            memory = max(memory, sample["memory"])
        pending = 0
        for i, pair in enumerate(topics):
            if pair is None:
                missing = True
                continue
            head, commit = pair
            check(previous[i][1] <= number(commit) <= number(head) <= (end if i < 2 else 0))
            check(previous[i][0] <= head)
            pending += head - commit
            previous[i] = [head, commit]
        peak = max(peak, pending)
        if at < WINDOW:
            lag = pending
        drained = topics == [[end, end], [end, end], [0, 0], [0, 0]]
    check(drained)
    status = "inconclusive" if missing or limited else "passed" if at < WINDOW else "late"
    return dict(
        n=n,
        status=status,
        generator_limited=limited,
        requested=n / 20,
        offered=offered / 20 if offer < WINDOW else 0,
        admitted=n / 20 if ack < WINDOW else 0,
        completed=n / 20 if at < WINDOW else 0,
        bytes=sum(point["sizes"]) / 20 if at < WINDOW else 0,
        latency=(at - offer) / SECOND,
        sink=(at - ack) / SECOND,
        memory=None if missing else memory / 2**20,
        peak=None if missing else peak,
        growth=None
        if missing or (at >= WINDOW and not any(s["at"] < WINDOW for s in point["samples"]))
        else lag,
        recovery=max(0, at - WINDOW) / SECOND,
        sha256=digest(point),
        inputs=fingerprint(point["inputs"]),
        readback=fingerprint(point["readback"]),
        utc=timestamp(point["utc"]),
        observations=len(point["samples"]),
        samples=point["samples"],
        offer_ns=offer,
        acknowledged_ns=ack,
        input_bytes=sum(point["sizes"]),
    )


def timestamp(value):
    check(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)", value))
    check(datetime.fromisoformat(value).utcoffset() == timedelta())
    return value


def report(run):
    check(
        set(run)
        == {
            "version",
            "profile",
            "docker_ram",
            "docker_cpus",
            "collector",
            "revision",
            "os",
            "cpu",
            "cores",
            "ram",
            "disk_free",
            "load",
            "docker",
            "java",
            "python",
            "plan",
            "jar",
            "rules",
            "bursts",
            "limits",
            "prepare_ns",
            "components",
            "completed",
        }
    )
    check(number(run["version"]) == 1 and run["profile"] in ("standard", "small-heap"))
    check(set(run["components"]) == {"catalog", "cases", "samples"})
    check(len(run["bursts"]) == 7 and len(run["rules"]) == 9)
    check(len({fingerprint(rev) for _, rev in run["rules"]}) == 9)
    check(len({name for name, _ in run["rules"] if re.fullmatch("[a-f0-9-]{36}", name)}) == 9)
    check(re.fullmatch("[a-f0-9]{40}", run["revision"]))
    start = 0
    points = []
    last = None
    for i, n in enumerate([1, 2, 8, 24, 2, 8, 24]):
        p = summarize(run["bursts"][i], start, n, number(run["prepare_ns"]))
        observed = datetime.fromisoformat(p["utc"])
        if last is not None:
            check((observed - last).total_seconds() >= 20)
        last = observed
        if i:
            points.append(dict(p, repeat=1 + (i - 1) // 3))
        else:
            check(p["status"] == "passed")
        start += n
    check(
        last is not None
        and (datetime.fromisoformat(timestamp(run["completed"])) - last).total_seconds() >= 20
    )
    components = []
    samples = run["components"]["samples"]
    check([s["stage"] for s in samples] == STAGES)
    for stage in samples:
        check(set(stage) == {"stage", "ns"})
        times = stage["ns"]
        check(len(times) == 100)
        components.append(
            dict(
                stage=stage["stage"],
                ms=percentiles(times),
                rates=[50 * SECOND / sum(s) for s in (times[:50], times[50:])],
                sha256=digest(stage),
            )
        )
    passed = [n for n in (2, 8, 24) if all(p["status"] == "passed" for p in points if p["n"] == n)]
    env = {k: run[k] for k in ("cpu", "os", "java", "python", "docker")}
    check(all(re.fullmatch(r"[a-zA-Z0-9 ._()+-]{1,128}", v) for v in env.values()))
    env.update(
        {
            k: number(run[k])
            for k in ("cores", "ram", "disk_free", "prepare_ns", "docker_ram", "docker_cpus")
        }
    )
    check(
        len(run["load"]) == 3
        and all(isinstance(v, (float, int)) and 0 <= v < 1e5 for v in run["load"])
    )
    limits = run["limits"]
    check(set(limits) == {"kafka", "jobmanager", "taskmanager", "opensearch", "writer"})
    for mem, cpu, image in limits.values():
        check(number(mem) > 0 and number(cpu) >= 0 and re.fullmatch("sha256:[0-9a-f]{64}", image))
    return dict(
        id=digest(run),
        completed=timestamp(run["completed"]),
        highest=max(passed, default=None),
        points=points,
        components=components,
        environment=dict(env, load=run["load"], profile=run["profile"]),
        identities=dict(
            revision=run["revision"],
            collector=fingerprint(run["collector"]),
            plan=fingerprint(run["plan"]),
            jar=fingerprint(run["jar"]),
            rules=run["rules"],
            limits=limits,
            catalog=fingerprint(run["components"]["catalog"]),
            cases=fingerprint(run["components"]["cases"]),
        ),
    )


def diagnostic(run):
    """Show verified prefixes locally. Never compute a passing load for a partial run."""
    check("completed" not in run and len(run["bursts"]) <= 7)
    result: dict = dict(status="incomplete", sha256=digest(run), reconciled=[], pending=None)
    start = 0
    steps = [1, 2, 8, 24, 2, 8, 24]
    for i, point in enumerate(run["bursts"]):
        n = steps[i]
        if "readback" not in point:
            check(i == len(run["bursts"]) - 1)
            samples = point["samples"]
            result["pending"] = dict(
                requested=n,
                acknowledged=len(point.get("offsets", [])),
                last_observation=samples[-1] if samples else None,
            )
            break
        result["reconciled"].append(
            dict(warmup=i == 0, **summarize(point, start, n, number(run["prepare_ns"])))
        )
        start += n
    return result


def load_private(path):
    from management_api import object_fields, secret

    raw = secret(path, maximum=256 * 1024)
    return json.loads(raw, object_pairs_hook=object_fields)


def read_run(path, expected=None):
    run = load_private(path)
    check(expected is None or digest(run) == expected)
    return report(run)


def approved():
    items = []
    ids = os.environ.get("DETECTBRIDGE_CAPACITY_RUNS", "").split()
    check(len(ids) <= 8)
    for key in dict.fromkeys(ids):
        fingerprint(key)
        try:
            items.append(read_run(ROOT / (key + ".json"), key))
        except FileNotFoundError:
            items.append(dict(id=key, error="unavailable"))
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
            RecursionError,
            OverflowError,
        ):
            items.append(dict(id=key, error="invalid or incomplete"))
    return dict(items=items)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("run", type=Path)
    cli.add_argument("--diagnose-partial", action="store_true")
    args = cli.parse_args()
    output = diagnostic(load_private(args.run)) if args.diagnose_partial else read_run(args.run)
    print(json.dumps(output, sort_keys=True, indent=2))
