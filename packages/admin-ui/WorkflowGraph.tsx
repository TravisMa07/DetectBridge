import { useId, useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { EvidenceGraph, EvidenceNode } from "./evidenceGraph";

const CARD_HEIGHT = 78;
const STAGE_GAP = 32;
const ROW_GAP = 14;
const MARGIN = 22;
type Box = {
  x: number;
  y: number;
  width: number;
  stage: number;
  side: -1 | 0 | 1;
};
function diagram(nodes: EvidenceNode[], width: number) {
  const layers = [...new Set(nodes.map((n) => n.stage))]
    .sort((a, b) => a - b)
    .map((stage) => nodes.filter((n) => n.stage === stage));
  const stacked = width < Math.max(640, layers.length * 154);
  const boxes = new Map<string, Box>();
  let height = MARGIN;
  if (stacked) {
    for (const [stage, layer] of layers.entries()) {
      const columns = layer.length === 1 || width < 265 ? 1 : 2;
      const cardWidth = Math.min(
        226,
        (width - 2 * MARGIN - (columns - 1) * ROW_GAP) / columns,
      );
      for (const [i, node] of layer.entries()) {
        const column = i % columns;
        const side = columns === 1 ? 0 : column === 0 ? -1 : 1;
        const x =
          columns === 1
            ? (width - cardWidth) / 2
            : side === -1
              ? MARGIN
              : width - MARGIN - cardWidth;
        boxes.set(node.id, {
          x,
          y: height + Math.floor(i / columns) * (CARD_HEIGHT + ROW_GAP),
          width: cardWidth,
          stage,
          side,
        });
      }
      const rows = Math.ceil(layer.length / columns);
      height += rows * CARD_HEIGHT + (rows - 1) * ROW_GAP + STAGE_GAP;
    }
    height += MARGIN - STAGE_GAP;
  } else {
    const rows = Math.max(1, ...layers.map((layer) => layer.length));
    height = 2 * MARGIN + rows * CARD_HEIGHT + (rows - 1) * ROW_GAP;
    const cardWidth = Math.min(
      200,
      (width - 2 * MARGIN - (layers.length - 1) * STAGE_GAP) / layers.length,
    );
    const step =
      layers.length > 1
        ? Math.min(
            cardWidth + 88,
            (width - 2 * MARGIN - cardWidth) / (layers.length - 1),
          )
        : 0;
    for (const [stage, layer] of layers.entries()) {
      const top =
        (height - layer.length * CARD_HEIGHT - (layer.length - 1) * ROW_GAP) /
        2;
      for (const [i, node] of layer.entries())
        boxes.set(node.id, {
          x:
            (width - cardWidth - step * (layers.length - 1)) / 2 + stage * step,
          y: top + i * (CARD_HEIGHT + ROW_GAP),
          width: cardWidth,
          stage,
          side: 0,
        });
    }
  }
  return { boxes, height, stacked };
}
function edgePath(a: Box, b: Box, stacked: boolean, width: number) {
  const ax = a.x + a.width / 2,
    bx = b.x + b.width / 2;
  const ay = a.y + CARD_HEIGHT / 2,
    by = b.y + CARD_HEIGHT / 2;
  if (!stacked) {
    const start = a.x + a.width,
      end = b.x - 2,
      mid = (start + end) / 2;
    if (b.stage - a.stage > 1)
      return `M ${start} ${ay} H ${start + 10} V 8 H ${end - 10} V ${by} H ${end}`;
    return `M ${start} ${ay} C ${mid} ${ay}, ${mid} ${by}, ${end} ${by}`;
  }
  if (a.side === 0 && b.side === 0 && b.stage - a.stage === 1)
    return `M ${ax} ${a.y + CARD_HEIGHT} V ${b.y - 2}`;
  const side = a.side || b.side || -1,
    rail = side === -1 ? 9 : width - 9;
  const start = side === -1 ? a.x : a.x + a.width;
  if (b.side === 0 || b.side === side) {
    const end = side === -1 ? b.x - 2 : b.x + b.width + 2;
    return `M ${start} ${ay} H ${rail} V ${by} H ${end}`;
  }
  const targetRail = b.side === -1 ? 9 : width - 9;
  return `M ${start} ${ay} H ${rail} V ${b.y - 12} H ${targetRail} V ${by} H ${b.side === -1 ? b.x - 2 : b.x + b.width + 2}`;
}

const kindNames: Record<EvidenceNode["kind"], string> = {
  input: "Input",
  manifest: "Assembly",
  event: "Event",
  evaluation: "Evaluation",
  rule: "Rule",
  detection: "Detection",
  output: "Output",
  disposition: "Disposition",
};
export function WorkflowGraph({
  graph,
  selected,
  onInspect,
  onList,
}: {
  onList: () => void;
  graph: EvidenceGraph;
  selected: string | null;
  onInspect: (node: EvidenceNode) => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [roving, setRoving] = useState<string | null>(null);
  const marker = useId().replaceAll(":", "");
  const hasNodes = graph.nodes.length > 0;
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;
    const measure = () => setWidth(Math.floor(element.clientWidth));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasNodes]);
  const { nodes, edges } = graph;
  const { boxes, height, stacked } = diagram(nodes, Math.max(width, 210));
  const current = nodes.find((n) => n.id === selected);
  const tabStop =
    nodes.find((n) => n.id === roving)?.id ?? current?.id ?? nodes[0]?.id;
  const controls = useRef(new Map<string, HTMLButtonElement>());
  function navigate(e: KeyboardEvent<HTMLButtonElement>, node: EvidenceNode) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const from = boxes.get(node.id)!;
    let target: EvidenceNode | undefined;
    if (e.key === "Home") target = nodes[0];
    else if (e.key === "End") target = nodes.at(-1);
    else {
      const direction: Record<string, [number, number]> = {
        ArrowRight: [1, 0],
        ArrowLeft: [-1, 0],
        ArrowDown: [0, 1],
        ArrowUp: [0, -1],
      };
      const vector = direction[e.key];
      if (!vector) return;
      const [dx, dy] = vector;
      // Prefer the next row/column in the direction of travel, then its nearest card.
      let best = Infinity;
      for (const next of nodes) {
        const box = boxes.get(next.id)!;
        const x = box.x + box.width / 2 - from.x - from.width / 2,
          y = box.y - from.y;
        const forward = dx * x + dy * y,
          sideways = Math.abs(dy * x - dx * y);
        if (forward < 1) continue;
        const score = forward + sideways * 1.6;
        if (score < best) {
          target = next;
          best = score;
        }
      }
    }
    e.preventDefault();
    if (target) controls.current.get(target.id)?.focus();
  }
  if (!nodes.length)
    return <p>No verified workflow steps are available for this trace.</p>;
  return (
    <section className="workflow" aria-label="Detection workflow">
      <div className="workflow-heading">
        <h3>Detection workflow</h3>
        <button className="secondary" onClick={onList}>
          View trace details
        </button>
      </div>
      <p className="graph-guide">
        Select a step to inspect its evidence. Arrow keys move between steps.
        Escape returns to the graph.
      </p>
      <div className="graph-scroll" ref={root}>
        <div
          className="graph-canvas"
          style={{ height }}
          role="group"
          aria-label="Workflow steps"
        >
          {width > 0 && (
            <>
              <svg
                width="100%"
                height={height}
                aria-hidden="true"
                focusable="false"
              >
                <defs>
                  {["normal", "active"].map((state) => (
                    <marker
                      key={state}
                      id={marker + state}
                      viewBox="0 0 10 10"
                      refX="8.5"
                      refY="5"
                      markerWidth="5"
                      markerHeight="5"
                      orient="auto"
                    >
                      <path
                        d="M 0 0 L 9 5 L 0 10 z"
                        fill={state === "active" ? "#167166" : "#658782"}
                      />
                    </marker>
                  ))}
                </defs>
                {edges.map((edge) => {
                  const a = boxes.get(edge.from),
                    b = boxes.get(edge.to);
                  if (!a || !b) return null;
                  const active = selected === edge.from || selected === edge.to;
                  return (
                    <path
                      key={edge.id}
                      className={active ? "graph-edge active" : "graph-edge"}
                      data-edge-from={edge.from}
                      data-edge-to={edge.to}
                      d={edgePath(a, b, stacked, width)}
                      markerEnd={
                        "url(#" + marker + (active ? "active" : "normal") + ")"
                      }
                    >
                      <title>{edge.label}</title>
                    </path>
                  );
                })}
              </svg>
              {nodes.map((node) => {
                const box = boxes.get(node.id)!;
                const memberCount =
                  node.kind === "manifest"
                    ? edges.filter(
                        (e) =>
                          e.to === node.id && e.label === "Manifest member",
                      ).length
                    : 0;
                const subtitle =
                  memberCount > 0
                    ? memberCount +
                      " linked " +
                      (memberCount === 1 ? "record" : "records")
                    : node.description;
                return (
                  <button
                    key={node.id}
                    ref={(el) => {
                      if (el) controls.current.set(node.id, el);
                      else controls.current.delete(node.id);
                    }}
                    className={"graph-node graph-" + node.kind}
                    aria-pressed={selected === node.id}
                    data-node-id={node.id}
                    data-node-kind={node.kind}
                    tabIndex={tabStop === node.id ? 0 : -1}
                    style={{
                      left: box.x,
                      top: box.y,
                      width: box.width,
                      height: CARD_HEIGHT,
                    }}
                    onFocus={() => setRoving(node.id)}
                    onKeyDown={(e) => navigate(e, node)}
                    onClick={() => onInspect(node)}
                    title={node.description || node.label}
                  >
                    <span className="node-kind">{kindNames[node.kind]}</span>
                    <strong>{node.label}</strong>
                    <small className="node-caption">{subtitle}</small>
                  </button>
                );
              })}
            </>
          )}
        </div>
      </div>
      {graph.omittedNodes + graph.omittedEdges > 0 && (
        <p className="scope">
          Diagram limit reached · {graph.omittedNodes} additional steps and{" "}
          {graph.omittedEdges} additional connections. Inspect the detailed
          trace below.
        </p>
      )}
      {!!edges.length && (
        <details className="graph-connections">
          <summary>Connections</summary>
          <ul>
            {edges.map((edge) => (
              <li key={edge.id}>
                {nodes.find((n) => n.id === edge.from)?.label} →{" "}
                {nodes.find((n) => n.id === edge.to)?.label} · {edge.label}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
