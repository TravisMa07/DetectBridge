import { useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  Facts,
  link,
  RecordDetails,
  State,
  utc,
  useResource,
  type Changes,
  type Connection,
} from "./console";

import { RuleEvaluation, type Match } from "./RuleEvaluation";
export type { Match } from "./RuleEvaluation";
import { entities } from "./activityModel";
import { EventComparison } from "./EventComparison";
import { SurroundingActivity, DetectionGroups } from "./Activity";
import { WorkflowGraph } from "./WorkflowGraph";
import { buildEvidenceGraph, type EvidenceNode } from "./evidenceGraph";
import {
  PipelineDiagnostics,
  type PipelineDiagnosticData,
} from "./PipelineDiagnostics";
export type Ref = {
  topic: string;
  offset: number;
  value_sha256: string;
  cluster_id?: string;
  topic_id?: string;
  partition?: number;
};
export type Member = {
  record_id: string;
  evidence_sha256: string;
  reference:
    | Ref
    | {
        object_sha256: string;
        byte_range?: { offset: number; length: number };
      }
    | null;
  evidence_source?: unknown;
  retention_occurrences?: (Ref & {
    state: "retained" | "retired" | "unavailable";
    managed_id: string;
    archive_binding_sha256: string;
    observed_at: number;
    retirement_sequence: number;
    retired_by_sequence: number | null;
    retained_floor: number;
    segment_sha256: string;
    retirement_id: string | null;
  })[];
  object_sha256?: string;
  byte_range?: { offset: number; length: number };
};
export type EventRow = {
  id: string;
  event_id: string;
  processing_id: string;
  run: string;
  worker: string | null;
  source: string;
  time: string | null;
  arrival_time: string | null;
  log_excerpt?: string | null;
  normalized?: Record<string, Record<string, unknown>>;
  counts: Record<string, number>;
  matches: Match[];
  revision: number | null;
  bundle_sha256: string | null;
  availability: string;
};
export type EventDetail = EventRow & {
  pipeline_diagnostics?: PipelineDiagnosticData;
  member_previews?: (string | null)[];
  linked_member_indices?: number[];
  linked_manifest_output_id?: string | null;
  explanations_limited?: boolean;
  dispositions?: { kind: string; action?: string; code?: string }[];
  unit_id?: string | null;
  plan_sha256?: string;
  retention_status?: "unavailable";
  retention_checked_at?: number;
  incarnation?: string;
  projection_input?: unknown;
  time_basis?: string;
  kind?: string;
  members?: Member[];
  outputs?: {
    kind: string;
    id: string;
    reference: Ref | null;
    category?: string;
    rule_set?: unknown;
    inner_key?: string;
    matched_detection_id?: string;
  }[];
  command_sha256?: string | null;
  versions?: Record<string, unknown>;
  assembly?: Record<string, unknown> | null;
  policies?: { bundle_sha256: string; revision: number }[];
};
export type Page<T> = {
  items: T[];
  next_cursor: string | null;
  snapshot: string;
  coverage: {
    archive_head?: number | null;
    window_start?: number | null;
    window_end?: number | null;
    status: string;
    observed_at: string | number;
    start: string | number | null;
    end: string | number | null;
  };
};
const outcomes = [
  "matched",
  "unmatched",
  "inapplicable",
  "configuration_blocked",
  "quality_skipped",
  "evaluation_error",
];
const filterKeys = [
  "source",
  "run",
  "rule",
  "outcome",
  "start",
  "end",
  "time_basis",
  "topic",
  "topic_id",
  "deployment",
  "offset_start",
  "offset_end",
] as const;
const clearSelection = {
  compare: null,
  cursor: null,
  node: null,
  event: null,
  member: null,
  snapshot: null,
  input_cursor: null,
};
function filters(p: URLSearchParams) {
  return Object.fromEntries(filterKeys.map((k) => [k, p.get(k)]));
}
const asUTCInput = (n: string | null) =>
  n && Number.isFinite(+n) && Math.abs(+n) < 8640000000000
    ? new Date(+n * 1000).toISOString().slice(0, 19)
    : "";
const fromUTCInput = (s: FormDataEntryValue | null) =>
  s ? Math.floor(Date.parse(String(s) + "Z") / 1000) : null;

export function References({ members }: { members: Member[] }) {
  return (
    <ol className="references">
      {members.map((m, i) => {
        const wire = m.reference && "topic" in m.reference ? m.reference : null;
        const obj =
          m.reference && "object_sha256" in m.reference ? m.reference : null;
        const range = obj?.byte_range ?? m.byte_range;
        return (
          <li key={m.record_id + i}>
            <strong>
              {wire
                ? wire.topic +
                  " · partition " +
                  (wire.partition ?? 0) +
                  " · offset " +
                  wire.offset
                : obj
                  ? "Referenced evidence object"
                  : "Original evidence reference"}
            </strong>
            <details>
              <summary>Record identifiers and reference</summary>
              <Facts
                values={{
                  "Record ID": m.record_id,
                  "Evidence SHA-256": m.evidence_sha256,
                  ...(wire
                    ? {
                        "Wire SHA-256": wire.value_sha256,
                        "Topic ID": wire.topic_id,
                        "Cluster ID": wire.cluster_id,
                      }
                    : {}),
                  ...(obj || m.object_sha256
                    ? {
                        "Object SHA-256": obj?.object_sha256 ?? m.object_sha256,
                      }
                    : {}),
                  ...(range
                    ? {
                        "Byte range":
                          range.offset + " + " + range.length + " bytes",
                      }
                    : {}),
                }}
              />
            </details>
            {m.retention_occurrences?.map((occurrence) => (
              <div
                className="retention"
                key={[
                  occurrence.managed_id,
                  occurrence.topic_id,
                  occurrence.partition,
                  occurrence.offset,
                ].join("/")}
              >
                <h4>Managed archive occurrence</h4>
                <strong>
                  {occurrence.state === "retired"
                    ? "Retired from this archive"
                    : occurrence.state === "retained"
                      ? "Retained in this archive"
                      : "Unavailable in this archive"}
                </strong>
                <p className="scope">
                  {occurrence.topic} · partition {occurrence.partition} · offset{" "}
                  {occurrence.offset} · {utc(occurrence.observed_at)}
                </p>
                <details>
                  <summary>Receipt identifiers and coordinates</summary>
                  <Facts
                    values={{
                      "Managed archive": occurrence.managed_id,
                      "Archive binding": occurrence.archive_binding_sha256,
                      "Observed at (UTC)": utc(occurrence.observed_at),
                      Topic: occurrence.topic,
                      "Topic ID": occurrence.topic_id,
                      "Kafka cluster": occurrence.cluster_id,
                      "Retained floor": occurrence.retained_floor,
                      "Segment SHA-256": occurrence.segment_sha256,
                      ...(occurrence.retirement_id
                        ? {
                            "Retirement ID": occurrence.retirement_id,
                            "Retired by sequence":
                              occurrence.retired_by_sequence,
                          }
                        : {}),
                      Partition: occurrence.partition,
                      Offset: occurrence.offset,
                      "Wire SHA-256": occurrence.value_sha256,
                      ...(occurrence.retirement_sequence != null
                        ? {
                            "Retirement sequence":
                              occurrence.retirement_sequence,
                          }
                        : {}),
                    }}
                  />
                </details>
              </div>
            ))}
            {m.evidence_source != null && (
              <RecordDetails
                title="Evidence source"
                value={m.evidence_source}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}
function projectedSummary(row: EventRow) {
  const n = row.normalized;
  const values = [
    n?.event?.action,
    n?.process?.name ?? n?.process?.executable,
    n?.host?.hostname ?? n?.host?.name,
    n?.user?.name,
    n?.event?.code,
  ];
  return values
    .filter((v) => typeof v === "string" || typeof v === "number")
    .join(" · ");
}
function Normalized({
  row,
  projection,
  investigate,
}: {
  row: EventRow;
  projection: boolean;
  investigate: (kind: string) => void;
}) {
  const pivots = new Map(
    entities(row).map((entity) => {
      const host = row.normalized?.host;
      const field = {
        host:
          typeof host?.hostname === "string" && host.hostname.trim()
            ? "host.hostname"
            : "host.name",
        process: "process.pid",
        user: "user.name",
        executable: "process.executable",
      }[entity.kind];
      return [field, entity];
    }),
  );
  const fields = Object.entries(row.normalized ?? {}).flatMap(
    ([group, fields]) =>
      Object.entries(fields).flatMap(([key, value]) =>
        value && typeof value === "object" && !Array.isArray(value)
          ? Object.entries(value).map(([sub, entry]) => [
              group + "." + key + "." + sub,
              entry,
            ])
          : [[group + "." + key, value]],
      ),
  );
  return fields.length ? (
    <>
      <h4>{projection ? "Projected fields" : "Normalized event fields"}</h4>
      <Facts
        values={Object.fromEntries(
          fields.map(([key, value]) => {
            const label = Array.isArray(value)
              ? value.join(", ")
              : String(value);
            const entity = pivots.get(key);
            return [
              key,
              entity && row.time ? (
                <button
                  className="field-pivot"
                  aria-label={
                    "Show surrounding activity for " + key + " " + label
                  }
                  onClick={() => investigate(entity.kind)}
                >
                  {label}
                </button>
              ) : (
                label
              ),
            ];
          }),
        )}
      />
    </>
  ) : null;
}
type Original = {
  record_id: string;
  evidence_sha256: string;
  encoding: "utf-8" | "base64";
  content: string;
  byte_length: number;
  shown_bytes: number;
  truncated: boolean;
};
function InputNode({
  read,
  d,
  params,
  snapshot,
  profile,
  refresh,
  investigate,
}: {
  investigate: (kind: string) => void;
  read: Connection;
  d: EventDetail;
  params: URLSearchParams;
  snapshot: string;
  profile: string;
  refresh: number;
}) {
  const members = d.members ?? [];
  const requested = Number(params.get("member") ?? 0);
  const selected =
    Number.isInteger(requested) && requested >= 0 && requested < members.length
      ? requested
      : 0;
  const member = members[selected];
  const original = useResource<Original>(
    read,
    member && profile === "archive"
      ? api("originals/" + encodeURIComponent(d.id), {
          snapshot,
          member: selected,
        })
      : null,
    refresh,
  );
  const data = original.data;
  const valid =
    data &&
    member &&
    data.record_id === member.record_id &&
    data.evidence_sha256 === member.evidence_sha256;
  return (
    <details open data-inspector="member" tabIndex={-1}>
      <summary>Input records</summary>
      {members.length > 1 && (
        <label>
          Original record
          <select
            data-member-selector=""
            aria-label="Original record"
            value={selected}
            onChange={(e) => {
              location.hash = link(params, "events", {
                member: Number(e.target.value),
                node: null,
              });
            }}
          >
            {members.map((m, i) => (
              <option key={i} value={i}>
                Record {i + 1} of {members.length}
                {m.reference && "topic" in m.reference
                  ? " · offset " + m.reference.offset
                  : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {profile === "archive" && member && (
        <>
          <h4>Original log</h4>
          {original.loading && !data && <p role="status">Reading original…</p>}
          {valid ? (
            <>
              <pre data-original="" className="original-log">
                {data.content}
              </pre>
              <p className="scope">
                {data.encoding === "base64"
                  ? "Base64 representation"
                  : "UTF-8 text"}{" "}
                ·{" "}
                {data.truncated
                  ? data.shown_bytes +
                    " of " +
                    data.byte_length +
                    " bytes shown"
                  : data.byte_length + " bytes"}
              </p>
            </>
          ) : (
            (original.error || data) && (
              <p role="status" className="notice">
                Original log unavailable ·{" "}
                {original.error ??
                  "Evidence identity differs from the selected record."}
              </p>
            )
          )}
        </>
      )}
      {profile === "search" && (
        <p className="scope">
          The search projection supplies fields. Original log availability
          requires a verified archive occurrence.
        </p>
      )}
      <div data-inspector="normalized" tabIndex={-1}>
        {Object.keys(d.normalized ?? {}).length > 0 ? (
          <Normalized
            row={d}
            projection={profile === "search"}
            investigate={investigate}
          />
        ) : (
          d.event_id && (
            <p className="scope">
              Normalized event fields are unavailable for this occurrence.
            </p>
          )
        )}
      </div>
      {d.retention_status === "unavailable" && (
        <p className="notice" role="status">
          Managed archive receipts unavailable
          {d.retention_checked_at != null
            ? " · checked " + utc(d.retention_checked_at)
            : ""}
          .
        </p>
      )}
      {member ? (
        <References members={[member]} />
      ) : (
        <p>Original membership is unavailable in this profile.</p>
      )}
    </details>
  );
}

function Detail({
  read,
  params,
  snapshot,
}: {
  read: Connection;
  params: URLSearchParams;
  snapshot: string;
}) {
  const id = params.get("event");
  const profile = params.get("profile") ?? "archive";
  const [refresh, setRefresh] = useState(0);
  const [activityRequest, setActivityRequest] = useState<{
    kind: string;
  } | null>(null);
  const result = useResource<EventDetail>(
    read,
    id && snapshot
      ? api("events/" + encodeURIComponent(id).replace("%3A", ":"), {
          profile,
          snapshot,
        })
      : null,
    refresh,
  );
  const d = result.data;
  const arrival = d?.arrival_time
    ? Math.floor(Date.parse(d.arrival_time) / 1000)
    : NaN;
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    panel.current?.focus();
  }, [id]);
  const graph = useMemo(
    () =>
      d
        ? buildEvidenceGraph(d, profile === "search" ? "search" : "archive")
        : null,
    [d, profile],
  );
  const selected = graph?.nodes.find((n) => n.id === params.get("node"));
  const lastNode = useRef<string | null>(null);
  function showInspector(node: EvidenceNode) {
    const { kind, index } = node.target;
    const indexed =
      index != null && ["output", "match", "disposition"].includes(kind);
    const selector =
      '[data-inspector="' +
      kind +
      '"]' +
      (indexed ? '[data-index="' + index + '"]' : "");
    const target = panel.current?.querySelector<HTMLElement>(selector);
    if (!target) return;
    for (let el: HTMLElement | null = target; el; el = el.parentElement) {
      if (el instanceof HTMLDetailsElement) el.open = true;
    }
    const first = target.firstElementChild;
    if (first instanceof HTMLDetailsElement) first.open = true;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "start", inline: "nearest" });
  }
  function returnToGraph(id: string) {
    const target = Array.from(
      panel.current?.querySelectorAll<HTMLButtonElement>("[data-node-id]") ??
        [],
    ).find((b) => b.dataset.nodeId === id);
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  useEffect(() => {
    if (selected) {
      lastNode.current = selected.id;
      showInspector(selected);
    } else if (lastNode.current) {
      // A manual member change should leave the operator in that selector.
      if (
        document.activeElement !==
        panel.current?.querySelector("[data-member-selector]")
      )
        returnToGraph(lastNode.current);
      lastNode.current = null;
    }
  }, [selected?.id]);
  function inspectNode(node: EvidenceNode) {
    const href = link(params, "events", {
      node: node.id,
      member:
        node.target.kind === "member"
          ? (node.target.index ?? 0)
          : params.get("member"),
    });
    if (href === location.hash) showInspector(node);
    else location.hash = href;
  }

  return (
    <aside
      ref={panel}
      tabIndex={-1}
      className="trace"
      aria-label="Processing trace"
      onKeyDown={(e) => {
        if (e.key === "Escape" && selected) {
          e.preventDefault();
          returnToGraph(selected.id);
        }
      }}
    >
      <div className="section-head">
        <h2>Processing trace</h2>
        <button onClick={() => setRefresh((n) => n + 1)}>Refresh trace</button>
        <a
          href={link(params, "events", {
            event: null,
            node: null,
            member: null,
          })}
        >
          Close trace
        </a>
      </div>
      <State request={result} />
      {d && (
        <>
          <p className="trace-source">{d.source}</p>
          <p className="scope">
            {utc(d.time ?? d.arrival_time)} ·{" "}
            <span>{d.availability.replaceAll("_", " ")}</span>
          </p>
          {graph && (
            <WorkflowGraph
              graph={graph}
              selected={selected?.id ?? null}
              onInspect={inspectNode}
              onList={() => {
                panel.current
                  ?.querySelector<HTMLElement>(".inspector-head")
                  ?.focus();
              }}
            />
          )}
          {d.event_id && (
            <SurroundingActivity
              key={profile + d.id + snapshot}
              read={read}
              params={params}
              event={d}
              request={activityRequest}
              snapshot={snapshot}
            />
          )}
          {profile === "archive" && Number.isFinite(arrival) && (
            <a
              className="coverage-action"
              href={link(new URLSearchParams(), "overview", {
                source: d.source,
                start: Math.max(0, arrival - 300),
                end: arrival + 300,
              })}
            >
              Inspect source coverage around arrival
            </a>
          )}
          {d.event_id && (
            <EventComparison
              read={read}
              params={params}
              snapshot={snapshot}
              current={d}
            />
          )}
          {d.pipeline_diagnostics && (
            <PipelineDiagnostics diagnostics={d.pipeline_diagnostics} />
          )}
          <div
            tabIndex={-1}
            className={
              "section-head inspector-head" + (selected ? " pinned" : "")
            }
          >
            <h3>Trace details</h3>
            {selected && (
              <button
                className="secondary"
                onClick={() => returnToGraph(selected.id)}
              >
                Return to workflow
              </button>
            )}
          </div>
          {d.matches.length > 0 && (
            <button
              className="secondary"
              onClick={() => {
                const target =
                  panel.current?.querySelector<HTMLElement>(".matched-rule");
                const group = target?.closest("details");
                if (group) group.open = true;
                target?.focus();
              }}
            >
              Inspect matched {d.matches.length === 1 ? "rule" : "rules"}
            </button>
          )}
          <ol className="flow" aria-label="Recorded processing flow">
            <li>
              <InputNode
                investigate={(kind) => setActivityRequest({ kind })}
                read={read}
                d={d}
                params={params}
                snapshot={snapshot}
                profile={profile}
                refresh={refresh}
              />
            </li>
            {d.assembly && (
              <li data-inspector="assembly" tabIndex={-1}>
                <details>
                  <summary>Assembly and closure</summary>
                  <Facts
                    values={Object.fromEntries(
                      ["mode", "closure", "quality", "assembler_version"]
                        .filter((k) => typeof d.assembly?.[k] === "string")
                        .map((k) => [
                          k.replaceAll("_", " "),
                          String(d.assembly?.[k]).replaceAll("_", " "),
                        ]),
                    )}
                  />
                  <RecordDetails
                    title="Assembly metadata and identifiers"
                    value={d.assembly}
                  />
                </details>
              </li>
            )}
            {Object.keys(d.counts).length > 0 && (
              <li data-inspector="evaluation" tabIndex={-1}>
                <RuleEvaluation
                  counts={d.counts}
                  matches={d.matches}
                  limited={d.explanations_limited}
                  originals={
                    profile === "archive"
                      ? {
                          read,
                          snapshot,
                          occurrence: d.id,
                          members: d.members ?? [],
                          linked: d.linked_member_indices ?? [],
                          refresh,
                        }
                      : undefined
                  }
                  projection={profile === "search"}
                />
              </li>
            )}
            {!!d.outputs?.length && (
              <li>
                <details>
                  <summary>Recorded outputs · {d.outputs.length}</summary>
                  <ul>
                    {d.outputs.map((o, i) => (
                      <li
                        key={i}
                        data-inspector="output"
                        data-index={i}
                        tabIndex={-1}
                      >
                        <strong>
                          {o.kind === "manifest"
                            ? "Assembly manifest"
                            : o.kind.replaceAll("_", " ") + " output"}
                        </strong>
                        {o.kind === "detection" && (
                          <p>
                            {
                              d.matches.find(
                                (m) =>
                                  m.detection_id ===
                                  (profile === "search"
                                    ? o.id
                                    : o.matched_detection_id),
                              )?.title
                            }
                          </p>
                        )}
                        {o.kind === "manifest" &&
                          d.pipeline_diagnostics?.closure && (
                            <p>
                              Assembly closed by{" "}
                              {d.pipeline_diagnostics.closure.replaceAll(
                                "_",
                                " ",
                              )}
                              .
                            </p>
                          )}
                        {o.reference && (
                          <p className="scope">
                            {o.reference.topic} · partition{" "}
                            {o.reference.partition ?? 0} · offset{" "}
                            {o.reference.offset}
                          </p>
                        )}
                        {o.category && " · " + o.category.replaceAll("_", " ")}
                        <RecordDetails
                          title="Output reference and identifiers"
                          value={o}
                        />
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            )}
            {!!d.dispositions?.length && (
              <li>
                <details open>
                  <summary>Recorded dispositions</summary>
                  <ul>
                    {d.dispositions.map((entry, i) => (
                      <li
                        key={i}
                        data-inspector="disposition"
                        data-index={i}
                        tabIndex={-1}
                      >
                        <strong>{entry.kind}</strong> ·{" "}
                        {entry.action ?? entry.code}
                        <RecordDetails
                          title="Disposition reference"
                          value={entry}
                        />
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            )}
          </ol>
          <details>
            <summary>Trace identifiers and versions</summary>
            <Facts
              values={{
                "Event ID": d.event_id,
                "Processing ID": d.processing_id,
                "Original run": d.run,
                Worker: d.worker,
                Incarnation: d.incarnation,
                "Time basis": d.time_basis,
                "Arrival time (UTC)": utc(d.arrival_time),
                "Plan SHA-256": d.plan_sha256,
                "Bundle SHA-256": d.bundle_sha256,
                "Command revision": d.revision,
                "Signed command": d.command_sha256,
              }}
            />
            {d.versions && (
              <RecordDetails title="Processing versions" value={d.versions} />
            )}
            {d.projection_input != null && (
              <RecordDetails
                title="Search projection input"
                value={d.projection_input}
              />
            )}
          </details>
          {profile === "archive" &&
            d.unit_id &&
            d.availability === "verified" && (
              <a
                className="action"
                href={link(params, "replays", {
                  input_event: d.id,
                  input_snapshot: snapshot,
                  replay_worker: d.worker,
                  replay_run: d.run,
                  input_cursor: null,
                  job: null,
                })}
              >
                Select retained inputs
              </a>
            )}
          {profile === "search" && (
            <p>
              Inspect verified archive inputs under{" "}
              <a
                href={link(params, "replays", {
                  input_event: null,
                  input_snapshot: null,
                  replay_worker: null,
                  replay_run: d.run,
                  input_cursor: null,
                  job: null,
                })}
              >
                Replays
              </a>
              .
            </p>
          )}
        </>
      )}
    </aside>
  );
}

export function Events({
  read,
  params,
}: {
  read: Connection;
  params: URLSearchParams;
}) {
  const profile = params.get("profile") ?? "archive";
  const [retry, setRetry] = useState(0);
  const [formError, setFormError] = useState("");
  const inputs = profile === "archive" && params.get("listing") === "inputs";
  const route = params.toString();
  // Pinning a catalog or opening a trace must preserve the operator's draft filters.
  const formKey = JSON.stringify([
    profile,
    ...filterKeys.map((k) => params.get(k)),
    params.get("limit"),
  ]);
  useEffect(() => {
    setFormError("");
  }, [route]);
  const result = useResource<Page<EventRow>>(
    read,
    api(inputs ? "inputs" : "events", {
      profile,
      ...filters(params),
      limit: params.get("limit") ?? 25,
      cursor: params.get("cursor"),
      snapshot: params.get("snapshot"),
    }),
    retry,
  );
  const page = result.data;
  // Pin the first page in this history entry, so Back and refresh can restore it.
  useEffect(() => {
    if (
      page?.snapshot &&
      !params.get("snapshot") &&
      location.hash.slice(1) === route
    ) {
      window.history.replaceState(
        null,
        "",
        link(params, "events", { snapshot: page.snapshot }),
      );
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    }
  }, [page?.snapshot, route]);
  function apply(data: FormData) {
    const start = fromUTCInput(data.get("start")),
      end = fromUTCInput(data.get("end"));
    if (
      (start == null) !== (end == null) ||
      (start != null && end != null && (end <= start || end - start > 86400))
    ) {
      setFormError("Choose both UTC endpoints within a 24-hour window.");
      return;
    }
    const changes: Changes = { ...clearSelection, start, end };
    for (const k of ["source", "run", "rule", "outcome", "limit"])
      changes[k] = String(data.get(k) ?? "").trim();
    if (data.get("profile") !== profile) {
      Object.assign(changes, {
        profile: String(data.get("profile")),
        topic: null,
        topic_id: null,
        deployment: null,
        time_basis: null,
        offset_start: null,
        offset_end: null,
      });
    }
    location.hash = link(params, "events", changes);
  }
  function refresh() {
    const href = link(params, "events", clearSelection);
    if (href === location.hash) setRetry((r) => r + 1);
    else location.hash = href;
  }
  return (
    <>
      <section className="query-toolbar" aria-label="Log query">
        <button className="refresh-timeline secondary" onClick={refresh}>
          Refresh timeline
        </button>
        <details className="query-controls">
          <summary>
            Filter logs{" "}
            <span className="scope">
              {" "}
              ·{" "}
              {profile === "search" ? "Search projection" : "Verified archive"}
              {params.get("source") && " · " + params.get("source")}
              {params.has("run") && " · Run selected"}
              {params.has("rule") && " · Rule selected"}
              {params.has("start") && " · Time window selected"}
              {params.has("topic") && " · Partition selected"}
              {params.get("outcome") &&
                " · " + params.get("outcome")?.replaceAll("_", " ")}
            </span>
          </summary>
          <form
            key={formKey}
            onSubmit={(e) => {
              e.preventDefault();
              apply(new FormData(e.currentTarget));
            }}
          >
            <div className="filter-grid">
              <label>
                Evidence profile
                <select
                  aria-label="Evidence profile"
                  name="profile"
                  defaultValue={profile}
                >
                  <option value="archive">Verified archive</option>
                  <option value="search">Search projection</option>
                </select>
              </label>
              <label>
                Source
                <input
                  name="source"
                  defaultValue={params.get("source") ?? ""}
                  placeholder="Namespace/instance"
                />
              </label>
              <label>
                Recorded outcome
                <select
                  aria-label="Recorded outcome"
                  name="outcome"
                  defaultValue={params.get("outcome") ?? ""}
                >
                  <option value="">All outcomes</option>
                  {outcomes.map((x) => (
                    <option key={x} value={x}>
                      {x.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <details className="more-filters">
              <summary>More filters</summary>
              <div className="filter-grid">
                <label>
                  Original run
                  <input name="run" defaultValue={params.get("run") ?? ""} />
                </label>
                <label>
                  Matched rule ID
                  <input name="rule" defaultValue={params.get("rule") ?? ""} />
                </label>
                <label>
                  Page size
                  <select
                    aria-label="Page size"
                    name="limit"
                    defaultValue={params.get("limit") ?? 25}
                  >
                    {[2, 10, 25, 50, 100].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <label>
                  From (UTC)
                  <input
                    name="start"
                    type="datetime-local"
                    step="1"
                    defaultValue={asUTCInput(params.get("start"))}
                  />
                </label>
                <label>
                  Until (UTC, exclusive)
                  <input
                    name="end"
                    type="datetime-local"
                    step="1"
                    defaultValue={asUTCInput(params.get("end"))}
                  />
                </label>
              </div>
            </details>
            {formError && <p role="alert">{formError}</p>}
            <button>Apply filters</button>
            {(params.has("topic") || params.has("time_basis")) && (
              <p>
                Archive observation · {params.get("topic")} · offsets [
                {params.get("offset_start") ?? "?"},{" "}
                {params.get("offset_end") ?? "?"}){" "}
                <a
                  href={link(params, "events", {
                    ...clearSelection,
                    topic: null,
                    topic_id: null,
                    deployment: null,
                    time_basis: null,
                    offset_start: null,
                    offset_end: null,
                  })}
                >
                  Clear observation filter
                </a>
              </p>
            )}
          </form>
        </details>
      </section>
      <div
        className={
          params.has("event") ? "investigation split" : "investigation"
        }
      >
        <section>
          <div className="section-head">
            <h2>{inputs ? "Retained inputs" : "Event timeline"}</h2>
            {profile === "archive" && (
              <div className="list-mode" aria-label="Timeline contents">
                {[
                  ["decisions", "Evaluated events"],
                  ["inputs", "Retained inputs"],
                ].map(([value, label]) => (
                  <a
                    key={value}
                    aria-current={
                      (inputs ? "inputs" : "decisions") === value
                        ? "page"
                        : undefined
                    }
                    href={link(params, "events", {
                      ...clearSelection,
                      listing: value === "inputs" ? value : null,
                    })}
                  >
                    {label}
                  </a>
                ))}
              </div>
            )}
          </div>
          {params.has("compare") && !params.has("event") && (
            <p className="notice">
              An event is pinned. Open another event on this timeline to compare
              it.{" "}
              <a href={link(params, "events", { compare: null })}>
                Clear comparison
              </a>
            </p>
          )}
          <State request={result}>
            <button onClick={refresh}>Start a fresh query</button>
          </State>
          {page && (
            <>
              <p className="scope">
                {page.coverage.status} · observed{" "}
                {utc(page.coverage.observed_at)}
              </p>
              {page.coverage.window_start != null && (
                <p className="scope">
                  Window {utc(page.coverage.window_start)} –{" "}
                  {utc(page.coverage.window_end)} · UTC
                </p>
              )}
              {params.has("offset_end") &&
                page.coverage.archive_head != null &&
                Number(params.get("offset_end")) >
                  page.coverage.archive_head && (
                  <p className="notice">
                    The verified archive head is {page.coverage.archive_head}.
                    Some selected records are still outside this snapshot.
                    Refresh the timeline after archival catches up.
                  </p>
                )}
              {!inputs && (
                <DetectionGroups
                  read={read}
                  params={params}
                  snapshot={page.snapshot}
                />
              )}
              {page.items.length === 0 ? (
                <p>
                  {inputs
                    ? "No retained inputs in this scope."
                    : "No recorded events in this scope."}
                </p>
              ) : (
                <div className="table-scroll">
                  <table data-route={route}>
                    <thead>
                      <tr>
                        <th>Time (UTC)</th>
                        <th>Source</th>
                        <th>Log content</th>
                        <th>Recorded outcomes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {page.items.map((row) => (
                        <tr
                          key={row.id}
                          data-occurrence={row.id}
                          data-event={row.event_id}
                          data-run={row.run}
                          className={
                            row.id === params.get("event") ? "selected" : ""
                          }
                        >
                          <td className="time-cell">
                            <time
                              dateTime={
                                row.time ?? row.arrival_time ?? undefined
                              }
                            >
                              {utc(row.time ?? row.arrival_time)
                                .split("T")
                                .map((part, i) => (
                                  <span key={i}>{part.replace(/Z$/, "")}</span>
                                ))}
                            </time>
                            {!row.time && row.arrival_time && (
                              <small>Arrival</small>
                            )}
                          </td>
                          <td className="source-cell">
                            <strong>{row.source}</strong>
                          </td>
                          <td className="log-cell">
                            <a
                              href={link(params, "events", {
                                event: row.id,
                                member: null,
                                node: null,
                                snapshot: page.snapshot,
                              })}
                            >
                              {row.log_excerpt ||
                                projectedSummary(row) ||
                                (row.event_id
                                  ? "Inspect recorded event"
                                  : "Inspect retained input")}
                            </a>
                            {profile === "search" && (
                              <small>Projected fields</small>
                            )}
                          </td>
                          <td>
                            {Object.keys(row.counts).length === 0 && (
                              <span>
                                {row.availability.replaceAll("_", " ")}
                              </span>
                            )}
                            {Object.entries(row.counts)
                              .filter(([, v]) => v > 0)
                              .map(([k, v]) => (
                                <span className={"count " + k} key={k}>
                                  {v} {k.replaceAll("_", " ")}
                                </span>
                              ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="pager">
                {page.next_cursor && (
                  <a
                    href={link(params, "events", {
                      cursor: page.next_cursor,
                      snapshot: page.snapshot,
                      event: null,
                      node: null,
                      member: null,
                    })}
                  >
                    Next page
                  </a>
                )}
                {params.has("cursor") && (
                  <a
                    href={link(params, "events", {
                      cursor: null,
                      event: null,
                      node: null,
                      member: null,
                    })}
                  >
                    First page
                  </a>
                )}
              </div>
            </>
          )}
        </section>
        {params.has("event") && (
          <Detail
            key={params.get("event")}
            read={read}
            params={params}
            snapshot={params.get("snapshot") ?? page?.snapshot ?? ""}
          />
        )}
      </div>
    </>
  );
}
