import type { Connection } from "./console";
import type { Page, EventRow } from "./Events";

type Entity = {
  kind: "host" | "user" | "process" | "executable";
  key: string;
  label: string;
};
type TimeWindow = { start: bigint; end: bigint };

// Date.parse retains milliseconds. P13 also preserves the remaining six digits.
function nanoseconds(time: string | null) {
  if (!time) return null;
  const milliseconds = Date.parse(time);
  if (!Number.isFinite(milliseconds)) return null;
  const fraction = /\.(\d+)/.exec(time)?.[1] ?? "";
  return (
    BigInt(milliseconds) * 1_000_000n +
    BigInt(fraction.slice(3, 9).padEnd(6, "0"))
  );
}
function compareTimes(left: string | null, right: string | null) {
  const a = nanoseconds(left),
    b = nanoseconds(right);
  if (a === b) return 0;
  if (a === null) return -1;
  if (b === null) return 1;
  return a < b ? -1 : 1;
}

function text(value: unknown) {
  return typeof value === "string" && value.trim() ? value : null;
}

function hostName(row: EventRow) {
  const host = row.normalized?.host;
  return text(host?.hostname) ?? text(host?.name);
}

export function entities(row: EventRow): Entity[] {
  const result: Entity[] = [];
  const host = hostName(row);
  if (host) result.push({ kind: "host", key: host, label: host });
  const user = row.normalized?.user;
  const name = text(user?.name);
  if (name) {
    const domain = text(user?.domain);
    result.push({
      kind: "user",
      key: JSON.stringify([domain, name]),
      label: domain ? domain + "\\" + name : name,
    });
  }
  const pid = row.normalized?.process?.pid;
  if (host && typeof pid === "number" && Number.isSafeInteger(pid) && pid >= 0)
    result.push({
      kind: "process",
      key: JSON.stringify([host, pid]),
      label: "PID " + pid + " on " + host,
    });
  const executable = text(row.normalized?.process?.executable);
  if (executable)
    result.push({ kind: "executable", key: executable, label: executable });
  return result;
}

export function surroundingWindow(
  time: string | null,
  minutes: number,
): TimeWindow | null {
  const clock = nanoseconds(time);
  if (clock === null) return null;
  const radius = BigInt(minutes) * 60_000_000_000n;
  return { start: clock - radius, end: clock + radius };
}

export function relatedActivity(
  rows: EventRow[],
  anchor: EventRow,
  entity: Entity,
  window: TimeWindow,
) {
  const seen = new Set([anchor.id]);
  return rows
    .filter((row) => {
      const time = nanoseconds(row.time);
      if (
        seen.has(row.id) ||
        time === null ||
        time < window.start ||
        time > window.end
      )
        return false;
      seen.add(row.id);
      return entities(row).some(
        (other) => other.kind === entity.kind && other.key === entity.key,
      );
    })
    .sort(
      (left, right) =>
        compareTimes(left.time, right.time) || left.id.localeCompare(right.id),
    );
}

type DetectionGroup = {
  key: string;
  title: string;
  host: string;
  rule: string;
  revision: string;
  rows: EventRow[];
  first: string | null;
  last: string | null;
};

export function detectionGroups(
  rows: EventRow[],
  basis: string,
  rule?: string | null,
) {
  const grouped = new Map<string, DetectionGroup>();
  const seen = new Set<string>();
  const unassigned: EventRow[] = [];
  for (const row of rows) {
    if (seen.has(row.id)) continue;
    seen.add(row.id);
    const matches = row.matches.filter((match) => !rule || match.id === rule);
    if (!matches.length) continue;
    const host = hostName(row);
    if (!host) {
      unassigned.push(row);
      continue;
    }
    const occurrenceKeys = new Set<string>();
    for (const match of matches) {
      const key = JSON.stringify([host, match.id, match.revision]);
      if (occurrenceKeys.has(key)) continue;
      occurrenceKeys.add(key);
      let group = grouped.get(key);
      if (!group) {
        group = {
          key,
          host,
          title: match.title || "Recorded rule",
          rule: match.id,
          revision: match.revision,
          rows: [],
          first: null,
          last: null,
        };
        grouped.set(key, group);
      }
      group.rows.push(row);
      const time = basis === "arrival" ? row.arrival_time : row.time;
      if (time && nanoseconds(time) !== null) {
        if (!group.first || compareTimes(time, group.first) < 0)
          group.first = time;
        if (!group.last || compareTimes(time, group.last) > 0)
          group.last = time;
      }
    }
  }
  const groups = Array.from(grouped.values()).sort(
    (a, b) =>
      b.rows.length - a.rows.length ||
      compareTimes(b.last, a.last) ||
      a.key.localeCompare(b.key),
  );
  return { groups, unassigned };
}

export type Scan = {
  rows: EventRow[];
  partial: boolean;
  coverage: Page<EventRow>["coverage"];
};

export async function scanOccurrences(
  read: Connection,
  url: URL,
  init?: RequestInit,
): Promise<Scan> {
  const rows: EventRow[] = [];
  const cursors = new Set<string>();
  const snapshot = url.searchParams.get("snapshot");
  for (let pageNumber = 1; ; pageNumber++) {
    const page: Page<EventRow> = await read(url.pathname + url.search, init);
    if (page.snapshot !== snapshot)
      throw Error(
        "Snapshot changed during investigation. Refresh the timeline.",
      );
    rows.push(...page.items);
    const cursor = page.next_cursor;
    if (!cursor || pageNumber === 10)
      return { rows, partial: !!cursor, coverage: page.coverage };
    if (cursors.has(cursor))
      throw Error("Repeated page cursor. Refresh the timeline.");
    cursors.add(cursor);
    url.searchParams.set("cursor", cursor);
  }
}
