"""Loopback HTTP management service and durable lifecycle job dispatcher."""

import argparse
import hashlib
import hmac
import json
import os
import re
import stat
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlsplit


class RequestError(ValueError):
    def __init__(self, status, code):
        self.status = status
        self.code = code


def secret(path, *, maximum=4096):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or not 1 <= info.st_size <= maximum
        ):
            raise ValueError("private_file_required")
        data = handle.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError("private_file_too_large")
        return data.decode("utf-8").rstrip("\n")


def source_name(source):
    return "/".join(quote(source[k], safe="") for k in ("namespace", "instance"))


def identifier(value):
    try:
        return value if value == str(uuid.UUID(value)) else None
    except (ValueError, TypeError, AttributeError):
        return None


def object_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate_field")
    return fields


def valid_job(body):
    if not isinstance(body, dict) or body.keys() != {"operation", "arguments"}:
        return False
    operation, args = body["operation"], body["arguments"]
    if not isinstance(args, dict) or not isinstance(operation, str):
        return False
    from management_admin import valid_admin

    if valid_admin(operation, args):
        return True
    if operation in ("activate", "rollback"):
        from management_activation import validate_arguments

        return validate_arguments(operation, args)
    if operation == "replay":
        key = "request_sha256"
        if args.keys() != {"mode", key} or args["mode"] not in ("historical", "current"):
            return False
    elif operation == "validate_candidate" and args.keys() == {"bundle_sha256"}:
        key = "bundle_sha256"
    else:
        return False
    return isinstance(args[key], str) and bool(re.fullmatch("[0-9a-f]{64}", args[key]))


def replay_settings(path):
    from management_replay import ReplayConfig

    raw = json.loads(secret(path), object_pairs_hook=object_fields)
    paths = ("archive", "workspace", "requests", "reader", "historical_jar", "current_jar")
    if (
        not isinstance(raw, dict)
        or set(raw) != {*paths, "reader_sha256"}
        or not isinstance(raw["reader_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", raw["reader_sha256"])
    ):
        raise ValueError("invalid_replay_configuration")
    for name in paths:
        value = raw[name]
        if (
            not isinstance(value, str)
            or not Path(value).is_absolute()
            or str(Path(value).resolve()) != value
        ):
            raise ValueError("invalid_replay_path")
    binding = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    return ReplayConfig(
        **{k: Path(raw[k]) for k in paths}, reader_sha256=raw["reader_sha256"]
    ), binding


def make_server(
    store,
    credential,
    port,
    *,
    archive=None,
    replay_config=None,
    search=None,
    reviewed=None,
    retention=None,
):
    class Handler(BaseHTTPRequestHandler):
        server: HTTPServer
        timeout = 5

        def log_message(self, format, *args):
            pass

        def reply(self, status, payload):
            data = json.dumps(payload, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            if status == 401:
                self.send_header("WWW-Authenticate", "Bearer")
            self.end_headers()
            self.wfile.write(data)

        def send_error(self, code, message=None, explain=None):
            self.reply(code, {"error": {"code": "http_error"}})

        def header(self, name):
            values = self.headers.get_all(name, [])
            if len(values) > 1:
                raise RequestError(400, "duplicate_header")
            return values[0] if values else ""

        def same_origin(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if self.header("Host") != host or self.header("Origin") not in ("", "http://" + host):
                raise RequestError(403, "origin_denied")

        def authorize(self):
            token = secret(credential)
            if not re.fullmatch("[0-9a-f]{64}", token):
                raise ValueError("invalid_credential_file")
            supplied = self.header("Authorization")
            if not supplied.isascii() or not hmac.compare_digest(supplied, "Bearer " + token):
                raise RequestError(401, "unauthorized")
            self.same_origin()

        def pagination(self, query):
            try:
                values = object_fields(
                    parse_qsl(query, strict_parsing=True, keep_blank_values=True, max_num_fields=2)
                )
                if set(values) - {"limit", "before"} or any(
                    not re.fullmatch(r"[1-9][0-9]{0,18}", v) for v in values.values()
                ):
                    raise ValueError
                limit = int(values.get("limit", 25))
                before = int(values["before"]) if "before" in values else None
                if limit > 100 or (before is not None and before >= 2**63):
                    raise ValueError
                return limit, before
            except ValueError:
                raise RequestError(400, "invalid_page") from None

        def json_body(self, maximum):
            if self.header("Content-Type").lower() != "application/json":
                raise RequestError(415, "json_required")
            length = self.header("Content-Length")
            if self.header("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,10}", length):
                raise RequestError(400, "invalid_framing")
            if int(length) > maximum:
                raise RequestError(413, "body_too_large")
            data = self.rfile.read(int(length))
            try:
                if len(data) != int(length):
                    raise ValueError
                body = json.loads(data.decode("utf-8"), object_pairs_hook=object_fields)
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                raise RequestError(400, "invalid_request") from None
            return body

        def submit(self):
            key = identifier(self.header("Idempotency-Key"))
            if not key:
                raise RequestError(400, "invalid_idempotency_key")
            body = self.json_body(4096)
            if not valid_job(body):
                raise RequestError(400, "invalid_request")
            job, created = store.submit(body["operation"], body["arguments"], key)
            return (202 if created else 200), job

        def console(self, path, query):
            try:
                args = object_fields(
                    parse_qsl(query, strict_parsing=True, keep_blank_values=True, max_num_fields=20)
                )
                if len(query) > 8192 or any(len(v) > 4096 for v in args.values()):
                    raise ValueError
            except ValueError:
                raise RequestError(400, "invalid_query") from None
            if self.command == "POST" and path == "replay-previews" and not query:
                if archive is None:
                    raise RequestError(503, "archive_not_configured")
                return 200, archive.preview(self.json_body(1024 * 1024))
            if self.command != "GET":
                raise RequestError(404, "not_found")
            if path == "observations":
                from management_observations import series

                now = int(time.time())
                try:
                    if set(args) - {"start", "end", "topic"}:
                        raise ValueError
                    end = int(args.get("end", now + 1))
                    start = int(args.get("start", end - 900))
                    topic = args.get("topic")
                    if not (now - 86400 <= start < end <= now + 1 and end - start <= 86400):
                        raise ValueError
                    if topic is not None and not re.fullmatch(r"[A-Za-z0-9._-]{1,249}", topic):
                        raise ValueError
                except ValueError:
                    raise RequestError(400, "invalid_window") from None
                result = series(store.observations(start, end), start, end, now, topic)
                return 200, dict(start=start, end=end, **result)
            if path == "reviewed-inputs":
                if reviewed is None:
                    raise RequestError(503, "reviewed_catalog_not_configured")
                return 200, reviewed.page(args)
            if path == "source-coverage":
                from management_source_coverage import source_coverage

                if archive is None:
                    raise RequestError(503, "archive_not_configured")
                catalog, failure, _ = archive.catalog()
                return 200, source_coverage(catalog, args, failure)
            if path == "volume":
                if search is None:
                    raise RequestError(503, "search_not_configured")
                return 200, search.volume(args)
            if path == "events" or path.startswith("events/"):
                profile = args.get("profile", "archive")
                if profile not in ("archive", "search"):
                    raise RequestError(400, "invalid_profile")
                reader = search if profile == "search" else archive
                if reader is None:
                    raise RequestError(503, profile + "_not_configured")
                if path == "events":
                    return 200, reader.events(args)
                row = reader.detail(unquote(path[7:]), args)
                if profile == "search" and retention is not None:
                    row = retention.enrich(row)
                return 200, row
            match = re.fullmatch(r"originals/([0-9a-f]{64})", path)
            if match:
                if archive is None:
                    raise RequestError(503, "archive_not_configured")
                return 200, archive.original(match[1], args)
            if path == "inputs":
                if archive is None:
                    raise RequestError(503, "archive_not_configured")
                return 200, archive.inputs(args)
            match = re.fullmatch(r"replays/([^/]+)/results", path)
            if match and identifier(match[1]):
                from management_replay_results import page

                if replay_config is None:
                    raise RequestError(503, "replay_not_configured")
                try:
                    offset, limit = int(args.get("offset", 0)), int(args.get("limit", 25))
                    if set(args) - {"limit", "offset"} or not (
                        0 <= offset <= 512 and 1 <= limit <= 100
                    ):
                        raise ValueError
                except ValueError:
                    raise RequestError(400, "invalid_page") from None
                return 200, page(replay_config, store, match[1], offset=offset, limit=limit)
            raise RequestError(404, "not_found")

        def route(self):
            self.authorize()
            url = urlsplit(self.path)
            if url.netloc or url.scheme or url.fragment:
                raise RequestError(400, "invalid_target")
            if self.command == "POST" and url.path == "/v1/jobs" and not url.query:
                return self.submit()
            if url.path.startswith("/v1/console/"):
                status, payload = self.console(url.path[len("/v1/console/") :], url.query)
                if len(json.dumps(payload).encode()) > 1024 * 1024:
                    raise RequestError(413, "console_response_limit")
                return status, payload
            if self.command == "GET":
                if url.path in ("/v1/jobs", "/v1/audit"):
                    page = self.pagination(url.query)
                    read = store.list_jobs if url.path == "/v1/jobs" else store.list_audit
                    return 200, {"items": read(*page)}
                prefix = "/v1/jobs/"
                if url.path.startswith(prefix) and not url.query:
                    job_id = identifier(url.path[len(prefix) :])
                    job = store.get_job(job_id) if job_id else None
                    if job is not None:
                        return 200, job
            raise RequestError(404, "not_found")

        def do_GET(self):
            from management_store import IdempotencyConflict

            try:
                if self.command == "GET" and self.path in ("/", "/admin.js", "/admin.css"):
                    self.same_origin()
                    assets = Path(__file__).resolve().parents[1] / "packages/admin-ui"
                    name, mime = {
                        "/": ("index.html", "text/html"),
                        "/admin.js": ("dist/admin.js", "text/javascript"),
                        "/admin.css": ("admin.css", "text/css"),
                    }[self.path]
                    data = (assets / name).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", mime + "; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header(
                        "Content-Security-Policy",
                        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                    )
                    self.end_headers()
                    self.wfile.write(data)
                    return
                status, payload = self.route()
            except RequestError as err:
                status, payload = err.status, {"error": {"code": err.code}}
            except IdempotencyConflict:
                status, payload = 409, {"error": {"code": "idempotency_conflict"}}
            except Exception:
                status, payload = 503, {"error": {"code": "unavailable"}}
            self.reply(status, payload)

        do_POST = do_GET

    return HTTPServer(("127.0.0.1", port), Handler)


def main():
    from lifecycle import Store as CandidateStore
    from management_operation import validate_candidate
    from management_store import Store

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn-file", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    serve = commands.add_parser("serve")
    serve.add_argument("--credential-file", type=Path, required=True)
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--replay-config", type=Path)
    serve.add_argument("--search-config", type=Path)
    serve.add_argument("--reviewed-catalog", type=Path)
    serve.add_argument("--retention-receipts", type=Path)
    observer = commands.add_parser("observe")
    observer.add_argument("--runtime-root", required=True, type=Path)
    observer.add_argument("--once", action="store_true")
    worker = commands.add_parser("worker")
    worker.add_argument("--root", required=True)
    worker.add_argument("--authority", required=True)
    worker.add_argument("--evaluator-jar", required=True)
    worker.add_argument("--admin-inbox", type=Path)
    worker.add_argument("--runtime-root", type=Path)
    worker.add_argument("--replay-config", type=Path)
    worker.add_argument("--once", action="store_true")
    args = parser.parse_args()
    store = Store(secret(args.dsn_file))
    store.migrate()
    if args.command == "observe":
        from lifecycle_runtime import Runtime, runtime_binding
        from management_observations import collect

        runtime = Runtime(args.runtime_root)
        with runtime._locked():
            runtime._load()
            store.bind_worker_config("activation", runtime_binding(runtime._common()))
        collect(runtime, store, once=args.once)
    if args.command == "serve":
        from contextlib import ExitStack

        from management_reviewed import ReviewedInputs
        from management_search import Search

        with ExitStack() as stack:
            config = archive = None
            if args.replay_config:
                from management_archive_console import ArchiveConsole

                config, binding = replay_settings(args.replay_config)
                store.bind_worker_config("replay", binding)
                archive = ArchiveConsole(config)
                archive.start()
                stack.callback(archive.close)
            search = Search(args.search_config) if args.search_config else None
            reviewed = ReviewedInputs(args.reviewed_catalog) if args.reviewed_catalog else None
            retention = None
            if args.retention_receipts:
                from management_retention import RetentionReceipts

                retention = RetentionReceipts(args.retention_receipts)
            server = stack.enter_context(
                make_server(
                    store,
                    args.credential_file,
                    args.port,
                    archive=archive,
                    replay_config=config,
                    search=search,
                    reviewed=reviewed,
                    retention=retention,
                )
            )
            server.serve_forever()
    if args.command == "worker":
        candidate = CandidateStore(args.root, args.authority, args.evaluator_jar)

        store.bind_candidate_store(candidate.status()["store_id"])

        operations = ["validate_candidate"]
        inbox = None
        if args.admin_inbox:
            from management_admin import FIELDS, execute_admin, private_inbox

            inbox = private_inbox(args.admin_inbox, candidate)
            operations.extend(k for k in FIELDS if k != "prepare_candidate" or args.runtime_root)
        if args.runtime_root:
            from management_activation import activation_binding

            store.bind_worker_config("activation", activation_binding(args.runtime_root))
            operations.extend(["activate", "rollback"])
        replay_config = None
        if args.replay_config:
            replay_config, binding = replay_settings(args.replay_config)
            store.bind_worker_config("replay", binding)
            operations.append("replay")

        def execute(job_id, operation, arguments, report_progress):
            if inbox and operation in FIELDS:
                return execute_admin(
                    candidate, inbox, args.runtime_root, job_id, operation, arguments
                )
            if operation == "validate_candidate":
                return validate_candidate(candidate, job_id, arguments["bundle_sha256"])
            if operation == "replay" and replay_config is not None:
                from management_replay import run_replay

                return run_replay(
                    replay_config,
                    job_id,
                    arguments,
                    report_progress,
                    previous_checkpoint=store.replay_checkpoint(job_id),
                )
            if operation in ("activate", "rollback") and args.runtime_root:
                from management_activation import advance_activation

                return advance_activation(candidate, args.runtime_root, operation, arguments)
            raise ValueError("unknown_persisted_operation")

        while True:
            job = store.run_next(execute, with_progress=True, operations=operations)
            if args.once:
                break
            if job is None:
                time.sleep(1)


if __name__ == "__main__":
    # Reader modules import RequestError from management_api even on direct CLI startup.
    sys.modules["management_api"] = sys.modules[__name__]
    try:
        main()
    except Exception:
        sys.exit("management service unavailable")
