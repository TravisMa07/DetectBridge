// Assert logical and physical links independently of the renderer.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { transform } from "esbuild";

const source = await readFile(
  new URL("./evidenceGraph.ts", import.meta.url),
  "utf8",
);
const js = await transform(source, { loader: "ts", format: "esm" });
const { buildEvidenceGraph } = await import(
  "data:text/javascript;base64," + Buffer.from(js.code).toString("base64")
);

function location(topic, offset) {
  return {
    cluster_id: "cluster",
    topic_id: "uuid-" + topic,
    topic,
    partition: 0,
    offset,
    value_sha256: "a".repeat(64),
  };
}
const member = (i) => ({
  record_id: "record-" + i,
  evidence_sha256: "b".repeat(64),
  reference: location("raw", i),
});
const match = (i) => ({
  id: "rule-" + i,
  revision: "revision-" + i,
  detection_id: "det-" + i,
  title: "Policy " + i,
});
const detection = (i) => ({
  kind: "detection",
  id: "wire-" + i,
  inner_key: "det-" + i,
  matched_detection_id: "det-" + i,
  reference: location("out", i),
});
const output = (kind, i) => ({
  kind,
  id: "physical-" + kind + i,
  inner_key: "logical-" + kind + i,
  reference: location("out", i),
});
const manifest = output("manifest", 40);
const full = {
  id: "occ",
  run: "run",
  worker: "worker",
  source: "linux/audit",
  kind: "audit",
  event_id: "event",
  processing_id: "process",
  availability: "verified",
  counts: { matched: 2 },
  members: [member(2), member(7)],
  matches: [match(1), match(2)],
  outputs: [
    output("tagged", 30),
    manifest,
    detection(2),
    detection(1),
    output("processing", 50),
  ],
  linked_member_indices: [0, 1],
  linked_manifest_output_id: manifest.id,
};
function relations(graph) {
  const names = new Map(
    graph.nodes.map((n) => [n.id, n.kind + (n.target.index ?? "")]),
  );
  assert.equal(names.size, graph.nodes.length);
  assert.equal(new Set(graph.edges.map((e) => e.id)).size, graph.edges.length);
  return graph.edges
    .map((edge) => {
      assert.ok(
        names.has(edge.from) && names.has(edge.to),
        "missing visible endpoint",
      );
      return [names.get(edge.from), names.get(edge.to), edge.label].join(" / ");
    })
    .sort();
}
const graph = buildEvidenceGraph(full, "archive");
assert.deepEqual(
  relations(graph),
  [
    "input0 / manifest1 / Manifest member",
    "input1 / manifest1 / Manifest member",
    "manifest1 / event / Assembled event",
    "event / evaluation / Evaluated event",
    "evaluation / rule0 / Matched rule",
    "evaluation / rule1 / Matched rule",
    "rule0 / detection3 / Produced detection",
    "rule1 / detection2 / Produced detection",
    "evaluation / output0 / Published decision",
    "evaluation / output4 / Recorded diagnostic",
  ].sort(),
);
assert.equal(graph.omittedNodes + graph.omittedEdges, 0);
assert.deepEqual(
  graph.nodes.filter((n) => n.kind === "rule").map((n) => n.label),
  ["Policy 1", "Policy 2"],
);

const incomplete = buildEvidenceGraph(
  {
    ...full,
    availability: "receipt_unavailable",
    linked_member_indices: [1],
    outputs: [
      full.outputs[0],
      manifest,
      { ...detection(1), matched_detection_id: null },
    ],
  },
  "archive",
);
assert.ok(
  relations(incomplete).includes("input1 / manifest1 / Manifest member"),
);
assert.ok(
  !relations(incomplete).some(
    (x) => x.startsWith("input0 /") || x.endsWith("Produced detection"),
  ),
);
const unattested = buildEvidenceGraph(
  {
    ...full,
    linked_member_indices: undefined,
    linked_manifest_output_id: undefined,
    outputs: [manifest, detection(1), detection(1)],
  },
  "archive",
);
assert.ok(
  !relations(unattested).some(
    (x) =>
      x.startsWith("input") ||
      x.startsWith("manifest") ||
      x.endsWith("Produced detection"),
  ),
);
const ambiguousMatch = buildEvidenceGraph(
  { ...full, matches: [match(1), match(1)] },
  "archive",
);
assert.ok(
  !relations(ambiguousMatch).some((x) => x.endsWith("Produced detection")),
);
const standalone = buildEvidenceGraph(
  {
    ...full,
    kind: "windows",
    members: [member(0)],
    linked_member_indices: [0],
    outputs: [],
    linked_manifest_output_id: null,
  },
  "archive",
);
assert.equal(
  relations(standalone).filter((x) => x.endsWith("Normalized from")).length,
  1,
);

const indexed = buildEvidenceGraph(
  {
    ...full,
    availability: "projection_only",
    assembly: { manifest_id: "m" },
    worker: null,
    members: [{ ...member(0), reference: null }],
    outputs: [{ kind: "detection", id: "det-2", reference: null }],
  },
  "search",
);
assert.deepEqual(
  relations(indexed),
  [
    "input0 / event / Cited evidence",
    "manifest / event / Cited manifest",
    "event / evaluation / Evaluated event",
    "evaluation / rule0 / Matched rule",
    "evaluation / rule1 / Matched rule",
    "rule1 / detection0 / References detection",
  ].sort(),
);
assert.equal(
  indexed.nodes.find((n) => n.kind === "detection").label,
  "Detection reference",
);

const pending = {
  ...full,
  kind: "retained input",
  availability: "decision_unavailable",
  members: [member(9)],
  event_id: null,
  processing_id: null,
  outputs: [],
  matches: [],
  counts: {},
  linked_member_indices: [],
  linked_manifest_output_id: null,
  dispositions: [
    {
      kind: "receipt",
      id: "arrival",
      action: "record",
      reference: location("out", 8),
    },
    {
      kind: "preservation",
      id: "late",
      code: "late_evidence",
      original_event_id: "separate-event",
      reference: location("out", 9),
    },
    {
      kind: "quarantine",
      id: "quarantine",
      code: "unknown_location",
      reference: null,
    },
  ],
};
const late = buildEvidenceGraph(pending, "archive");
assert.deepEqual(
  late.nodes.map((n) => n.kind),
  ["input", "disposition", "disposition", "disposition"],
);
assert.deepEqual(relations(late), [
  "input0 / disposition0 / Recorded disposition",
  "input0 / disposition1 / Recorded disposition",
]);
assert.deepEqual(
  relations(
    buildEvidenceGraph(
      { ...pending, members: [member(9), member(10)] },
      "archive",
    ),
  ),
  [],
);

// The same pinned occurrence resolves to the same short deep-link selectors on reload.
assert.deepEqual(buildEvidenceGraph(structuredClone(full), "archive"), graph);
assert.ok(graph.nodes.every((n) => /^[a-z]+(?:-\d+)?$/.test(n.id)));
assert.equal(
  graph.nodes.find((n) => n.target.kind === "match" && n.target.index === 1).id,
  "rule-1",
);
const previewGraph = buildEvidenceGraph(
  {
    ...full,
    member_previews: ["type=SYSCALL msg=audit(1): status=0", "text type=PATH"],
  },
  "archive",
);
assert.deepEqual(
  previewGraph.nodes.filter((n) => n.kind === "input").map((n) => n.label),
  ["SYSCALL record 1", "Original record 2"],
);
assert.match(previewGraph.nodes[0].description, /Offset 2 · type=SYSCALL/);
assert.ok(
  !buildEvidenceGraph(
    { ...full, member_previews: ["private body"] },
    "search",
  ).nodes[0].description.includes("private body"),
);
const unprocessed = buildEvidenceGraph(
  { ...full, matches: [], outputs: [], counts: { unmatched: 2 } },
  "archive",
);
assert.ok(
  !unprocessed.nodes.some((n) => n.kind === "rule" || n.kind === "detection"),
);
const large = {
  ...full,
  kind: "audit",
  members: Array.from({ length: 20 }, (_, i) => member(i)),
  linked_member_indices: Array.from({ length: 20 }, (_, i) => i),
  linked_manifest_output_id: manifest.id,
  matches: Array.from({ length: 12 }, (_, i) => match(i)),
  outputs: [
    manifest,
    ...Array.from({ length: 12 }, (_, i) => detection(i)),
    ...Array.from({ length: 6 }, (_, i) => output("processing", 50 + i)),
  ],
};
const bounded = buildEvidenceGraph(large, "archive");
relations(bounded);
assert.equal(bounded.nodes.length, 35);
assert.equal(bounded.omittedNodes, 18);
assert.equal(bounded.edges.length, 34);
assert.equal(bounded.omittedEdges, 18);
console.log("Evidence graph model checks passed.");
