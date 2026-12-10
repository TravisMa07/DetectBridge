import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  link,
  State,
  utc,
  useResource,
  type Changes,
  type Connection,
} from "./console";
import type { EventDetail, EventRow } from "./Events";
import {
  scanOccurrences,
  type Scan,
  detectionGroups,
  entities,
  relatedActivity,
  surroundingWindow,
} from "./activityModel";

const PAGE_SIZE = 50;
type Scope = { read: Connection; params: URLSearchParams; snapshot: string };
function useEventScan(read: Connection, query: string | null) {
  const load = useCallback(
    (path: string, init?: RequestInit) =>
      scanOccurrences(read, new URL(path, location.origin), init),
    [read],
  );
  // useResource manages cancellation and discards rows from an earlier scope.
  return useResource<Scan>(load, query);
}

function ScanStatus({ scan }: { scan: Scan }) {
  return (
    <p className={scan.partial ? "notice" : "scope"}>
      {scan.partial ? "Partial results · " : ""}
      {scan.rows.length} occurrences examined in this snapshot.
      {scan.partial &&
        " The scan reached its page limit. Narrow the time window for a more complete result."}
      {scan.coverage.status !== "verified" &&
        scan.coverage.status !== "observed" &&
        " Coverage: " + scan.coverage.status.replaceAll("_", " ") + "."}
    </p>
  );
}

function occurrenceLabel(row: EventRow) {
  const fields = row.normalized;
  return (
    row.log_excerpt ||
    [
      fields?.event?.action,
      fields?.process?.executable,
      fields?.process?.name,
    ].find((value): value is string => typeof value === "string" && !!value) ||
    row.source
  );
}

function Occurrences({
  rows,
  params,
  snapshot,
  basis = "event",
}: {
  rows: EventRow[];
  params: URLSearchParams;
  snapshot: string;
  basis?: string;
}) {
  return (
    <ol className="activity-occurrences">
      {rows.map((row) => (
        <li key={row.id}>
          <a
            href={link(params, "events", {
              event: row.id,
              snapshot,
              member: null,
              node: null,
            })}
          >
            {occurrenceLabel(row)}
          </a>
          <small>
            {utc(basis === "arrival" ? row.arrival_time : row.time)} ·{" "}
            {row.source} · {row.counts?.matched ?? row.matches.length} recorded
            matches
          </small>
        </li>
      ))}
    </ol>
  );
}

export function SurroundingActivity({
  read,
  params,
  event,
  snapshot,
  request,
}: Scope & { event: EventDetail; request: { kind: string } | null }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState("host");
  const [minutes, setMinutes] = useState(5);
  const disclosure = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (!request || !disclosure.current) return;
    setKind(request.kind);
    disclosure.current.open = true;
    disclosure.current.querySelector("summary")?.focus();
  }, [request]);
  const options = entities(event);
  const selected = options.find((option) => option.kind === kind) ?? options[0];
  const window = surroundingWindow(event.time, minutes);
  const profile = params.get("profile") ?? "archive";
  const query =
    open && window && selected
      ? api("events", {
          profile,
          snapshot,
          start: Math.max(0, Number(window.start / 1_000_000_000n)),
          end: Number(window.end / 1_000_000_000n) + 1,
          limit: PAGE_SIZE,
          source: params.get("source"),
          run: params.get("run"),
          deployment: profile === "archive" ? params.get("deployment") : null,
        })
      : null;
  const scan = useEventScan(read, query);
  const rows =
    scan.data && window && selected
      ? relatedActivity(scan.data.rows, event, selected, window)
      : [];
  return (
    <details ref={disclosure} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Show surrounding activity</summary>
      {!window || !selected ? (
        <p className="scope">
          {!window
            ? "Event time is unavailable."
            : "No host, user name, executable path or host-scoped process ID was recorded."}
        </p>
      ) : (
        <>
          <div className="activity-controls">
            <label>
              Related by
              <select
                value={selected.kind}
                onChange={(e) => setKind(e.target.value)}
              >
                {options.map((option) => (
                  <option key={option.kind} value={option.kind}>
                    {option.kind} · {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Before and after event
              <select
                value={minutes}
                onChange={(e) => setMinutes(Number(e.target.value))}
              >
                {[1, 5, 15, 30].map((n) => (
                  <option key={n} value={n}>
                    {n} minutes
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="scope">
            {profile === "search" ? "Search" : "Archive"} · event time {minutes}{" "}
            minutes either side of {utc(event.time)}. Includes events with no
            matches.
            {params.has("source") && " Source: " + params.get("source") + "."}
            {params.has("run") && " Run filter applied."}
          </p>
          <p>
            Related by{" "}
            {selected.kind === "process"
              ? "the same recorded host and PID. A PID may be reused"
              : selected.kind === "user"
                ? "the same recorded user name and domain when available"
                : selected.kind === "executable"
                  ? "the same recorded executable path, which can appear across hosts and process instances"
                  : "the same recorded host name"}
            .
          </p>
          <State request={scan} />
          {scan.data && (
            <>
              <ScanStatus scan={scan.data} />
              {rows.length ? (
                <Occurrences rows={rows} params={params} snapshot={snapshot} />
              ) : (
                <p>
                  No other occurrence with this recorded value in the examined
                  events.
                </p>
              )}
            </>
          )}
        </>
      )}
    </details>
  );
}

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
];
export function DetectionGroups({ read, params, snapshot }: Scope) {
  const [open, setOpen] = useState(false);
  const profile = params.get("profile") ?? "archive";
  const scope: Changes = Object.fromEntries(
    filterKeys.map((key) => [key, params.get(key)]),
  );
  const basis = params.get("time_basis") ?? "event";
  const rule = params.get("rule");
  const scan = useEventScan(
    read,
    open
      ? api("events", { ...scope, profile, snapshot, limit: PAGE_SIZE })
      : null,
  );
  const result = useMemo(
    () => (scan.data ? detectionGroups(scan.data.rows, basis, rule) : null),
    [scan.data, basis, rule],
  );
  const coverage = scan.data?.coverage;
  const start = profile === "search" ? coverage?.start : coverage?.window_start;
  const end = profile === "search" ? coverage?.end : coverage?.window_end;
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Group detections by rule and host</summary>
      <State request={scan} />
      {scan.data && result && (
        <>
          <p className="scope">
            Current timeline filters · {basis} time
            {start != null &&
              end != null &&
              " · " + utc(start) + " – " + utc(end)}
            . Counts are distinct occurrences per rule revision and host.
          </p>
          <ScanStatus scan={scan.data} />
          {!result.groups.length && (
            <p>No detections with a recorded host in the examined events.</p>
          )}
          {result.groups.map((group) => (
            <details key={group.key}>
              <summary>
                {group.title} · {group.host} · {group.rows.length}{" "}
                {group.rows.length === 1 ? "occurrence" : "occurrences"}
              </summary>
              <p>
                First seen {utc(group.first)} · Last seen {utc(group.last)}
              </p>
              <details>
                <summary>Rule identifiers</summary>
                <p>
                  {group.rule} · {group.revision}
                </p>
              </details>
              <Occurrences
                rows={group.rows}
                params={params}
                snapshot={snapshot}
                basis={basis}
              />
            </details>
          ))}
          {!!result.unassigned.length && (
            <details>
              <summary>
                Host unavailable · {result.unassigned.length} ungrouped
                occurrences
              </summary>
              <Occurrences
                rows={result.unassigned}
                params={params}
                snapshot={snapshot}
                basis={basis}
              />
            </details>
          )}
        </>
      )}
    </details>
  );
}
