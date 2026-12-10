"""Bounded read-only queries against the P13c tagged-decision index."""

import base64
import http.client
import json
import re
import secrets
import ssl
import time
from urllib.parse import unquote

import yaml
from management_api import RequestError, object_fields, secret, source_name
from management_log_fields import SEARCH_FIELDS, normalized_fields, pipeline_diagnostics
from management_rule_explanation import unavailable
from management_search_plan import SearchPlan

INDEX = "detectbridge-tagged-events-v1"
OUTCOMES = {
    "matched",
    "unmatched",
    "quality_skipped",
    "inapplicable",
    "configuration_blocked",
    "evaluation_error",
}
SUMMARY = SEARCH_FIELDS + [
    "event_id",
    "processing_id",
    "run_id",
    "source",
    "original_timestamp",
    "counts",
    "matches",
    "versions.bundle_sha256",
]
LOCATION = ("cluster_id", "topic", "topic_id", "partition", "offset")
VERSIONS = (
    "compiler",
    "evaluator",
    "selector",
    "mapping_version",
    "bundle_sha256",
    "context_sha256",
    "parser",
    "normalizer",
    "mapping",
    "source_contract",
    "source_sha256",
    "mapping_profile",
    "mapping_sha256",
    "enrichment",
    "enrichment_sha256",
)
DETAIL = SUMMARY + [
    "versions",
    "evidence.record_id",
    "evidence.sha256",
    "evidence.reference.object_sha256",
    "evidence.reference.byte_range",
    "evidence_source",
    "manifest",
    "first_input",
    "time.basis",
    "time.quality",
    "time.source_utc",
    "time.first_observed",
    "quality.integrity",
    "quality.eligibility",
    "quality.diagnostics",
]


def fields(value, keys):
    return {k: value[k] for k in keys if k in value}


def member(evidence, source):
    ref = evidence.get("reference")
    obj = None
    if ref is not None:
        obj = {"object_sha256": ref["object_sha256"]}
        if "byte_range" in ref:
            obj["byte_range"] = fields(ref["byte_range"], ("offset", "length"))
    return dict(
        record_id=evidence["record_id"],
        evidence_sha256=evidence["sha256"],
        reference=obj,
        evidence_source=fields(source, LOCATION),
    )


def assembly(src):
    manifest = src.get("manifest")
    if manifest is None:
        return None
    return dict(
        fields(manifest, ("manifest_id", "sha256", "semantic_sha256")),
        location=fields(manifest.get("location", {}), LOCATION),
    )


SORT = [
    {"@timestamp": {"order": "desc"}},
    {"processing_id": "asc"},
]


def bounds(query, now):
    try:
        end = int(query.get("end", now + 1))
        start = int(query.get("start", end - 900))
        if not 0 <= start < end <= 2**33 or end - start > 86400:
            raise ValueError
        return start, end
    except (ValueError, TypeError):
        raise RequestError(400, "invalid_window") from None


def filters(query):
    result = []
    if query.get("run"):
        result.append({"term": {"run_id": query["run"]}})
    if query.get("source"):
        parts = query["source"].split("/", 1)
        if len(parts) != 2 or not all(parts):
            raise RequestError(400, "invalid_source")
        source = dict(zip(("namespace", "instance"), map(unquote, parts), strict=True))
        if source_name(source) != query["source"]:
            raise RequestError(400, "invalid_source")
        result.extend({"term": {f"source.{key}": value}} for key, value in source.items())
    if query.get("outcome"):
        if query["outcome"] not in OUTCOMES:
            raise RequestError(400, "invalid_outcome")
        result.append({"range": {"counts." + query["outcome"]: {"gt": 0}}})
    if query.get("rule"):
        result.append(
            {"nested": {"path": "matches", "query": {"term": {"matches.id": query["rule"]}}}}
        )
    return result


def time_range(start, end):
    return {
        "range": {"@timestamp": {"gte": start * 1000, "lt": end * 1000, "format": "epoch_millis"}}
    }


def summary(hit):
    source = hit["_source"]
    if hit["_index"] != INDEX or hit["_id"] != source["processing_id"]:
        raise RequestError(503, "search_identity_mismatch")
    return dict(
        id=hit["_id"],
        processing_id=hit["_id"],
        event_id=source["event_id"],
        run=source["run_id"],
        worker=None,
        source=source_name(source["source"]),
        time=source["original_timestamp"],
        arrival_time=None,
        normalized=normalized_fields(source),
        counts=source["counts"],
        matches=[fields(m, ("id", "revision", "detection_id")) for m in source["matches"]],
        revision=None,
        bundle_sha256=source["versions"]["bundle_sha256"],
        availability="projection_only",
    )


class Search:
    def __init__(self, config):
        cfg = json.loads(secret(config), object_pairs_hook=object_fields)
        if (
            set(cfg) - {"plan"} != {"host", "port", "ca", "username", "password"}
            or cfg["host"] not in {"localhost", "127.0.0.1", "::1"}
            or type(cfg["port"]) is not int
            or not 1 <= cfg["port"] <= 65535
        ):
            raise ValueError("invalid_search_config")
        self.plan = None
        self.plan_error = (
            "This projection records the match but does not contain the original rule condition."
        )
        if "plan" in cfg:
            try:
                self.plan = SearchPlan(cfg.pop("plan"))
            except (
                ValueError,
                TypeError,
                KeyError,
                OSError,
                AttributeError,
                RecursionError,
                yaml.YAMLError,
            ):
                self.plan_error = "The configured original rule plan could not be verified."
        self.cfg = cfg
        self.tls = ssl.create_default_context(cafile=cfg["ca"])
        self.snapshots = {}
        self.cursors = {}

    def request(self, path, body, *, snapshot=False):
        conn = http.client.HTTPSConnection(
            self.cfg["host"], self.cfg["port"], timeout=4, context=self.tls
        )
        try:
            auth = base64.b64encode(
                (self.cfg["username"] + ":" + self.cfg["password"]).encode()
            ).decode()
            conn.request(
                "POST",
                path,
                json.dumps(body).encode() if body is not None else None,
                {"Content-Type": "application/json", "Authorization": "Basic " + auth},
            )
            res = conn.getresponse()
            if snapshot and res.status == 404:
                raise RequestError(410, "snapshot_expired")
            if res.status != 200:
                raise RequestError(503, "search_unavailable")
            data = res.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise RequestError(413, "search_response_limit")
            value = json.loads(data)
            if value.get("timed_out") or value.get("_shards", {}).get("failed", 0):
                raise RequestError(503, "search_incomplete")
            return value
        finally:
            conn.close()

    def snapshot(self, key, now):
        self.snapshots = {k: v for k, v in self.snapshots.items() if v["expires"] > now}
        self.cursors = {k: v for k, v in self.cursors.items() if v[0] in self.snapshots}
        if key is not None:
            if key not in self.snapshots:
                raise RequestError(410, "snapshot_expired")
            return key, self.snapshots[key]
        if len(self.snapshots) >= 32:
            raise RequestError(429, "snapshot_limit")
        res = self.request(
            "/" + INDEX + "/_search/point_in_time?keep_alive=5m&allow_partial_pit_creation=false",
            None,
        )
        key = secrets.token_urlsafe(24)
        self.snapshots[key] = dict(pit=res["pit_id"], expires=now + 300, observed=now)
        return key, self.snapshots[key]

    def events(self, query):
        if set(query) - {
            "profile",
            "start",
            "end",
            "source",
            "run",
            "rule",
            "outcome",
            "limit",
            "cursor",
            "snapshot",
        }:
            raise RequestError(400, "unsupported_search_filter")
        now = int(time.time())
        after = None
        selected = query.get("snapshot")
        identity = {k: v for k, v in query.items() if k not in {"cursor", "snapshot"}}
        if "cursor" in query:
            saved = self.cursors.get(query["cursor"])
            if saved is None:
                raise RequestError(410, "cursor_expired")
            key, original, after = saved
            if identity != original or selected not in (None, key):
                raise RequestError(400, "cursor_filters_changed")
            selected = key
        limit = query.get("limit", "25")
        if not re.fullmatch("[1-9][0-9]{0,2}", limit) or int(limit) > 100:
            raise RequestError(400, "invalid_page")
        terms = filters(query)
        bounds(query, now)
        key, snap = self.snapshot(selected, now)
        start, end = bounds(query, snap["observed"])
        body = dict(
            pit={"id": snap["pit"]},
            size=int(limit) + 1,
            sort=SORT,
            _source=SUMMARY,
            query={"bool": {"filter": [*terms, time_range(start, end)]}},
            timeout="3s",
        )
        if after is not None:
            body["search_after"] = after
        hits = self.request("/_search", body, snapshot=True)["hits"]["hits"]
        next_key = None
        if len(hits) > int(limit):
            if len(self.cursors) >= 4096:
                raise RequestError(429, "cursor_limit")
            hits.pop()
            next_key = secrets.token_urlsafe(24)
            self.cursors[next_key] = (key, identity, hits[-1]["sort"])
        return dict(
            snapshot=key,
            items=[summary(x) for x in hits],
            next_cursor=next_key,
            coverage=dict(status="observed", observed_at=snap["observed"], start=start, end=end),
        )

    def detail(self, identity, query):
        if set(query) != {"profile", "snapshot"} or not re.fullmatch(
            "sha256:[0-9a-f]{64}", identity
        ):
            raise RequestError(400, "invalid_event")
        key, snap = self.snapshot(query["snapshot"], int(time.time()))
        hits = self.request(
            "/_search",
            dict(
                pit={"id": snap["pit"]},
                size=1,
                _source=DETAIL,
                query={"ids": {"values": [identity]}},
                timeout="3s",
            ),
            snapshot=True,
        )["hits"]["hits"]
        if not hits:
            raise RequestError(404, "event_missing")
        hit = hits[0]
        row = summary(hit)
        src = hit["_source"]
        row.update(
            snapshot=key,
            kind="tagged",
            unit_id=None,
            versions=fields(src["versions"], VERSIONS),
            matches=self.plan.matches(row, src["versions"])
            if self.plan
            else [
                dict(match, explanation=unavailable(self.plan_error)) for match in row["matches"]
            ],
            members=[member(e, src.get("evidence_source", {})) for e in src["evidence"]],
            outputs=[
                dict(kind="detection", id=m["detection_id"], reference=None) for m in src["matches"]
            ],
            assembly=assembly(src),
            command_sha256=None,
            policies=[],
            projection_input=fields(src.get("first_input", {}), LOCATION),
            time_basis=src.get("time", {}).get("basis"),
            pipeline_diagnostics=pipeline_diagnostics(src),
        )
        return row

    def volume(self, query):
        if set(query) - {"start", "end", "source", "run"}:
            raise RequestError(400, "unsupported_search_filter")
        now = int(time.time())
        start, end = bounds(query, now)
        width = max(1, (end - start + 59) // 60)
        interval = {
            "filter": time_range(start, end),
            "aggs": {
                "points": {
                    "date_histogram": {
                        "field": "@timestamp",
                        "fixed_interval": f"{width}s",
                        "offset": f"{start % width}s",
                        "min_doc_count": 0,
                        "extended_bounds": {"min": start * 1000, "max": end * 1000 - 1},
                    }
                }
            },
        }
        result = self.request(
            "/" + INDEX + "/_search",
            dict(
                size=0,
                query={"bool": {"filter": filters(query)}},
                aggs={"window": interval, "unprojectable": {"missing": {"field": "@timestamp"}}},
                timeout="3s",
            ),
        )
        aggs = result["aggregations"]
        points = [
            dict(
                start=x["key"] // 1000, end=min(end, x["key"] // 1000 + width), count=x["doc_count"]
            )
            for x in aggs["window"]["points"]["buckets"]
        ]
        return dict(
            start=start,
            end=end,
            observed_at=now,
            unit="events",
            points=points,
            unprojectable=aggs["unprojectable"]["doc_count"],
        )
