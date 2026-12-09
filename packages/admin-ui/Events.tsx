import { useEffect, useRef, useState } from "react";
import {
  api,
  Facts,
  link,
  RecordDetails,
  short,
  State,
  utc,
  useResource,
  type Changes,
  type Connection,
} from "./console";

export type Match = { id: string; revision: string; detection_id: string };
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
  counts: Record<string, number>;
  matches: Match[];
  revision: number | null;
  bundle_sha256: string | null;
  availability: string;
};
export type EventDetail = EventRow & {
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
  cursor: null,
  event: null,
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
                  ? { "Object SHA-256": obj?.object_sha256 ?? m.object_sha256 }
                  : {}),
                ...(range
                  ? {
                      "Byte range":
                        range.offset + " + " + range.length + " bytes",
                    }
                  : {}),
              }}
            />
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
                          "Retired by sequence": occurrence.retired_by_sequence,
                        }
                      : {}),
                    Partition: occurrence.partition,
                    Offset: occurrence.offset,
                    "Wire SHA-256": occurrence.value_sha256,
                    ...(occurrence.retirement_sequence != null
                      ? {
                          "Retirement sequence": occurrence.retirement_sequence,
                        }
                      : {}),
                  }}
                />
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
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    panel.current?.focus();
  }, [id]);
  return (
    <aside
      ref={panel}
      tabIndex={-1}
      className="trace"
      aria-label="Processing trace"
    >
      <div className="section-head">
        <h2>Processing trace</h2>
        <button onClick={() => setRefresh((n) => n + 1)}>Refresh trace</button>
        <a href={link(params, "events", { event: null })}>Close trace</a>
      </div>
      <State request={result} />
      {d && (
        <>
          <Facts
            values={{
              "Event ID": d.event_id,
              "Processing ID": d.processing_id,
              Source: d.source,
              "Event time (UTC)": utc(d.time),
              "Time basis": d.time_basis,
              "Arrival time (UTC)": utc(d.arrival_time),
              "Original run": d.run,
              "Evidence availability": d.availability.replaceAll("_", " "),
            }}
          />
          <h3>Original evidence</h3>
          {d.retention_status === "unavailable" && (
            <p className="notice" role="status">
              Managed archive receipts unavailable
              {d.retention_checked_at != null
                ? " · checked " + utc(d.retention_checked_at)
                : ""}
              .
            </p>
          )}
          {d.members?.length ? (
            <References members={d.members} />
          ) : (
            <p>Original membership is unavailable in this profile.</p>
          )}
          {d.projection_input != null && (
            <RecordDetails
              title="Search projection input"
              value={d.projection_input}
            />
          )}
          <h3>Processing versions</h3>
          {d.versions && (
            <Facts
              values={Object.fromEntries(
                Object.entries(d.versions).map(([k, v]) => [
                  k,
                  typeof v === "object" ? JSON.stringify(v) : String(v),
                ]),
              )}
            />
          )}
          {d.assembly && (
            <RecordDetails title="Assembly and closure" value={d.assembly} />
          )}
          <h3>Recorded evaluation</h3>
          <Facts
            values={{
              Worker: d.worker,
              Incarnation: d.incarnation,
              "Plan SHA-256": d.plan_sha256,
              "Bundle SHA-256": d.bundle_sha256,
              "Command revision": d.revision,
              "Signed command": d.command_sha256,
            }}
          />
          <ul>
            {Object.entries(d.counts).map(([key, count]) => (
              <li key={key}>
                {key.replaceAll("_", " ")} · {count}
              </li>
            ))}
          </ul>
          {d.matches.length > 0 && (
            <>
              <h3>Matched rules</h3>
              <ul>
                {d.matches.map((m) => (
                  <li key={m.detection_id ?? m.id}>
                    <strong>{m.id}</strong>
                    <Facts
                      values={{
                        Revision: m.revision,
                        Detection: m.detection_id,
                      }}
                    />
                  </li>
                ))}
              </ul>
            </>
          )}
          {!!d.outputs?.length && (
            <>
              <h3>Recorded outputs</h3>
              <ul>
                {d.outputs.map((o, i) => (
                  <li key={i}>
                    {o.kind} · <code>{o.id}</code>
                    {o.category && (
                      <p>
                        Recorded category · {o.category.replaceAll("_", " ")}
                      </p>
                    )}
                    {o.rule_set != null && (
                      <RecordDetails
                        title="Recorded rule set"
                        value={o.rule_set}
                      />
                    )}
                    {o.reference && (
                      <RecordDetails
                        title="Output reference"
                        value={o.reference}
                      />
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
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
    api("events", {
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
      <section>
        <div className="section-head">
          <h2>Timeline filters</h2>
          <button onClick={refresh}>Refresh timeline</button>
        </div>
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
              Original run
              <input name="run" defaultValue={params.get("run") ?? ""} />
            </label>
            <label>
              Matched rule ID
              <input name="rule" defaultValue={params.get("rule") ?? ""} />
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
      </section>
      <div
        className={
          params.has("event") ? "investigation split" : "investigation"
        }
      >
        <section>
          <div className="section-head">
            <h2>Event timeline</h2>
          </div>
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
              {page.items.length === 0 ? (
                <p>No retained decisions in this scope.</p>
              ) : (
                <div className="table-scroll">
                  <table data-route={route}>
                    <thead>
                      <tr>
                        <th>Event time (UTC)</th>
                        <th>Source and event</th>
                        <th>Recorded outcomes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {page.items.map((row) => (
                        <tr
                          key={row.id}
                          data-occurrence={row.id}
                          data-run={row.run}
                          className={
                            row.id === params.get("event") ? "selected" : ""
                          }
                        >
                          <td>{utc(row.time)}</td>
                          <td>
                            <strong>{row.source}</strong>
                            <br />
                            <a
                              title={row.event_id}
                              aria-label={row.event_id}
                              href={link(params, "events", {
                                event: row.id,
                                snapshot: page.snapshot,
                              })}
                            >
                              {short(row.event_id)}
                            </a>
                            <div className="scope" title={row.run}>
                              Run {short(row.run)}
                            </div>
                          </td>
                          <td>
                            {Object.entries(row.counts)
                              .filter(([, v]) => v > 0)
                              .map(([k, v]) => (
                                <span className="count" key={k}>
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
                    })}
                  >
                    Next page
                  </a>
                )}
                {params.has("cursor") && (
                  <a
                    href={link(params, "events", { cursor: null, event: null })}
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
            read={read}
            params={params}
            snapshot={params.get("snapshot") ?? page?.snapshot ?? ""}
          />
        )}
      </div>
    </>
  );
}
