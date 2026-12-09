import { useState } from "react";
import { api, State, useResource, type Connection } from "./console";

type Input = { name: string; digest: string; revision: string | null };
type Reviewed = { items: Input[]; next_cursor: string | null };
export function ReviewedInputs({
  kind,
  value,
  onSelect,
  read,
}: {
  kind: "candidate" | "plan" | "suite";
  value: string;
  onSelect: (v: string) => void;
  read: Connection;
}) {
  const [cursor, setCursor] = useState<string | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [retry, setRetry] = useState(0);
  const page = useResource<Reviewed>(
    read,
    enabled ? api("reviewed-inputs", { kind, limit: 25, cursor }) : null,
    retry,
  );
  const items = page.data?.items ?? [];
  const selected = items.find((item) => item.digest === value);
  const labels = items.map((item) => {
    const digest =
      /(?:[0-9a-f]{32,}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})/i;
    const name = digest.test(item.name) ? `Reviewed ${kind}` : item.name;
    return item.revision && !digest.test(item.revision)
      ? `${name} · ${item.revision}`
      : name;
  });
  return (
    <div className="reviewed">
      <button
        className="secondary"
        onClick={() => {
          setEnabled(true);
          setCursor(null);
          setRetry((r) => r + 1);
        }}
      >
        Browse reviewed {kind === "candidate" ? "candidates" : kind + "s"}
      </button>
      <State request={page} />
      {page.data && (
        <>
          <label>
            Reviewed {kind}
            <select
              aria-label={"Reviewed " + kind}
              value={selected ? value : ""}
              onChange={(e) => {
                if (e.target.value) onSelect(e.target.value);
              }}
            >
              <option value="">Choose a reviewed {kind}</option>
              {items.map((item, index) => (
                <option key={item.digest} value={item.digest}>
                  {labels[index]}
                  {labels.indexOf(labels[index]) !==
                  labels.lastIndexOf(labels[index])
                    ? ` · option ${index + 1}`
                    : ""}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <details>
              <summary>Selected {kind} identifiers</summary>
              <p>
                Digest · <code>{value}</code>
              </p>
              <p>Revision · {selected.revision ?? "Unspecified"}</p>
            </details>
          )}
          {page.data.items.length === 0 && (
            <p>No reviewed {kind} in this catalog.</p>
          )}
          {page.data.next_cursor && (
            <button
              className="secondary"
              onClick={() => setCursor(page.data!.next_cursor)}
            >
              Next {kind} page
            </button>
          )}
        </>
      )}
    </div>
  );
}
