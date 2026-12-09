import { useState } from "react";
import { api, State, short, useResource, type Connection } from "./console";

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
              value={
                page.data.items.some((i) => i.digest === value) ? value : ""
              }
              onChange={(e) => {
                if (e.target.value) onSelect(e.target.value);
              }}
            >
              <option value="">Choose a reviewed {kind}</option>
              {page.data.items.map((i) => (
                <option key={i.digest} value={i.digest}>
                  {i.name}
                  {i.revision ? " · " + i.revision : ""} · {short(i.digest)}
                </option>
              ))}
            </select>
          </label>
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
