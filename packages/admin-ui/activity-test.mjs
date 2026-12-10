import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { transform } from "esbuild";

const source = await readFile(
  new URL("./activityModel.ts", import.meta.url),
  "utf8",
);
const { code } = await transform(source, { loader: "ts", format: "esm" });
const {
  entities,
  relatedActivity,
  detectionGroups,
  surroundingWindow,
  scanOccurrences,
} = await import(
  "data:text/javascript;base64," + Buffer.from(code).toString("base64")
);
const match = { id: "rule", revision: "A", title: "Observed match" };
function row(id, host, offset, matches = [match]) {
  return {
    id,
    normalized: {
      host: { name: host },
      process: { pid: 10 },
      user: { name: "sam", domain: "red" },
    },
    time: new Date(1700000000000 + offset * 1000).toISOString(),
    matches,
  };
}
const center = row("origin", "alpha", 0);
const earlier = row("earlier", "alpha", -300, []);
const later = row("later", "alpha", 300);
const unrelated = row("unrelated", "beta", 0);
const window = surroundingWindow(center.time, 5);
const options = entities(center);
assert.deepEqual(
  relatedActivity(
    [center, later, unrelated, earlier, earlier, row("outside", "alpha", -301)],
    center,
    options[0],
    window,
  ).map((r) => r.id),
  ["earlier", "later"],
);
assert.ok(
  !entities(row("no-host", "", 0)).some((item) => item.kind === "process"),
);
const audit = row("audit", "", 0);
audit.normalized = { process: { executable: "/usr/bin/whoami", pid: 12 } };
const executable = entities(audit)[0];
assert.equal(executable.kind, "executable");
const auditPeer = row("peer", "another-host", 1, []);
auditPeer.normalized.process.executable = "/usr/bin/whoami";
assert.deepEqual(
  relatedActivity([auditPeer, center], audit, executable, window).map(
    (r) => r.id,
  ),
  ["peer"],
);
const user = options.find((item) => item.kind === "user");
const process = options.find((item) => item.kind === "process");
const otherDomain = row("other-user", "alpha", 1);
otherDomain.normalized.user.domain = "blue";
assert.deepEqual(
  relatedActivity([otherDomain, unrelated], center, user, window).map(
    (r) => r.id,
  ),
  ["unrelated"],
);
assert.deepEqual(
  relatedActivity([otherDomain, unrelated], center, process, window).map(
    (r) => r.id,
  ),
  ["other-user"],
);
const dup = row("double", "alpha", 100, [match, match]);
const newer = row("revision", "alpha", -50, [{ ...match, revision: "B" }]);
const grouped = detectionGroups(
  [center, dup, dup, newer, unrelated, earlier, row("unknown", "", 0)],
  "event",
);
assert.deepEqual(
  grouped.groups.map((g) => g.rows.map((r) => r.id).sort()),
  [["double", "origin"], ["unrelated"], ["revision"]],
);
assert.equal(grouped.unassigned.length, 1);
assert.equal(grouped.groups[0].first, center.time);
assert.equal(grouped.groups[0].last, dup.time);
const firstNano = { ...center, time: "2026-01-01T00:00:00.123456788Z" };
const nextNano = { ...dup, time: "2026-01-01T00:00:00.123456789Z" };
assert.equal(
  detectionGroups([nextNano, firstNano], "event").groups[0].first,
  firstNano.time,
);
const beyondBoundary = { ...dup, time: "2026-01-01T00:05:00.123456789Z" };
assert.deepEqual(
  relatedActivity(
    [beyondBoundary],
    firstNano,
    options[0],
    surroundingWindow(firstNano.time, 5),
  ),
  [],
);
assert.equal(surroundingWindow(null, 5), null);
const scanUrl = () =>
  new URL(
    "https://example.test/v1/console/events?profile=search&snapshot=pit&limit=50",
  );
const scanned = [];
const page = {
  items: [center],
  coverage: { status: "observed" },
  snapshot: "pit",
};
const sample = await scanOccurrences(async (path) => {
  const query = new URL(path, "https://example.test").searchParams;
  assert.equal(query.get("profile"), "search");
  assert.equal(query.get("snapshot"), "pit");
  scanned.push(query.get("cursor"));
  return { ...page, next_cursor: scanned.length === 1 ? "next" : null };
}, scanUrl());
assert.equal(sample.partial, false);
assert.deepEqual(scanned, [null, "next"]);
let calls = 0;
const limited = await scanOccurrences(
  async () => ({ ...page, next_cursor: String(++calls) }),
  scanUrl(),
);
assert.equal(calls, 10);
assert.equal(limited.partial, true);
await assert.rejects(
  scanOccurrences(async () => ({ ...page, snapshot: "other" }), scanUrl()),
  /Snapshot changed/,
);
await assert.rejects(
  scanOccurrences(async () => ({ ...page, next_cursor: "same" }), scanUrl()),
  /Repeated page cursor/,
);
console.log("Analyst activity and detection grouping expectations passed.");
