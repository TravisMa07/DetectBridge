"""Submit a prepared P15 activation and report its verified participant obligations."""

import re
import subprocess
import uuid

from lifecycle_runtime import Runtime, runtime_binding
from lifecycle_runtime import RuntimeError as ControllerError
from management_store import OperationError, OperationPending


def activation_binding(runtime_root):
    """Bind dispatch to the verified authority, broker, topics and pinned executables."""
    runtime = Runtime(runtime_root)
    with runtime._locked():
        runtime._load()
        return runtime_binding(runtime._common())


def _uuid(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def validate_arguments(operation, args):
    if operation not in ("activate", "rollback") or not isinstance(args, dict):
        return False
    if set(args) != {
        "deployment_id",
        "proposal_id",
        "expected_revision",
        "expected_command_sha256",
    }:
        return False
    revision, digest = args["expected_revision"], args["expected_command_sha256"]
    return (
        _uuid(args["deployment_id"])
        and _uuid(args["proposal_id"])
        and type(revision) is int
        and 0 <= revision <= 4095
        and (
            digest is None
            if revision == 0
            else isinstance(digest, str) and bool(re.fullmatch("[0-9a-f]{64}", digest))
        )
    )


def _registrations(runtime, proposal, args):
    """Use the controller's registered assignments, or the exact vector already adopted."""
    with runtime._locked():
        runtime._load()
        history = runtime.state["publications"]
        existing = next((p for p in history if p["request_id"] == proposal["request_id"]), None)
        revision = existing["revision"] - 1 if existing else len(history)
        previous = history[revision - 1] if revision else None
        if args["expected_revision"] != revision or args["expected_command_sha256"] != (
            previous["command_sha256"] if previous else None
        ):
            raise OperationError("activation_precondition_failed")
        if existing:
            return existing["registrations"]
        # Initial activation must include all provisioned workers. Later activation
        # and rollback preserve the signed membership and its authorized run scopes.
        registrations = (
            previous["registrations"]
            if previous
            else sorted(runtime.state["workers"].values(), key=lambda item: item["worker_id"])
        )
        pairs = [{k: r[k] for k in ("worker_id", "incarnation")} for r in registrations]
        if proposal["participants"] != pairs:
            raise OperationError("activation_precondition_failed")
        return registrations


def _outcome(entry, status):
    same = (
        status["revision"] == entry["revision"]
        and status["command_sha256"] == entry["command_sha256"]
    )
    participants = (
        [
            {k: p[k] for k in ("worker_id", "incarnation", "durable", "rejected")}
            for p in status["participants"]
        ]
        if same
        else []
    )
    progress = dict(
        deployment_id=status["deployment_id"],
        proposal_id=entry["request_id"],
        bundle_sha256=entry["bundle_sha256"],
        revision=entry["revision"],
        command_sha256=entry["command_sha256"],
        publication="broker_published" if entry["receipt"] else "adopted_pending",
        participants=participants,
    )
    if not same:
        raise OperationError("activation_superseded", {**progress, "state": "superseded"})
    if any(p["rejected"] for p in participants):
        raise OperationError("activation_worker_rejected", {**progress, "state": "rejected"})
    if (
        entry["receipt"]
        and status["converged"]
        and participants
        and all(p["durable"] for p in participants)
    ):
        return {**progress, "state": "converged"}
    state = "partial" if any(p["durable"] for p in participants) else "pending"
    raise OperationPending({**progress, "state": state})


def advance_activation(candidate, runtime_root, operation, args):
    runtime = Runtime(runtime_root)
    if args["deployment_id"] != runtime.config["deployment_id"]:
        raise OperationError("activation_proposal_mismatch")
    with candidate._locked():
        candidate._load()
        record = candidate.requests.get(args["proposal_id"])
        if record is None:
            raise OperationError("activation_proposal_missing")
        proposal = record[1].get("command")
        if (
            not proposal
            or proposal["action"] != operation
            or proposal["deployment_id"] != args["deployment_id"]
            or proposal["authority_id"] != runtime.config["authority_id"]
        ):
            raise OperationError("activation_proposal_mismatch")
    registrations = _registrations(runtime, proposal, args)
    try:
        entry = runtime.publish(
            candidate,
            proposal,
            registrations,
            args["expected_revision"],
            args["expected_command_sha256"],
        )
    except ControllerError as exc:
        if str(exc) in {
            "lifecycle_runtime_candidate_not_staged",
            "lifecycle_runtime_rollback_history",
            "lifecycle_runtime_compatibility",
            "lifecycle_runtime_worker_registration",
            "lifecycle_runtime_publication_cas",
            "lifecycle_runtime_publication_pending",
            "lifecycle_runtime_proposal_membership",
            "lifecycle_runtime_adoption_conflict",
            "lifecycle_runtime_registration",
            "lifecycle_runtime_membership",
            "lifecycle_runtime_membership_order",
            "lifecycle_runtime_membership_unique",
            "lifecycle_runtime_run_order",
            "lifecycle_runtime_run_owner",
            "lifecycle_runtime_lifetime_run_limit",
            "lifecycle_runtime_deployment_run_limit",
            "lifecycle_runtime_publication_record_limit",
        }:
            raise OperationError("activation_precondition_failed") from None
        return _inspect_uncertainty(runtime, proposal["request_id"])
    except (OSError, subprocess.SubprocessError):
        return _inspect_uncertainty(runtime, proposal["request_id"])
    # Sealed signed commands remain identifiable after a later publication. Never
    # attribute that command's participant proofs to the superseded job.
    status = runtime.status()
    if status["revision"] == entry["revision"]:
        try:
            status = runtime.observe(limit=16)
        except (ControllerError, OSError, subprocess.SubprocessError):
            return _inspect_uncertainty(runtime, proposal["request_id"])
    return _outcome(entry, status)


def _inspect_uncertainty(runtime, request_id):
    with runtime._locked():
        runtime._load()
        entry = next(
            (p for p in runtime.state["publications"] if p["request_id"] == request_id), None
        )
        if entry:
            return _outcome(entry, runtime.status_locked())
    raise RuntimeError("activation_unavailable")
