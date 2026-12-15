import { useState } from "react";
import {
  api,
  Facts,
  RecordDetails,
  State,
  useResource,
  type Connection,
} from "./console";

type Point = {
  n: number;
  repeat: number;
  status: string;
  requested: number;
  offered: number;
  admitted: number;
  completed: number;
  bytes: number;
  latency: number;
  sink: number;
  memory: number | null;
  peak: number | null;
  growth: number | null;
  recovery: number;
  utc: string;
  observations: number;
  generator_limited: boolean;
};
type Run = {
  id: string;
  completed: string;
  highest: number | null;
  environment: {
    profile: "standard" | "small-heap";
    cpu: string;
    ram: number;
    cores: number;
    os: string;
    java: string;
  };
  points: Point[];
  components: {
    stage: string;
    rates: number[];
    ms: number[];
    sha256: string;
  }[];
  identities: unknown;
};
type Item = Run | { id: string; error: string };
const metrics = [
  ["completed", "Completed events/s"],
  ["latency", "Drain latency · s"],
  ["memory", "Container memory · MiB"],
  ["peak", "Peak writer lag · records"],
] as const;
const fmt = (v: number | null) =>
  v === null ? "Unknown" : Number(v.toFixed(3)).toLocaleString("en-US");
const label = (p: Point) => p.n + " records · repeat " + p.repeat;

function Results({ run }: { run: Run }) {
  const [index, select] = useState(0);
  const p = run.points[index]!;
  const env = run.environment;
  return (
    <>
      <section>
        <h2>
          {run.highest === null
            ? "No load passed both repeats"
            : run.highest +
              " records cleared within 20 seconds in both repeats"}
        </h2>
        <p>
          {run.highest !== null && (
            <>
              The highest passing window averaged{" "}
              <strong>{fmt(run.highest / 20)} events/s</strong>.{" "}
            </>
          )}
          One synthetic Windows Security burst per window. Kafka → Flink →
          OpenSearch, with archive disabled. Nine distinct test rules. Each
          event matches one rule.
        </p>
        <Facts
          values={{
            "Kafka / OpenSearch heaps":
              env.profile === "small-heap"
                ? "256 / 512 MiB"
                : "512 / 1,024 MiB",
            Machine: env.cpu,
            Resources:
              env.cores + " cores · " + fmt(env.ram / 2 ** 30) + " GiB",
            System: env.os,
            Runtime: env.java,
          }}
        />
        <p>
          These short bursts do not establish continuous throughput or a
          ceiling. Latency includes publisher startup and polling. Sampled peaks
          can miss activity between observations.
        </p>
        <RecordDetails
          title="Run, environment and rule identities"
          value={{
            sha256: run.id,
            ...run.environment,
            artifacts: run.identities,
          }}
        />
      </section>
      <section>
        <h2>Load points</h2>
        <p>
          Each pair shows the first and second repeat. Select a bar or a table
          row to inspect the measurement.
        </p>
        <div className="capacity-plots">
          {metrics.map(([key, title]) => {
            const max = Math.max(...run.points.map((x) => x[key] ?? 0));
            return (
              <div key={key}>
                <h3>{title}</h3>
                {[2, 8, 24].map((n) => (
                  <div className="capacity-pair" key={n}>
                    <strong>{n}</strong>
                    <div>
                      {run.points.map(
                        (q, i) =>
                          q.n === n && (
                            <button
                              type="button"
                              key={i}
                              aria-label={
                                title + ", " + label(q) + ", " + fmt(q[key])
                              }
                              aria-pressed={i === index}
                              onClick={() => select(i)}
                            >
                              <svg
                                aria-hidden="true"
                                viewBox="0 0 100 8"
                                preserveAspectRatio="none"
                              >
                                <rect
                                  width={max ? (100 * (q[key] ?? 0)) / max : 0}
                                  height="8"
                                />
                              </svg>
                              <span>{fmt(q[key])}</span>
                            </button>
                          ),
                      )}
                    </div>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Load point table"
        >
          <table>
            <thead>
              <tr>
                <th>Records / repeat</th>
                <th>Result</th>
                <th>Events/s</th>
                <th>Drain (s)</th>
                <th>MiB</th>
                <th>Peak lag</th>
              </tr>
            </thead>
            <tbody>
              {run.points.map((q, i) => (
                <tr key={i} className={i === index ? "selected" : ""}>
                  <td>
                    <button
                      aria-label={"Inspect " + label(q)}
                      aria-pressed={i === index}
                      onClick={() => select(i)}
                    >
                      {q.n} / {q.repeat}
                    </button>
                  </td>
                  <td>{q.status}</td>
                  {metrics.map(([key]) => (
                    <td key={key}>{fmt(q[key])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section aria-live="polite">
        <h2>{label(p)}</h2>
        <p>
          {p.utc} · {p.observations} offset observation
          {p.observations === 1 ? "" : "s"}
          {p.generator_limited ? " · Generator limited" : ""}
        </p>
        <Facts
          values={{
            "Requested records/s": fmt(p.requested),
            "Offered records/s": fmt(p.offered),
            "Admitted records/s": fmt(p.admitted),
            "Completed events/s": fmt(p.completed),
            "Completed input B/s": fmt(p.bytes),
            "ACK to drain (s)": fmt(p.sink),
            "Lag growth (records)": fmt(p.growth),
            "Recovery (s)": fmt(p.recovery),
          }}
        />
        <RecordDetails
          title="Point values and evidence digests"
          value={{ run: run.id, burst: index + 1, ...p }}
        />
      </section>
      <section>
        <h2>Java components</h2>
        <p>
          Two series of 50 operations after 10 warmups. Audit assembly consumes
          six records per operation. Recorded rows come from the reviewed
          OpenSSH lab. Other inputs are synthetic.
        </p>
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Component measurements"
        >
          <table>
            <thead>
              <tr>
                <th>Operation</th>
                <th>Ops/s 1</th>
                <th>Ops/s 2</th>
                <th>p50 ms</th>
                <th>p95 ms</th>
                <th>p99 ms</th>
              </tr>
            </thead>
            <tbody>
              {run.components.map((c) => (
                <tr key={c.stage}>
                  <th scope="row">{c.stage}</th>
                  {[...c.rates, ...c.ms].map((v, i) => (
                    <td key={i}>{fmt(v)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <RecordDetails
          title="Component measurement identities"
          value={run.components}
        />
      </section>
    </>
  );
}

export function Capacity({ read }: { read: Connection }) {
  const request = useResource<{ items: Item[] }>(read, api("capacity"));
  const [index, setIndex] = useState(0);
  if (!request.data) return <State request={request} />;
  const items = request.data.items;
  const run = items[index];
  if (!run)
    return (
      <section>
        No completed capacity runs have been approved for this console.
      </section>
    );
  return (
    <>
      <section>
        <label>
          Measured run
          <select
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {items.map((item, i) => (
              <option key={item.id} value={i}>
                {i + 1} ·{" "}
                {"error" in item
                  ? item.error
                  : new Date(item.completed).toISOString()}
              </option>
            ))}
          </select>
        </label>
      </section>
      {"error" in run ? (
        <section role="status">
          Measurement evidence is {run.error}. No capacity result is available.
        </section>
      ) : (
        <Results key={run.id} run={run} />
      )}
    </>
  );
}
