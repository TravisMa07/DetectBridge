"""Human-readable labels provisioned by the reviewer for existing digest-selected jobs."""

import base64
import hashlib
import hmac
import json
import re
import secrets
import time

from management_api import RequestError, object_fields, secret


class ReviewedInputs:
    def __init__(self, path):
        self.path = path
        self.key = secrets.token_bytes(32)

    def page(self, query):
        kind = query.get("kind")
        limit = query.get("limit", "25")
        if (
            kind not in ("plan", "candidate", "suite")
            or set(query) - {"kind", "limit", "cursor"}
            or not re.fullmatch("[1-9][0-9]{0,2}", limit)
            or int(limit) > 100
        ):
            raise RequestError(400, "invalid_page")
        raw = secret(self.path, maximum=262144)
        items = json.loads(raw, object_pairs_hook=object_fields)
        if not isinstance(items, list) or len(items) > 512:
            raise ValueError("invalid_reviewed_catalog")
        seen = set()
        for item in items:
            if (
                set(item) != {"kind", "name", "revision", "digest"}
                or item["kind"] not in ("plan", "candidate", "suite")
                or not re.fullmatch("[0-9a-f]{64}", item["digest"])
                or not isinstance(item["name"], str)
                or not 1 <= len(item["name"]) <= 160
                or item["revision"] is not None
                and (not isinstance(item["revision"], str) or not 1 <= len(item["revision"]) <= 128)
                or (item["kind"], item["digest"]) in seen
            ):
                raise ValueError("invalid_reviewed_catalog")
            seen.add((item["kind"], item["digest"]))
        revision = hashlib.sha256(raw.encode()).hexdigest()
        rows = sorted((x for x in items if x["kind"] == kind), key=lambda x: x["digest"])
        now = int(time.time())
        offset = 0
        expiry = now + 300
        if "cursor" in query:
            try:
                data = base64.urlsafe_b64decode(query["cursor"])
                sig, body = data[:32], data[32:]
                if not hmac.compare_digest(sig, hmac.digest(self.key, body, "sha256")):
                    raise ValueError
                prior, old_kind, offset, expiry = json.loads(body)
                if old_kind != kind:
                    raise ValueError
                if prior != revision or expiry <= now:
                    raise RequestError(410, "cursor_expired")
            except RequestError:
                raise
            except (ValueError, TypeError):
                raise RequestError(400, "invalid_cursor") from None
        page = rows[offset : offset + int(limit)]
        cursor = None
        if offset + len(page) < len(rows):
            body = json.dumps([revision, kind, offset + len(page), expiry]).encode()
            cursor = base64.urlsafe_b64encode(hmac.digest(self.key, body, "sha256") + body).decode()
        return dict(items=page, next_cursor=cursor)
