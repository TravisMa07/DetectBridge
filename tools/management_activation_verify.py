"""P17 operator qualification using the real two-worker controller and private job database."""

import time
import uuid

from lifecycle_runtime_cases import WORKERS, require


def run(q, harness):
    # Registered but stopped workers allow deterministic partial progress without
    # weakening or manipulating any Flink checkpoint or heartbeat deadlines.
    for worker in WORKERS:
        q.registrations.append(q.runtime.worker(worker))

    def args(proposal, head):
        return dict(
            deployment_id=proposal["deployment_id"],
            proposal_id=proposal["request_id"],
            expected_revision=head["revision"],
            expected_command_sha256=head["command_sha256"],
        )

    def inspect(job, expected_state):
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            harness.dispatch_once()
            job = harness.get(job["id"])
            progress = job["result"] if job["state"] == "succeeded" else job.get("progress")
            if progress and progress["state"] == expected_state and time.monotonic() <= deadline:
                actual = q.runtime.status()
                require(
                    (actual["command_sha256"], actual["revision"], actual["publication"])
                    == (progress["command_sha256"], progress["revision"], progress["publication"]),
                    "management_command_attribution",
                )
                require(
                    progress["participants"]
                    == [
                        {k: p[k] for k in ("worker_id", "incarnation", "durable", "rejected")}
                        for p in actual["participants"]
                    ],
                    "management_worker_attribution",
                )
                require(
                    (job["state"] == "succeeded") == actual["converged"],
                    "management_convergence_attribution",
                )
                return progress
            require(job["state"] in {"queued", "running"}, "management_unexpected_terminal")
            time.sleep(1)
        raise ValueError("lifecycle_qualification_timeout_management_activation")

    head = q.runtime.status()
    proposal = q.proposal("A")
    request = args(proposal, head)
    key = str(uuid.uuid4())
    job = harness.submit("activate", request, key)
    require(job["state"] == "queued" and q.runtime.status()["revision"] == 0, "management_queue")
    pending = inspect(job, "pending")
    require(
        pending["revision"] == 1 and not any(p["durable"] for p in pending["participants"]),
        "management_unstarted_obligations",
    )
    q.runtime.start(WORKERS[0])
    partial = inspect(job, "partial")
    require(
        [p["worker_id"] for p in partial["participants"] if p["durable"]] == [WORKERS[0]],
        "management_one_worker",
    )
    require(harness.submit("activate", request, key)["id"] == job["id"], "management_retry")
    q.runtime.start(WORKERS[1])
    active = inspect(job, "converged")
    require(
        pending["command_sha256"] == partial["command_sha256"] == active["command_sha256"]
        and active["bundle_sha256"] == q.bundles["A"]["manifest"]["bundle_sha256"],
        "management_activation_changed",
    )

    history = [
        row["progress"]["state"]
        for row in reversed(harness.audit())
        if row["job_id"] == job["id"] and row["progress"]
    ]
    require(history == ["pending", "partial", "converged"], "management_progress_history")

    # P15a can prepare B, but rollback is legal only after actual prior publication.
    not_published = q.proposal("B", "rollback")
    denied = harness.submit("rollback", args(not_published, active))
    harness.dispatch_once()
    refused_rollback = harness.get(denied["id"])
    require(
        refused_rollback["state"] == "failed"
        and refused_rollback["error"] == "activation_precondition_failed"
        and q.runtime.status()["command_sha256"] == active["command_sha256"],
        "management_unpublished_rollback",
    )
    proposal_b = q.proposal("B")
    stale = harness.submit("activate", args(proposal_b, head))
    harness.dispatch_once()
    refused = harness.get(stale["id"])
    require(
        refused["state"] == "failed"
        and refused["error"] == "activation_precondition_failed"
        and q.runtime.status()["command_sha256"] == active["command_sha256"],
        "management_stale_publication",
    )
    activated_b = inspect(harness.submit("activate", args(proposal_b, active)), "converged")
    rollback = q.proposal("A", "rollback")
    restored = inspect(harness.submit("rollback", args(rollback, activated_b)), "converged")
    require(
        activated_b["revision"] == 2
        and restored["revision"] == 3
        and activated_b["bundle_sha256"] == q.bundles["B"]["manifest"]["bundle_sha256"]
        and restored["bundle_sha256"] == active["bundle_sha256"]
        and len(
            {active["command_sha256"], activated_b["command_sha256"], restored["command_sha256"]}
        )
        == 3,
        "management_forward_rollback",
    )
    return dict(
        states=history,
        unpublished_rollback_failure=refused_rollback["error"],
        signed_command_sha256=[
            active["command_sha256"],
            activated_b["command_sha256"],
            restored["command_sha256"],
        ],
        signed_revisions=[1, 2, 3],
        partial_durable_workers=1,
        converged_workers=len(restored["participants"]),
        stale_failure=refused["error"],
    )
