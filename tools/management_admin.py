"""Authenticated administration jobs against the existing private lifecycle owners."""

import os
import re
import stat
import tempfile
from pathlib import Path

import lifecycle_validation as validation
from lifecycle import disjoint, path_safe, read, regular
from management_activation import validate_arguments
from management_store import OperationError

FIELDS = {
    "inspect_source": {"plan_sha256"},
    "import_candidate": {"plan_sha256"},
    "test_candidate": {"bundle_sha256", "suite_sha256"},
    "stage_candidate": {"bundle_sha256"},
    "inspect_candidate": {"bundle_sha256"},
    "prepare_candidate": {
        "bundle_sha256",
        "action",
        "deployment_id",
        "expected_revision",
        "expected_command_sha256",
    },
}


def valid_admin(operation, args):
    if operation not in FIELDS or args.keys() != FIELDS[operation]:
        return False
    if operation == "prepare_candidate":
        head = {
            k: args[k] for k in ("deployment_id", "expected_revision", "expected_command_sha256")
        }
        if not validate_arguments(args["action"], dict(head, proposal_id=args["deployment_id"])):
            return False
    return all(
        isinstance(args[k], str) and re.fullmatch("[0-9a-f]{64}", args[k])
        for k in FIELDS[operation] & {"bundle_sha256", "plan_sha256", "suite_sha256"}
    )


def private_inbox(path, candidate):
    path = path_safe(path)
    disjoint(path, candidate.root)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("private_inbox_required")
    return path


def input_bytes(inbox, digest, limit):
    try:
        path = regular(inbox / (digest + ".json"))
        info = path.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError
        data = read(path, limit)
        if validation.sha(data) != digest:
            raise ValueError
        return data
    except (FileNotFoundError, ValueError):
        raise OperationError("reviewed_input_invalid") from None


def source_input(data, profile):
    try:
        plan = validation.decode(data)
        if not isinstance(plan, dict) or not plan.get("sources"):
            raise OperationError("source_missing")
        if not plan.get("mapping_profiles"):
            raise OperationError("mapping_missing")
        manifest = validation.bundle(data)
        source_ids = [s["id"] for s in plan["sources"]]
        mappings = [m["id"] for m in plan["mapping_profiles"]]
        mapped = {m["source"]["id"] for m in plan["mapping_profiles"]}
        if set(source_ids) - mapped:
            raise OperationError("mapping_missing")
        if manifest["profile"] != profile:
            raise OperationError("profile_incompatible")
    except (ValueError, KeyError, TypeError):
        raise OperationError("reviewed_input_invalid") from None
    return manifest, dict(
        bundle_sha256=manifest["bundle_sha256"],
        plan_sha256=manifest["plan"]["sha256"],
        sources=source_ids,
        mappings=mappings,
        compatibility_sha256=manifest["compatibility_sha256"],
        state="profile_compatible",
    )


def deployment(runtime_root):
    from lifecycle_runtime import Runtime

    runtime = Runtime(runtime_root)
    with runtime._locked():
        runtime._load()
        history = runtime.state["publications"]
        previous = history[-1] if history else None
        registered = previous["registrations"] if previous else runtime.state["workers"].values()
        return dict(
            deployment_id=runtime.config["deployment_id"],
            expected_revision=len(history),
            expected_command_sha256=previous["command_sha256"] if previous else None,
        ), [
            {k: item[k] for k in ("worker_id", "incarnation")}
            for item in sorted(registered, key=lambda item: item["worker_id"])
        ]


def execute_admin(store, inbox, runtime_root, job_id, operation, args):
    if not valid_admin(operation, args):
        raise OperationError("reviewed_input_invalid")
    target = args.get("bundle_sha256")
    head = {
        k: args[k]
        for k in ("deployment_id", "expected_revision", "expected_command_sha256")
        if k in args
    }
    with store._locked():
        store._load()
        previous = store.requests.get(job_id)
        if previous and operation == "prepare_candidate":
            receipt = previous[1]
            command = receipt.get("command", {})
            if (
                command.get("action"),
                command.get("deployment_id"),
                command.get("bundle_sha256"),
            ) != (args["action"], head["deployment_id"], target):
                raise OperationError("candidate_precondition_failed")
            return {**receipt, "head": head}
        profile = store.config["profile"]
        state = store.bundles.get(target)
        revision = store.preparation_revision
        predecessor = store.prepared_hash
    if operation == "inspect_candidate":
        if state is None:
            raise OperationError("candidate_not_imported")
        return dict(
            bundle_sha256=target,
            flags=state,
            head=deployment(runtime_root)[0] if runtime_root else None,
        )

    with tempfile.TemporaryDirectory(dir=inbox) as temporary:
        folder = Path(temporary)
        arguments = {}
        inputs = {}
        if operation in ("inspect_source", "import_candidate"):
            data = input_bytes(inbox, args["plan_sha256"], validation.LIMITS["plan_bytes"])
            manifest, facts = source_input(data, profile)
            if operation == "inspect_source":
                return facts
            target = manifest["bundle_sha256"]
            manifest_bytes = validation.encoded(manifest)
            (folder / "plan.json").write_bytes(data)
            (folder / "manifest.json").write_bytes(manifest_bytes)
            arguments = dict(
                plan_sha256=args["plan_sha256"], manifest_sha256=validation.sha(manifest_bytes)
            )
            inputs["bundle_directory"] = folder
            action = "import"
        elif operation == "test_candidate":
            data = input_bytes(inbox, args["suite_sha256"], validation.LIMITS["test_input_bytes"])
            suite = folder / "suite.json"
            suite.write_bytes(data)
            inputs["suite_path"] = suite
            arguments = dict(suite_sha256=args["suite_sha256"])
            action = "test"
        elif operation == "prepare_candidate":
            current, people = deployment(runtime_root)
            if head != current or not people:
                raise OperationError("activation_precondition_failed")
            command = dict(
                version="1.0.0",
                authority_id=store.authority,
                deployment_id=head["deployment_id"],
                request_id=job_id,
                revision=revision + 1,
                previous_sha256=predecessor,
                action=args["action"],
                bundle_sha256=target,
                participants=people,
                compatibility_sha256=validation.sha(validation.encoded(profile)),
            )
            arguments = dict(command=command, expected_preparation_revision=revision)
            action = "prepare"
        else:
            action = "stage"
        request = dict(
            version="1.0.0",
            authority_id=store.authority,
            request_id=job_id,
            operation=action,
            bundle_sha256=target,
            arguments=arguments,
        )
        try:
            receipt = store.execute(request, **inputs)
        except ValueError as exc:
            if str(exc) in {
                "lifecycle_test_required",
                "lifecycle_stage_required",
                "lifecycle_validation_required",
                "lifecycle_not_imported",
                "lifecycle_retired",
                "lifecycle_preparation_revision",
                "lifecycle_preparation_previous",
                "lifecycle_deployment",
            }:
                raise OperationError("candidate_precondition_failed") from None
            if str(exc) in {
                "lifecycle_schema_test-suite",
                "lifecycle_duplicate_case",
                "lifecycle_positive_case_required",
                "lifecycle_negative_case_required",
                "lifecycle_test_case_limit",
                "lifecycle_invalid_json",
                "lifecycle_duplicate_key",
                "lifecycle_non_json_number",
                "lifecycle_integer_required",
            }:
                raise OperationError("reviewed_input_invalid") from None
            raise
        return {**receipt, "head": head} if action == "prepare" else receipt
