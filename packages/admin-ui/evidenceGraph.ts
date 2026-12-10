import type { EventDetail, Member, Ref } from "./Events";

export type EvidenceKind =
  | "input"
  | "manifest"
  | "event"
  | "evaluation"
  | "rule"
  | "detection"
  | "output"
  | "disposition";
type TargetKind =
  | "member"
  | "assembly"
  | "normalized"
  | "evaluation"
  | "match"
  | "output"
  | "disposition";
export type EvidenceNode = {
  id: string;
  kind: EvidenceKind;
  stage: number;
  label: string;
  description: string;
  target: { kind: TargetKind; index?: number };
};
export type EvidenceEdge = {
  id: string;
  from: string;
  to: string;
  label: string;
};
export type EvidenceGraph = {
  nodes: EvidenceNode[];
  edges: EvidenceEdge[];
  omittedNodes: number;
  omittedEdges: number;
};

const limits: Record<EvidenceKind, number> = {
  input: 12,
  manifest: 1,
  event: 1,
  evaluation: 1,
  rule: 8,
  detection: 8,
  output: 4,
  disposition: 6,
};
type Disposition = NonNullable<EventDetail["dispositions"]>[number] & {
  id?: string;
  reference?: Ref;
};
type Point = string | undefined;

function physical(
  reference: Member["reference"] | undefined,
): reference is Ref {
  return (
    !!reference &&
    "topic" in reference &&
    !!reference.topic &&
    !!reference.topic_id &&
    !!reference.cluster_id &&
    Number.isSafeInteger(reference.offset) &&
    reference.offset >= 0 &&
    Number.isSafeInteger(reference.partition) &&
    (reference.partition ?? -1) >= 0 &&
    /^[a-f0-9]{64}$/.test(reference.value_sha256)
  );
}

function readable(value: string) {
  return value.replaceAll("_", " ");
}

/** Build only relationships attributed to this occurrence. A projected ID is not a physical output. */
export function buildEvidenceGraph(
  detail: EventDetail,
  profile: "archive" | "search",
): EvidenceGraph {
  const graph: EvidenceGraph = {
    nodes: [],
    edges: [],
    omittedNodes: 0,
    omittedEdges: 0,
  };
  const counts = new Map<EvidenceKind, number>();
  function node(
    kind: EvidenceKind,
    stage: number,
    label: string,
    description: string,
    target: EvidenceNode["target"],
  ): Point {
    const count = counts.get(kind) ?? 0;
    counts.set(kind, count + 1);
    if (count >= limits[kind]) {
      graph.omittedNodes++;
      return undefined;
    }
    // Event and snapshot already scope the URL. Pin to the producer's original array index.
    const id = target.index === undefined ? kind : kind + "-" + target.index;
    graph.nodes.push({ id, kind, stage, label, description, target });
    return id;
  }
  function edge(from: Point, to: Point, label: string) {
    if (from === undefined || to === undefined) {
      graph.omittedEdges++;
      return;
    }
    graph.edges.push({
      id: JSON.stringify([from, to, label]),
      from,
      to,
      label,
    });
  }

  const indexed = profile === "search";
  const outputs = detail.outputs ?? [];
  const members = detail.members ?? [];
  const verified = detail.availability === "verified";
  const linkedMembers = new Set(detail.linked_member_indices ?? []);
  const eventPresent = !!detail.event_id;
  const evaluationPresent = eventPresent && !!detail.processing_id;
  const inputs = members.map((member, index) => {
    const ref = member.reference;
    const retained = !indexed && physical(ref);
    const preview = retained
      ? detail.member_previews?.[index]?.slice(0, 96).split(/\r?\n/, 1)[0]
      : undefined;
    const recordType = preview?.match(
      /^type=([A-Z][A-Z0-9_]{0,31})(?:\s|$)/,
    )?.[1];
    const label = retained
      ? recordType
        ? recordType + " record"
        : "Original record"
      : "Evidence reference";
    return node(
      "input",
      0,
      label + " " + (index + 1),
      retained
        ? "Offset " + ref.offset + (preview ? " · " + preview : "")
        : indexed
          ? "Cited by the indexed event"
          : "Physical original unverified",
      { kind: "member", index },
    );
  });
  // Archive output membership is verified by the catalog against the original ordered manifest.
  // An indexed manifest pointer alone provides no evidence of each member's position in it.
  const manifestOutputs = outputs
    .map((out, index) => ({ out, index }))
    .filter(({ out }) => out.kind === "manifest");
  const linkedManifests = manifestOutputs.filter(
    ({ out }) =>
      out.id === detail.linked_manifest_output_id && physical(out.reference),
  );
  const archiveManifestLinked = linkedManifests.length === 1;
  let manifest: Point;
  const manifestPresent = indexed
    ? typeof detail.assembly?.manifest_id === "string"
    : manifestOutputs.length > 0;
  if (indexed && manifestPresent) {
    manifest = node(
      "manifest",
      1,
      "Assembly manifest",
      "Manifest reference in the indexed event",
      { kind: "assembly" },
    );
  }
  if (!indexed) {
    for (const { out, index } of manifestOutputs) {
      const n = node(
        "manifest",
        1,
        "Assembly manifest",
        physical(out.reference)
          ? archiveManifestLinked && out === linkedManifests[0].out
            ? linkedMembers.size +
              " linked record" +
              (linkedMembers.size === 1 ? "" : "s") +
              " · offset " +
              out.reference.offset
            : "Archive offset " + out.reference.offset
          : "Output reference",
        { kind: "output", index },
      );
      if (archiveManifestLinked && out === linkedManifests[0].out) manifest = n;
    }
  }
  const executable = detail.normalized?.process?.executable;
  const event = eventPresent
    ? node(
        "event",
        2,
        "Normalized event",
        typeof executable === "string"
          ? executable.slice(0, 96)
          : detail.source,
        {
          kind: "normalized",
        },
      )
    : undefined;
  const evaluation = evaluationPresent
    ? node(
        "evaluation",
        3,
        "Rule evaluation",
        Object.entries(detail.counts)
          .filter(([, n]) => n > 0)
          .map(([k, n]) => n + " " + readable(k))
          .join(" · "),
        { kind: "evaluation" },
      )
    : undefined;
  if (evaluationPresent) edge(event, evaluation, "Evaluated event");

  if (eventPresent) {
    // Tagged records cite logical evidence even when the search projection lacks original bytes.
    for (const [i, input] of inputs.entries()) {
      if (indexed) edge(input, event, "Cited evidence");
      else if (linkedMembers.has(i) && physical(members[i].reference)) {
        if (archiveManifestLinked) edge(input, manifest, "Manifest member");
        else if (
          !manifestPresent &&
          members.length === 1 &&
          (detail.kind === "windows" || detail.kind === "authentication")
        )
          edge(input, event, "Normalized from");
      }
    }
    if ((indexed && manifestPresent) || (!indexed && archiveManifestLinked))
      edge(manifest, event, indexed ? "Cited manifest" : "Assembled event");
  }

  const matched = new Map<string, { id: Point; count: number }>();
  for (const [index, match] of detail.matches.entries()) {
    const label = match.title || "Matched rule";
    const id = node(
      "rule",
      4,
      label,
      match.explanation?.status === "recorded_match"
        ? "Original condition available"
        : "Recorded rule match",
      { kind: "match", index },
    );
    if (evaluationPresent) edge(evaluation, id, "Matched rule");
    const prior = matched.get(match.detection_id);
    matched.set(match.detection_id, { id, count: (prior?.count ?? 0) + 1 });
  }

  const detections = new Map<string, number>();
  for (const out of outputs) {
    const key = indexed ? out.id : out.inner_key;
    if (out.kind === "detection" && key)
      detections.set(key, (detections.get(key) ?? 0) + 1);
  }
  for (const [index, out] of outputs.entries()) {
    if (out.kind === "manifest") continue;
    const key = indexed ? out.id : out.inner_key;
    const wire = physical(out.reference);
    if (out.kind === "detection") {
      const id = node(
        "detection",
        5,
        indexed ? "Detection reference" : "Detection output",
        indexed
          ? "Detection ID in the indexed match"
          : wire
            ? "Recorded archive output"
            : "Output reference",
        { kind: "output", index },
      );
      const rule = key ? matched.get(key) : undefined;
      if (
        key &&
        rule?.count === 1 &&
        detections.get(key) === 1 &&
        (indexed || (wire && out.matched_detection_id === key))
      )
        edge(
          rule.id,
          id,
          indexed ? "References detection" : "Produced detection",
        );
    } else {
      const label =
        out.kind === "tagged"
          ? "Tagged event output"
          : out.kind === "processing"
            ? "Processing diagnostic"
            : readable(out.kind) + " output";
      const id = node(
        "output",
        4,
        label,
        out.category
          ? readable(out.category)
          : wire
            ? "Recorded archive output"
            : "Output reference",
        { kind: "output", index },
      );
      if (
        !indexed &&
        verified &&
        wire &&
        evaluationPresent &&
        (out.kind === "tagged" || out.kind === "processing")
      )
        edge(
          evaluation,
          id,
          out.kind === "tagged" ? "Published decision" : "Recorded diagnostic",
        );
    }
  }

  // Only the inputs-only catalog can attach a disposition to one physical admission.
  // A late diagnostic's original-event reference does not make that event this input's output.
  const dispositions: Disposition[] = detail.dispositions ?? [];
  for (const [index, d] of dispositions.entries()) {
    const ref = d.reference;
    const id = node(
      "disposition",
      1,
      d.kind === "receipt"
        ? "Admission receipt"
        : d.kind === "preservation"
          ? "Preservation diagnostic"
          : readable(d.kind),
      readable(d.code ?? d.action ?? d.kind),
      { kind: "disposition", index },
    );
    if (
      !indexed &&
      detail.kind === "retained input" &&
      !eventPresent &&
      inputs.length === 1 &&
      physical(members[0].reference) &&
      physical(ref) &&
      d.id
    )
      edge(inputs[0], id, "Recorded disposition");
  }
  return graph;
}
