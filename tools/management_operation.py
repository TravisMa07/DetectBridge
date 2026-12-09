"""P17 execution against the existing, server-bound P15 lifecycle store."""

from detection_mapping import CompileError
from lifecycle import Store
from management_store import OperationError


class OperationUnavailable(RuntimeError):
    """An uncertain operation can be retried with the original job UUID."""


def validate_candidate(store: Store, job_id: str, bundle_sha256: str) -> dict:
    request = dict(
        version="1.0.0",
        authority_id=store.authority,
        request_id=job_id,
        operation="validate",
        bundle_sha256=bundle_sha256,
        arguments={},
    )
    try:
        return store.execute(request)
    except CompileError:
        raise OperationError("candidate_validation_failed") from None
    except ValueError as exc:
        codes = {
            "lifecycle_not_imported": "candidate_not_imported",
            "lifecycle_retired": "candidate_retired",
            "lifecycle_plan_count_limit": "candidate_validation_failed",
            "lifecycle_rule_provenance": "candidate_validation_failed",
            "lifecycle_plan_compilation_mismatch": "candidate_validation_failed",
            "lifecycle_plan_identity": "candidate_validation_failed",
        }
        code = codes.get(str(exc))
        if code:
            raise OperationError(code) from None
        raise OperationUnavailable("operation_unavailable") from None
    except Exception:
        # Publication can precede head sync. A filesystem or unexpected runtime
        # error cannot establish rejection; replay the original P15 request ID.
        raise OperationUnavailable("operation_unavailable") from None
