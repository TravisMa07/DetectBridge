import { useEffect, useRef, useState } from "react";
import {
  api,
  Facts,
  link,
  message,
  RecordDetails,
  State,
  useResource,
  type Connection,
} from "./console";
import { References, type EventDetail, type Page, type Ref } from "./Events";
import type { Job } from "./JobView";

type InputEntry = Omit<EventDetail, "event_id" | "processing_id" | "dispositions"> & {
  event_id: string | null;
  processing_id: string | null;
  first_observed?: string;
  dispositions?: {
    id: string;
    kind: "receipt" | "preservation" | "quarantine";
    action?: string;
    code?: string;
    reference: Ref;
    revision: number;
    command_sha256: string;
    bundle_sha256: string;
    original_event_id?: string;
    original_manifest_id?: string;
  }[];
};
type ReplayResults = {
  run_id: string;
  mode: string;
  original_run_id: string;
  worker_id: string;
  request_sha256: string;
  bundle_sha256: string | null;
  archive_prefix_sha256: string | null;
  evidence_status: string;
  total_units: number | null;
  committed_units: number;
  state: string;
  error: string | null;
  next_offset: number | null;
  items: {
    index: number;
    inputs: Ref[];
    step?: { action: string; at_ms: number; input: Ref | null };
    original_outputs: {
      output_id: string;
      revision: number;
      command_sha256: string;
      bundle_sha256: string;
      reference: Ref;
    }[];
    outputs: {
      kind: string;
      id: string;
      event_id?: string;
      counts?: Record<string, number>;
      rule_id?: string;
      rule_revision?: string;
    }[];
    result_sha256: string;
  }[];
};
type Preview = {
  mode: "historical" | "current";
  request_sha256: string;
  archive_prefix_sha256: string;
  units: number;
  input_count: number;
  output_count: number;
  worker: string;
  run: string;
  bundle_sha256?: string;
  original_commands: unknown[];
  schedule_steps: number;
};
type Props = {
  read: Connection;
  params: URLSearchParams;
  job: Job | null;
  launch: (arguments_: Record<string, string>) => Promise<void>;
  busy: boolean;
};
type Step = {
  action: "input" | "end" | "tick";
  at_ms: number;
  unit?: string;
  member?: number;
};

export function ReplayResultsView({
  read,
  params,
  job,
}: Pick<Props, "read" | "params" | "job">) {
  const [retry, setRetry] = useState(0);
  const [poll, setPoll] = useState(0);
  const run =
    params.get("job") ?? (job?.operation === "replay" ? job.id : null);
  const result = useResource<ReplayResults>(
    read,
    run
      ? api("replays/" + encodeURIComponent(run) + "/results", {
          offset: params.get("result_offset") ?? 0,
          limit: 25,
        })
      : null,
    retry + poll,
  );
  const data = result.data;
  useEffect(() => {
    if (!run || !data || data.state === "succeeded" || data.state === "failed")
      return;
    const id = setTimeout(() => setPoll((i) => i + 1), 3000);
    return () => clearTimeout(id);
  }, [data, run]);
  if (!run) return null;
  return (
    <section aria-label="Isolated results">
      <div className="section-head">
        <h2>Isolated results</h2>
        <button onClick={() => setRetry((i) => i + 1)}>Refresh results</button>
      </div>
      <State request={result} />
      {data && (
        <>
          <Facts
            values={{
              State: data.state,
              Policy: data.mode,
              "Evidence status": data.evidence_status.replaceAll("_", " "),
              Committed:
                data.committed_units +
                " of " +
                (data.total_units ?? "unknown") +
                (data.mode === "current" ? " schedule steps" : " units"),
            }}
          />
          <details>
            <summary>Replay identifiers</summary>
            <Facts
              values={{
                "Replay run": data.run_id,
                "Original run": data.original_run_id,
                Worker: data.worker_id,
                "Selected bundle":
                  data.bundle_sha256 ?? "Per original decision",
                "Request SHA-256": data.request_sha256,
                "Verified archive prefix": data.archive_prefix_sha256,
              }}
            />
          </details>
          {data.error && (
            <p className="notice">{data.error.replaceAll("_", " ")}</p>
          )}
          {data.items.length === 0 && <p>No verified results on this page.</p>}
          {data.items.map((item) => (
            <article key={item.index}>
              <h3>
                {data.mode === "historical" ? "Unit" : "Schedule step"}{" "}
                {item.index + 1}
                {item.step
                  ? " · " + item.step.action + " at " + item.step.at_ms + " ms"
                  : ""}
              </h3>
              <details>
                <summary>Result digest</summary>
                <code>{item.result_sha256}</code>
              </details>
              {item.inputs?.length > 0 && (
                <RecordDetails
                  title="Retained input references"
                  value={item.inputs}
                />
              )}
              {item.original_outputs?.length > 0 && (
                <RecordDetails
                  title="Original output attribution"
                  value={item.original_outputs}
                />
              )}
              <ul>
                {item.outputs.map((o, i) => (
                  <li key={i}>
                    <strong>{o.kind}</strong>
                    <details>
                      <summary>Output identifiers</summary>
                      <Facts
                        values={{
                          Output: o.id,
                          ...(o.event_id && { Event: o.event_id }),
                          ...(o.rule_id && {
                            Rule: o.rule_id,
                            Revision: o.rule_revision,
                          }),
                        }}
                      />
                    </details>
                    {o.counts && (
                      <p>
                        {Object.entries(o.counts)
                          .map(([k, v]) => k.replaceAll("_", " ") + " " + v)
                          .join(" · ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </article>
          ))}
          {data.next_offset != null && (
            <a
              href={link(params, "replays", {
                job: run,
                result_offset: data.next_offset,
              })}
            >
              Next results
            </a>
          )}
          {params.has("result_offset") && (
            <a
              href={link(params, "replays", { job: run, result_offset: null })}
            >
              First results
            </a>
          )}
        </>
      )}
    </section>
  );
}
function Selection({
  read,
  params,
  launch,
  busy,
  page,
  onReload,
}: Props & { page: Page<InputEntry>; onReload: () => void }) {
  const [selected, setSelected] = useState<InputEntry[]>([]);
  const [mode, setMode] = useState<"historical" | "current">("historical");
  const [bundle, setBundle] = useState("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const generation = useRef(0);
  useEffect(
    () => () => {
      generation.current++;
    },
    [],
  );
  const policyOptions = (selected[0]?.policies ?? []).filter((p) =>
    selected.every((u) =>
      u.policies?.some((a) => a.bundle_sha256 === p.bundle_sha256),
    ),
  );
  const policy =
    policyOptions.find((p) => p.bundle_sha256 === bundle)?.bundle_sha256 ??
    policyOptions[0]?.bundle_sha256 ??
    "";
  const validSchedule = steps.every(
    (step, i) =>
      Number.isInteger(step.at_ms) &&
      step.at_ms >= 0 &&
      step.at_ms <= 86400000 &&
      (i === 0 || steps[i - 1].at_ms <= step.at_ms),
  );
  function invalidate() {
    generation.current++;
    setPreview(null);
    setError("");
    setPending(false);
  }
  function choose(unit: InputEntry, checked: boolean) {
    invalidate();
    const next = checked
      ? [...selected, unit]
      : selected.filter((s) => s.unit_id !== unit.unit_id);
    setSelected(next);
    const inputs: Step[] = next.flatMap((u) =>
      (u.members ?? []).map((_, member) => ({
        action: "input" as const,
        at_ms: 0,
        unit: u.unit_id!,
        member,
      })),
    );
    setSteps([
      ...inputs.map((s, i) => ({ ...s, at_ms: i })),
      { action: "end", at_ms: inputs.length },
    ]);
  }
  async function inspect() {
    invalidate();
    const seq = generation.current;
    setPending(true);
    try {
      const result = await read<Preview>(api("replay-previews"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          snapshot: page.snapshot,
          units: selected.map((s) => s.unit_id),
          mode,
          ...(mode === "current"
            ? { bundle_sha256: policy, schedule: steps }
            : {}),
        }),
      });
      if (seq === generation.current) setPreview(result);
    } catch (err) {
      if (seq === generation.current) setError(message(err));
    } finally {
      if (seq === generation.current) setPending(false);
    }
  }
  return (
    <>
      <section>
        <div className="section-head">
          <h2>Retained inputs</h2>
          <button onClick={onReload}>Refresh input catalog</button>
        </div>
        <p className="scope">
          {page.coverage.status} · {page.items.length} entries on this page
        </p>
        {page.items.length === 0 && <p>No retained inputs in this scope.</p>}
        {page.items.map((u, i) => {
          const chosen = selected.some((s) => s.unit_id === u.unit_id);
          const sameScope =
            !selected.length ||
            (selected[0].run === u.run && selected[0].worker === u.worker);
          return (
            <article key={u.id ?? i}>
              <label className="check">
                {u.unit_id && (
                  <input
                    type="checkbox"
                    value={u.unit_id}
                    aria-label={`Select ${u.source} unit ${i + 1}`}
                    checked={chosen}
                    disabled={
                      u.availability !== "verified" ||
                      (!chosen && (!sameScope || selected.length >= 128))
                    }
                    onChange={(e) => choose(u, e.target.checked)}
                  />
                )}
                <strong>
                  {u.source} · {u.kind ?? "Event"}
                </strong>
              </label>
              <p className="scope">
                {(u.time ?? u.first_observed) && (
                  <>{u.time ?? u.first_observed} · </>
                )}
                Revision {u.revision ?? "unavailable"} ·{" "}
                {u.availability.replaceAll("_", " ")}
                {u.members?.length
                  ? ` · ${u.members.length} input ${u.members.length === 1 ? "record" : "records"}`
                  : ""}
              </p>
              <details>
                <summary>
                  Inspect {u.unit_id ? "unit" : "original input"} details
                </summary>
                <Facts
                  values={{
                    "Original run": u.run,
                    "Unit ID": u.unit_id,
                    "Input ID": u.id,
                    Event: u.event_id,
                    ...(u.first_observed
                      ? { "First observed": u.first_observed }
                      : {}),
                    Worker: u.worker,
                    "Original command": u.command_sha256,
                    "Original bundle": u.bundle_sha256,
                  }}
                />
                <References members={u.members ?? []} />
                {u.unit_id ? (
                  <RecordDetails
                    title="Original output references"
                    value={u.outputs ?? []}
                  />
                ) : (
                  <>
                    <h3>Recorded disposition</h3>
                    {u.dispositions?.length ? (
                      u.dispositions.map((d) => (
                        <RecordDetails
                          key={d.reference.topic + "/" + d.reference.offset}
                          title={[d.kind, d.code ?? d.action]
                            .filter(Boolean)
                            .join(" · ")}
                          value={d}
                        />
                      ))
                    ) : (
                      <p>
                        No disposition could be linked to this physical input.
                      </p>
                    )}
                    <p>
                      Replay requires a verified processing decision and
                      complete original membership.
                    </p>
                  </>
                )}
              </details>
            </article>
          );
        })}
        {page.next_cursor && (
          <a
            href={link(params, "replays", {
              input_cursor: page.next_cursor,
              input_snapshot: page.snapshot,
            })}
          >
            Next inputs
          </a>
        )}
        {params.has("input_cursor") && (
          <a
            href={link(params, "replays", {
              input_cursor: null,
              input_snapshot: page.snapshot,
            })}
          >
            First inputs
          </a>
        )}
      </section>
      <section>
        <h2>Replay setup</h2>
        <p>
          {selected.length} selected units ·{" "}
          {selected.reduce((sum, s) => sum + (s.members?.length ?? 0), 0)}{" "}
          physical inputs
        </p>
        <label>
          Replay mode
          <select
            value={mode}
            onChange={(e) => {
              invalidate();
              setMode(e.target.value as typeof mode);
            }}
          >
            <option value="historical">Historical · original commands</option>
            <option value="current">
              Current · explicit policy and schedule
            </option>
          </select>
        </label>
        {mode === "current" && (
          <>
            <label>
              Current policy bundle
              <select
                aria-label="Current policy bundle"
                value={policy}
                onChange={(e) => {
                  invalidate();
                  setBundle(e.target.value);
                }}
              >
                {!policyOptions.length && (
                  <option value="">Select compatible units</option>
                )}
                {policyOptions
                  .filter(
                    (p, i, all) =>
                      all.findIndex(
                        (x) => x.bundle_sha256 === p.bundle_sha256,
                      ) === i,
                  )
                  .map((p) => (
                    <option value={p.bundle_sha256} key={p.bundle_sha256}>
                      Revision {p.revision}
                    </option>
                  ))}
              </select>
            </label>
            {policy && (
              <details>
                <summary>Selected policy digest</summary>
                <code>{policy}</code>
              </details>
            )}
            <details open>
              <summary>Explicit offline schedule</summary>
              <ol>
                {steps.map((s, i) => (
                  <li key={i}>
                    <label>
                      {s.action}
                      {s.action === "input"
                        ? " · unit " +
                          (selected.findIndex((u) => u.unit_id === s.unit) +
                            1) +
                          " member " +
                          ((s.member ?? 0) + 1)
                        : ""}{" "}
                      · time (ms)
                      <input
                        type="number"
                        min="0"
                        max="86400000"
                        value={Number.isFinite(s.at_ms) ? s.at_ms : ""}
                        onChange={(e) => {
                          invalidate();
                          setSteps(
                            steps.map((a, j) =>
                              i === j
                                ? { ...a, at_ms: e.target.valueAsNumber }
                                : a,
                            ),
                          );
                        }}
                      />
                    </label>
                    {i > 0 && s.action !== "end" && (
                      <button
                        className="secondary"
                        onClick={() => {
                          invalidate();
                          const reordered = steps.slice();
                          reordered[i - 1] = {
                            ...steps[i],
                            at_ms: steps[i - 1].at_ms,
                          };
                          reordered[i] = {
                            ...steps[i - 1],
                            at_ms: steps[i].at_ms,
                          };
                          setSteps(reordered);
                        }}
                      >
                        Move step earlier
                      </button>
                    )}
                    {s.action === "tick" ? (
                      <button
                        className="secondary"
                        onClick={() => {
                          invalidate();
                          setSteps(steps.filter((_, j) => j !== i));
                        }}
                      >
                        Remove tick
                      </button>
                    ) : (
                      <button
                        className="secondary"
                        disabled={steps.length >= 512}
                        onClick={() => {
                          invalidate();
                          setSteps([
                            ...steps.slice(0, i),
                            { action: "tick", at_ms: s.at_ms },
                            ...steps.slice(i),
                          ]);
                        }}
                      >
                        Insert tick before step
                      </button>
                    )}
                  </li>
                ))}
              </ol>
            </details>
          </>
        )}
        {mode === "current" && !validSchedule && (
          <p role="status">
            Enter nondecreasing integer times from 0 through 86,400,000 ms.
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <button
          disabled={
            busy ||
            pending ||
            !selected.length ||
            (mode === "current" && (!policy || !validSchedule))
          }
          onClick={() => void inspect()}
        >
          Preview replay
        </button>
        {preview && (
          <article>
            <h3>Replay preview</h3>
            <Facts
              values={{
                Mode: preview.mode,
                "Selected units": preview.units,
                "Physical inputs": preview.input_count,
                "Original outputs": preview.output_count,
                "Current schedule steps": preview.schedule_steps,
              }}
            />
            <details>
              <summary>Preview identifiers</summary>
              <Facts
                values={{
                  "Original run": preview.run,
                  Worker: preview.worker,
                  "Current bundle":
                    preview.bundle_sha256 ?? "Historical policy",
                  "Request SHA-256": preview.request_sha256,
                  "Archive prefix": preview.archive_prefix_sha256,
                }}
              />
            </details>
            <RecordDetails
              title="Original commands"
              value={preview.original_commands}
            />
            <button
              disabled={busy}
              onClick={() =>
                void launch({
                  mode: preview.mode,
                  request_sha256: preview.request_sha256,
                })
              }
            >
              Launch replay
            </button>
          </article>
        )}
      </section>
    </>
  );
}

export function Replays(props: Props) {
  const { read, params } = props;
  const [refresh, setRefresh] = useState(0);
  const worker = params.get("replay_worker") ?? "",
    run = params.get("replay_run") ?? params.get("run") ?? "";
  const event = params.get("input_event"),
    snapshot = params.get("input_snapshot");
  const url = api("inputs", {
    event,
    worker,
    run,
    snapshot,
    cursor: params.get("input_cursor"),
    limit: 25,
  });
  const page = useResource<Page<InputEntry>>(read, url, refresh);
  // Keep the selection mounted across pages of the same immutable input catalog.
  const [last, setLast] = useState<{
    scope: string;
    page: Page<InputEntry>;
  } | null>(null);
  const scope = JSON.stringify([worker, run, event]);
  useEffect(() => {
    if (page.data) setLast({ scope, page: page.data });
  }, [scope, page.data]);
  const carry =
    !page.error &&
    page.loading &&
    last?.scope === scope &&
    last.page.snapshot === snapshot
      ? last.page
      : undefined;
  const current = page.data ?? carry;
  const reload = () => {
    const href = link(params, "replays", {
      input_cursor: null,
      input_snapshot: null,
    });
    if (location.hash === href) setRefresh((i) => i + 1);
    else location.hash = href;
  };
  return (
    <>
      <ReplayResultsView {...props} />
      <section>
        <h2>Input scope</h2>
        <form
          key={worker + run}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            location.hash = link(params, "replays", {
              replay_worker: String(f.get("worker") ?? "").trim(),
              replay_run: String(f.get("run") ?? "").trim(),
              input_event: null,
              input_cursor: null,
              input_snapshot: null,
            });
          }}
        >
          <details>
            <summary>Filter by worker or run identifier</summary>
            <div className="filter-grid">
              <label>
                Worker ID
                <input name="worker" defaultValue={worker} />
              </label>
              <label>
                Original run ID
                <input name="run" defaultValue={run} />
              </label>
            </div>
            <button>Find inputs</button>
          </details>
          {event && (
            <p>
              Showing the selected event.{" "}
              <a
                href={link(params, "replays", {
                  input_event: null,
                  input_cursor: null,
                })}
              >
                Show all units in this run
              </a>
            </p>
          )}
        </form>
      </section>
      <State request={page}>
        <button onClick={reload}>Reload retained inputs</button>
      </State>
      {current && (
        <fieldset className="catalog" disabled={!page.data}>
          <Selection
            key={[worker, run, event, current.snapshot].join("/")}
            {...props}
            page={current}
            onReload={reload}
          />
        </fieldset>
      )}
    </>
  );
}
