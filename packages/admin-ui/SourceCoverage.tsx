import { useState } from "react";
import {
  api,
  Facts,
  link,
  State,
  utc,
  useResource,
  type Connection,
  type Resource,
} from "./console";
import type { Observations } from "./Overview";

type Issue = { events: number; rules: number; example: string | null };
type Coverage = {
  start: number;
  end: number;
  snapshot: string;
  observed_at: number;
  deployment: string;
  status: string;
  sources: string[];
  source_count: number;
  inputs: number;
  latest_input_ms: number | null;
  decisions: number;
  latest_decision: {
    at_ms: number;
    id: string;
    processed: string | null;
  } | null;
  issues: Record<string, Issue>;
  undated: { inputs: number; decisions: number };
  partitions: { topic: string; topic_id: string }[];
};

function dateInput(seconds: string | null) {
  if (!seconds || !/^\d{1,11}$/.test(seconds)) return "";
  return new Date(Number(seconds) * 1000).toISOString().slice(0, 19);
}
function milliseconds(ms: number | null) {
  return ms == null ? "None recorded in window" : new Date(ms).toISOString();
}

export function SourceCoverage({
  read,
  params,
  start,
  end,
  version,
  observations,
}: {
  read: Connection;
  params: URLSearchParams;
  start: number;
  end: number;
  version: number;
  observations: Resource<Observations>;
}) {
  const source = params.get("source"),
    run = params.get("run");
  const [formError, setFormError] = useState("");
  const result = useResource<Coverage>(
    read,
    api("source-coverage", { start, end, source, run }),
    version,
  );
  const data = result.data;
  function inspect(id: string) {
    return link(new URLSearchParams(), "events", {
      profile: "archive",
      snapshot: data?.snapshot,
      event: id,
      source,
      run,
    });
  }
  function apply(form: FormData) {
    const from = String(form.get("from") ?? ""),
      to = String(form.get("to") ?? "");
    const a = Date.parse(from + "Z") / 1000,
      b = Date.parse(to + "Z") / 1000;
    if (
      (from || to) &&
      !(
        Number.isInteger(a) &&
        Number.isInteger(b) &&
        a >= 0 &&
        b > a &&
        b - a <= 86400
      )
    ) {
      setFormError("Choose both UTC endpoints within a 24-hour window.");
      return;
    }
    setFormError("");
    location.hash = link(params, "overview", {
      source: String(form.get("source") ?? "").trim(),
      start: from ? a : null,
      end: to ? b : null,
      topic: null,
    });
  }
  return (
    <section aria-label="Source coverage">
      <div className="section-head">
        <h2>Source coverage</h2>
      </div>
      <p className="scope">
        Retained archive · {source || "All sources"} ·{" "}
        {run ? "Selected run" : "All runs"} · {utc(start)} – {utc(end)}
      </p>
      <details className="query-controls">
        <summary>Choose source and window</summary>
        <form
          key={JSON.stringify([source, params.get("start"), params.get("end")])}
          onSubmit={(e) => {
            e.preventDefault();
            apply(new FormData(e.currentTarget));
          }}
        >
          <label>
            Archive source
            <input
              name="source"
              defaultValue={source ?? ""}
              list="archive-source-options"
              placeholder="All sources"
            />
          </label>
          <datalist id="archive-source-options">
            {data?.sources.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
          <label>
            From (UTC)
            <input
              name="from"
              type="datetime-local"
              step="1"
              defaultValue={dateInput(params.get("start"))}
            />
          </label>
          <label>
            Until (UTC)
            <input
              name="to"
              type="datetime-local"
              step="1"
              defaultValue={dateInput(params.get("end"))}
            />
          </label>
          <button>Apply coverage scope</button>
          {formError && <p role="alert">{formError}</p>}
          {data && data.source_count > data.sources.length && (
            <p>
              Showing the first {data.sources.length} of {data.source_count}{" "}
              source names. Enter an exact source to select it.
            </p>
          )}
        </form>
      </details>
      <State request={result} />
      {data && (
        <>
          {data.status !== "verified" && (
            <p className="notice">
              Archive refresh reported {data.status.replaceAll("_", " ")}.
              Showing the last verified snapshot from {utc(data.observed_at)}.
            </p>
          )}
          <Facts
            values={{
              "Source records received": data.inputs,
              "Latest input arrival (UTC)": milliseconds(data.latest_input_ms),
              "Tagged decisions published": data.decisions,
              "Latest decision publication (UTC)": data.latest_decision ? (
                <a href={inspect(data.latest_decision.id)}>
                  {milliseconds(data.latest_decision.at_ms)}
                </a>
              ) : (
                milliseconds(null)
              ),
              "Processing time on latest decision (UTC)":
                data.latest_decision?.processed ??
                "No processing timestamp recorded",
            }}
          />
          {data.inputs === 0 && data.decisions === 0 && (
            <p>
              No timestamped input or tagged decision was found for this scope
              in the retained archive.
            </p>
          )}
          <p className="scope">
            Counts use the physical arrival time of each input or tagged output
            at Kafka. An assembled decision can use several inputs.
          </p>
          {(data.undated.inputs > 0 || data.undated.decisions > 0) && (
            <p className="notice">
              Missing broker timestamps across this source and run exclude{" "}
              {data.undated.inputs} input records and {data.undated.decisions}{" "}
              decisions from time-window counts.
            </p>
          )}
          <h3>Recorded rule processing issues</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Outcome</th>
                  <th>Affected decisions</th>
                  <th>Rule outcomes</th>
                  <th>Latest example</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.issues).map(([code, issue]) => (
                  <tr key={code}>
                    <td>
                      {
                        {
                          evaluation_error: "Evaluation error",
                          configuration_blocked: "Configuration blocked",
                          quality_skipped: "Quality skipped",
                        }[code]
                      }
                    </td>
                    <td>{issue.events}</td>
                    <td>{issue.rules}</td>
                    <td>
                      {issue.example ? (
                        <a href={inspect(issue.example)}>Inspect event</a>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>Input partition backlog</h3>
          <p className="scope">
            Archive backlog is measured for each whole partition shared by
            sources.
          </p>
          {observations.error && (
            <p className="notice">
              Partition measurements unavailable · {observations.error}
            </p>
          )}
          {!observations.error && !observations.data && (
            <p role="status">Loading partition measurements…</p>
          )}
          {observations.data && (
            <>
              {observations.data.status === "unavailable" && (
                <p className="notice">
                  Latest preservation inspection failed. Earlier measurements
                  may be available.
                </p>
              )}
              {observations.data.status === "stale" && (
                <p className="notice">
                  No fresh preservation observation at the end of the window.
                </p>
              )}
              {!data.partitions.length && (
                <p>No input partition is recorded for this source and run.</p>
              )}
              {data.partitions.map((part) => {
                const points = observations.data!.points.filter(
                  (p) =>
                    p.deployment_id === data.deployment &&
                    p.topic_id === part.topic_id &&
                    p.topic === part.topic,
                );
                const latest = points.reduce<
                  (typeof points)[number] | undefined
                >(
                  (v, p) => (!v || p.observed_at > v.observed_at ? p : v),
                  undefined,
                );
                const peak = points.reduce<(typeof points)[number] | undefined>(
                  (v, p) => (!v || p.peak > v.peak ? p : v),
                  undefined,
                );
                return (
                  <div key={part.topic}>
                    <strong>{part.topic} · partition 0</strong>
                    {latest && peak ? (
                      <p>
                        {latest.backlog} pending at {utc(latest.observed_at)} ·
                        peak {peak.peak}
                        {peak.peak > 0 && (
                          <>
                            {" "}
                            ·{" "}
                            <a
                              href={link(new URLSearchParams(), "events", {
                                profile: "archive",
                                listing: "inputs",
                                time_basis: "arrival",
                                deployment: data.deployment,
                                topic: part.topic,
                                topic_id: part.topic_id,
                                offset_start: peak.offset_start,
                                offset_end: peak.offset_end,
                                start: peak.start,
                                end: peak.end,
                              })}
                            >
                              Inspect peak backlog range
                            </a>
                          </>
                        )}
                      </p>
                    ) : (
                      <p>No partition measurement in this window.</p>
                    )}
                  </div>
                );
              })}
            </>
          )}
        </>
      )}
    </section>
  );
}
