"""P19 reader against the actual P13c writer's isolated TLS OpenSearch project."""

import base64
import http.client
import json
import secrets
import ssl
import subprocess
import tempfile
from pathlib import Path

from management_api import RequestError
from management_search import INDEX, Search
from stack import StackError, private_text


def require(condition, code):
    if not condition:
        raise StackError(code)


def configure_reader(stack, folder, plan=None):
    """Provision only within the disposable qualification project via its admin certificate."""
    security = stack.folder / "security"
    keyfile = folder / "admin-key.pem"
    private_text(keyfile, "")
    with keyfile.open("wb") as output:
        subprocess.run(
            [
                "openssl",
                "pkcs12",
                "-in",
                str(security / "admin.p12"),
                "-passin",
                "file:" + str(security / "keystore-password"),
                "-nocerts",
                "-nodes",
            ],
            stdout=output,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=10,
        )
    admin = ssl.create_default_context(cafile=security / "ca.pem")
    admin.load_cert_chain(security / "admin.pem", keyfile)
    keyfile.unlink()
    port = stack.load()["port"]
    name = "p19_console_reader"
    password = "Aa1!" + secrets.token_urlsafe(32)
    allowed = ["indices:data/read/search*", "indices:data/read/point_in_time/create"]
    resources = {
        "roles": dict(
            cluster_permissions=[],
            tenant_permissions=[],
            index_permissions=[dict(index_patterns=[INDEX], allowed_actions=allowed)],
        ),
        "internalusers": dict(password=password, backend_roles=[name]),
        "rolesmapping": dict(backend_roles=[name], users=[], hosts=[]),
    }
    for resource, document in resources.items():
        conn = http.client.HTTPSConnection("127.0.0.1", port, context=admin, timeout=10)
        try:
            conn.request(
                "PUT",
                f"/_plugins/_security/api/{resource}/{name}",
                json.dumps(document),
                {"Content-Type": "application/json"},
            )
            require(conn.getresponse().status in (200, 201), "console_reader_provision_" + resource)
        finally:
            conn.close()
    config = folder / "reader.json"
    private_text(
        config,
        json.dumps(
            dict(
                host="127.0.0.1",
                port=port,
                ca=str(security / "ca.pem"),
                username=name,
                password=password,
                **({"plan": str(plan)} if plan else {}),
            )
        ),
    )
    # Exercise the reader identity separately from the privileged provisioning client.
    reader = Search(config)
    basic = "Basic " + base64.b64encode((name + ":" + password).encode()).decode()
    for method, path in (
        ("PUT", f"/{INDEX}/_create/forbidden-console-probe"),
        ("POST", "/detectbridge-detections-v1/_search"),
    ):
        conn = http.client.HTTPSConnection("127.0.0.1", port, context=reader.tls, timeout=10)
        try:
            conn.request(
                method, path, b"{}", {"Content-Type": "application/json", "Authorization": basic}
            )
            require(conn.getresponse().status == 403, "console_reader_permission_scope")
        finally:
            conn.close()
    return reader


def qualify(writer, runs, oracle, time_event, add_late, skipped, skipped_windows, documents):
    """The independent time vector repeats once per run; pagination starts before run three."""
    source_row = oracle.events[(runs[0], time_event)]["rows"][0]["raw"]
    source = source_row["source"]
    scope = dict(
        source=source["namespace"] + "/" + source["instance"], start="1767225600", end="1767225601"
    )
    query = dict(profile="search", limit="1", **scope)
    with tempfile.TemporaryDirectory(prefix="detectbridge-p19-reader-") as temp:
        folder = Path(temp)
        plan = folder / "plan.json"
        private_text(plan, json.dumps(oracle.plan))
        search = configure_reader(writer.stack, folder, plan)
        first = search.events(query)
        require(len(first["items"]) == 1 and first["next_cursor"], "console_first_page")
        one = first["items"][0]
        require(
            one["time"] == "2026-01-01T00:00:00.123456789Z" and one["event_id"] == time_event,
            "console_nanosecond_identity",
        )
        detail = search.detail(one["id"], dict(profile="search", snapshot=first["snapshot"]))
        require(
            detail["members"][0]["record_id"] == source_row["record_id"]
            and detail["members"][0]["evidence_sha256"] == source_row["evidence"]["sha256"]
            and detail["bundle_sha256"] == oracle.plan["bundle_sha256"]
            and detail["availability"] == "projection_only",
            "console_trace_binding",
        )
        indexed = documents[(INDEX, one["id"])]
        diag = detail["pipeline_diagnostics"]
        require(
            diag["eligibility"] == indexed["quality"]["eligibility"]
            and diag["clock"]["basis"] == indexed["time"]["basis"]
            and diag["findings_total"] == len(indexed["quality"]["diagnostics"])
            and "received" not in diag["clock"]
            and "processed" not in diag["clock"],
            "console_projected_diagnostics",
        )
        visible = detail["normalized"]
        require(
            visible == one["normalized"]
            and bool(visible.get("event"))
            and all(indexed["event"][k] == v for k, v in visible["event"].items()),
            "console_normalized_event_fields",
        )
        # The public P12 fixture selects exactly this Image, independent of the expression renderer.
        rule_id = "72000000-0000-4000-8000-000000000001"
        target = next(
            doc
            for (index, _), doc in documents.items()
            if index == INDEX and any(m["id"] == rule_id for m in doc["matches"])
        )

        def selected(reader, snapshot):
            decision = reader.detail(
                target["processing_id"], dict(profile="search", snapshot=snapshot)
            )
            return next(m for m in decision["matches"] if m["id"] == rule_id)

        matched = selected(search, first["snapshot"])
        rule_yaml = (
            Path(__file__).resolve().parents[1]
            / "packages/linux-adapters/fixtures/rules/image-match.yml"
        ).read_text()
        condition = matched["explanation"]["condition"]
        require(
            matched["explanation"]["status"] == "recorded_match"
            and matched["title"] == "Synthetic P12 whoami image"
            and matched["explanation"]["rule_yaml"] == rule_yaml
            and condition["field"] == "process.executable"
            and condition["expected"] == condition["observed"] == "/usr/bin/whoami",
            "console_original_projected_rule",
        )
        # Keep the recorded match if the operator deploys a different valid compiled plan.
        from management_search_plan import digest

        different = dict(oracle.plan)
        del different["bundle_sha256"]
        different["rules"] = [r for r in different["rules"] if r["id"] != rule_id]
        different["bundle_sha256"] = digest(different)
        plan.write_text(json.dumps(different))
        other = Search(folder / "reader.json")
        wrong = selected(other, other.events(query)["snapshot"])
        require(
            wrong["explanation"]["status"] == "unavailable"
            and "condition" not in wrong["explanation"]
            and wrong["detection_id"] == matched["detection_id"],
            "console_unrelated_plan_no_condition",
        )
        windows = search.detail(skipped_windows, dict(profile="search", snapshot=first["snapshot"]))
        require(
            windows["counts"] == oracle.expected["windows_skipped"]
            and windows["time"] == "2026-11-12T12:00:00.123456789123Z",
            "console_original_time_and_skipped",
        )
        new_run, negative = add_late()
        try:
            search.events(dict(query, cursor=first["next_cursor"], run=new_run))
        except RequestError as exc:
            require(exc.status == 400, "console_cursor_binding_code")
        else:
            raise StackError("console_cursor_filter_drift")
        second = search.events(dict(query, cursor=first["next_cursor"]))
        require(
            second["snapshot"] == first["snapshot"]
            and second["next_cursor"] is None
            and len(second["items"]) == 1
            and one["id"] != second["items"][0]["id"]
            and {one["run"], second["items"][0]["run"]} == set(runs),
            "console_pit_boundary",
        )
        fresh = search.events(dict(query, limit="10"))
        require(
            len(fresh["items"]) == 3
            and {r["run"] for r in fresh["items"]} == {*runs, new_run}
            and all(r["event_id"] == time_event for r in fresh["items"]),
            "console_fresh_snapshot",
        )
        require(
            [r["id"] for r in fresh["items"]] == sorted(r["id"] for r in fresh["items"]),
            "console_tie_order",
        )
        unmatched = search.events(
            dict(
                profile="search",
                outcome="unmatched",
                run=new_run,
                start=scope["start"],
                end=scope["end"],
            )
        )
        require(
            any(
                r["event_id"] == negative and r["counts"] == oracle.expected["auth_negative"]
                for r in unmatched["items"]
            ),
            "console_unmatched_auth",
        )
        volume = search.volume(scope)
        # Four Windows fixture decisions per original run have >9 fractional digits.
        require(
            sum(p["count"] for p in volume["points"]) == 3 and volume["unprojectable"] == 8,
            "console_volume_and_missing_time",
        )
        skip = search.events(
            dict(
                profile="search",
                outcome="quality_skipped",
                run=runs[0],
                start=scope["start"],
                end=str(int(scope["start"]) + 86400),
            )
        )
        require(
            any(
                r["event_id"] == skipped
                and r["counts"]["quality_skipped"] == 4
                and r["counts"]["unmatched"] == 0
                for r in skip["items"]
            ),
            "console_skip_counts",
        )
        return dict(
            frozen_pages=2,
            fresh_decisions=3,
            unprojectable=8,
            source_timestamp=one["time"],
            denied_operations=2,
        )
