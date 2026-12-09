"""Closed operational projections allowed into the durable management audit."""

import re
from uuid import UUID


def _uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _check(valid):
    if not valid:
        raise ValueError("invalid_operation_progress")


def checked_progress(job, snapshot):
    """Reject unrecognized worker data and preserve a verified replay high-water mark."""
    _check(isinstance(snapshot, dict))
    if job["operation"] == "replay":
        _check(snapshot.keys() == {"mode", "run_id", "committed_units", "total_units"})
        mode = snapshot["mode"]
        committed, total = snapshot["committed_units"], snapshot["total_units"]
        _check(
            mode in ("historical", "current")
            and mode == job["arguments"]["mode"]
            and snapshot["run_id"] == job["id"]
            and type(committed) is int
            and type(total) is int
            and 0 <= committed <= total
            and (1 <= total <= 128 if mode == "historical" else 2 <= total <= 512)
        )
        previous = job["progress"]
        if previous is not None:
            _check(total == previous["total_units"])
            if committed < previous["committed_units"]:
                return previous
        return snapshot

    _check(job["operation"] in ("activate", "rollback"))
    _check(
        snapshot.keys()
        == {
            "deployment_id",
            "proposal_id",
            "bundle_sha256",
            "revision",
            "command_sha256",
            "publication",
            "state",
            "participants",
        }
    )
    people = snapshot["participants"]
    state = snapshot["state"]
    _check(
        all(
            _uuid(snapshot[k]) and snapshot[k] == job["arguments"][k]
            for k in ("deployment_id", "proposal_id")
        )
        and _digest(snapshot["command_sha256"])
        and _digest(snapshot["bundle_sha256"])
        and type(snapshot["revision"]) is int
        and 1 <= snapshot["revision"] <= 4096
        and snapshot["publication"] in ("broker_published", "adopted_pending")
        and state in ("pending", "partial", "converged", "rejected", "superseded")
        and isinstance(people, list)
        and (len(people) == 0 if state == "superseded" else 1 <= len(people) <= 16)
    )
    for person in people:
        _check(
            isinstance(person, dict)
            and person.keys() == {"worker_id", "incarnation", "durable", "rejected"}
            and _uuid(person["worker_id"])
            and _uuid(person["incarnation"])
            and type(person["durable"]) is bool
            and type(person["rejected"]) is bool
        )
    _check(len({p["worker_id"] for p in people}) == len(people))
    if state == "converged":
        _check(
            snapshot["publication"] == "broker_published"
            and all(p["durable"] and not p["rejected"] for p in people)
        )
    return snapshot


def completion_progress(job, result):
    if job["operation"] in ("activate", "rollback"):
        progress = checked_progress(job, result)
        _check(progress["state"] == "converged")
        return progress
    if job["operation"] == "replay":
        _check(
            isinstance(result, dict)
            and result.keys() == {"status", "mode", "run_id", "units"}
            and result["status"] == "complete"
        )
        return checked_progress(
            job,
            dict(
                mode=result["mode"],
                run_id=result["run_id"],
                committed_units=result["units"],
                total_units=result["units"],
            ),
        )
    return job["progress"]
