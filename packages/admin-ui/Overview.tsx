import { useEffect, useState } from "react";
import { SourceCoverage } from "./SourceCoverage";
import {
  api,
  Facts,
  link,
  State,
  utc,
  useResource,
  type Connection,
} from "./console";

type Point = {
  topic: string;
  topic_id: string;
  deployment_id: string;
  partition: number;
  start: number;
  end: number;
  offset_start: number;
  offset_end: number;
  peak: number;
  peak_at: number;
  arrivals: number | null;
  arrival_start: number | null;
  arrival_end: number | null;
  coverage_complete: boolean;
  backlog: number;
  observed_at: number;
};
export type Observations = {
  start: number;
  end: number;
  last_observed_at: number | null;
  status: "unavailable" | "stale" | "unknown" | "observed";
  points: Point[];
};
const statusLabel: Record<Observations["status"], string> = {
  unavailable: "Observation failed",
  stale: "Stale observations",
  unknown: "No observations",
  observed: "Observed",
};

type Volume = {
  start: number;
  end: number;
  observed_at: number;
  unit: "events";
  unprojectable: number;
  points: { start: number; end: number; count: number }[];
};
function EventVolume({
  read,
  params,
  start,
  end,
}: {
  read: Connection;
  params: URLSearchParams;
  start: number;
  end: number;
}) {
  const source = params.get("source"),
    run = params.get("run");
  const result = useResource<Volume>(
    read,
    api("volume", { start, end, source, run }),
  );
  const volume = result.data;
  const points = volume?.points ?? [];
  const max = Math.max(1, ...points.map((p) => p.count));
  const target = (from: number, until: number) =>
    link(params, "events", {
      profile: "search",
      start: from,
      end: until,
      topic: null,
      topic_id: null,
      deployment: null,
      time_basis: null,
      offset_start: null,
      offset_end: null,
      snapshot: null,
      cursor: null,
      event: null,
      node: null,
      member: null,
      rule: null,
      outcome: null,
    });
  return (
    <section>
      <h2>Event volume</h2>
      <p className="scope">
        {source ?? "All indexed sources"} · {run ? "Selected run" : "All runs"}{" "}
        · UTC event time
      </p>
      {run && (
        <details>
          <summary>Run identifier</summary>
          <code>{run}</code>
        </details>
      )}
      <State request={result} />
      {volume && (
        <>
          <Facts
            values={{
              "Tagged events": points.reduce((n, p) => n + p.count, 0),
              "Observed at": utc(volume.observed_at),
              "Events without searchable time": volume.unprojectable,
            }}
          />
          <div
            className="bars volume"
            aria-label="Tagged decisions by event time"
          >
            {points.map((p) => (
              <a
                key={p.start}
                href={target(p.start, p.end)}
                aria-label={"Inspect " + p.count + " events at " + utc(p.start)}
                title={p.count + " events · " + utc(p.start)}
                style={{
                  left: ((p.start - start) / (end - start)) * 100 + "%",
                  width: ((p.end - p.start) / (end - start)) * 100 + "%",
                  height: Math.max(3, (p.count / max) * 100) + "%",
                }}
              />
            ))}
          </div>
          <div className="axis">
            <span>{utc(start)}</span>
            <span>{utc(end)}</span>
          </div>
          <details>
            <summary>Event counts by interval</summary>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Event-time interval (UTC)</th>
                    <th>Tagged events</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((p) => (
                    <tr key={p.start}>
                      <td>
                        <a href={target(p.start, p.end)}>
                          {utc(p.start)} – {utc(p.end)}
                        </a>
                      </td>
                      <td>{p.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  );
}

export function Overview({
  read,
  params,
}: {
  read: Connection;
  params: URLSearchParams;
}) {
  const [tick, setTick] = useState(0);
  const [range, setRange] = useState(900);
  const end = params.get("end");
  const start = params.get("start");
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000));
  useEffect(() => {
    const id = setInterval(() => {
      setNow(Math.floor(Date.now() / 1000));
      setTick((t) => t + 1);
    }, 15000);
    return () => clearInterval(id);
  }, []);
  const windowEnd = end && start ? Number(end) : now;
  const windowStart = end && start ? Number(start) : windowEnd - range;
  const topic = params.get("topic");
  const observation = useResource<Observations>(
    read,
    api("observations", { start: windowStart, end: windowEnd }),
    tick,
  );
  const points = observation.data?.points ?? [];
  const topics = [...new Set(points.map((p) => p.topic))].sort();
  const peak = points.reduce<Point | null>(
    (p, current) => (!p || current.peak > p.peak ? current : p),
    null,
  );
  const activeTopic = topic ?? peak?.topic ?? topics[0];
  const series = points.filter((p) => p.topic === activeTopic);
  const latest = series.at(-1);
  const peakInScope = series.reduce<Point | undefined>(
    (best, p) => (!best || p.peak > best.peak ? p : best),
    undefined,
  );
  function events(p?: Point) {
    return link(params, "events", {
      profile: "archive",
      time_basis: "arrival",
      topic: p?.topic ?? activeTopic,
      topic_id: p?.topic_id ?? latest?.topic_id,
      deployment: p?.deployment_id ?? latest?.deployment_id,
      start: p?.start ?? windowStart,
      end: p?.end ?? windowEnd,
      event: null,
      node: null,
      member: null,
      cursor: null,
      snapshot: null,
      offset_start: p?.offset_start,
      offset_end: p?.offset_end,
      input_cursor: null,
      job: null,
    });
  }
  const maximum = Math.max(1, ...series.map((p) => p.peak));
  return (
    <>
      <section>
        <div className="section-head">
          <h2>Pipeline observations</h2>
          <div className="toolbar">
            {start && end ? (
              <a href={link(params, "overview", { start: null, end: null })}>
                Follow latest observations
              </a>
            ) : (
              <label>
                Window
                <select
                  aria-label="Window"
                  value={range}
                  onChange={(e) => setRange(Number(e.target.value))}
                >
                  <option value={900}>Last 15 minutes</option>
                  <option value={3600}>Last hour</option>
                  <option value={86385}>Last 24 hours</option>
                </select>
              </label>
            )}
            <button
              onClick={() => {
                setNow(Math.floor(Date.now() / 1000));
                setTick((t) => t + 1);
              }}
            >
              Refresh observations
            </button>
          </div>
        </div>
        <p className="scope">
          {utc(windowStart)} – {utc(windowEnd)} · UTC
        </p>
        <State request={observation} />
        {observation.data && (
          <>
            <div className="pipeline" aria-label="Pipeline stages">
              <a href={events()}>
                <strong>Kafka partitions</strong>
                <span>Published records</span>
              </a>
              <span aria-hidden="true">→</span>
              <a href={events(peakInScope?.peak ? peakInScope : undefined)}>
                <strong>Archive</strong>
                <span>
                  {statusLabel[observation.data.status]}
                  {peakInScope && peakInScope.peak > 0
                    ? " · peak " + peakInScope.peak + " pending records"
                    : ""}
                </span>
              </a>
            </div>
            <Facts
              values={{
                "Last successful observation": utc(
                  observation.data.last_observed_at,
                ),
                Scope: activeTopic
                  ? activeTopic + " · partition 0"
                  : "No partition observations",
              }}
            />
            {observation.data.status === "unavailable" && (
              <p className="notice">
                The latest preservation inspection failed. The chart contains
                earlier successful observations where available.
              </p>
            )}
            {observation.data.status === "stale" && (
              <p className="notice">
                No fresh preservation observation in the selected interval.
              </p>
            )}
            {observation.data.status === "unknown" && (
              <p>No measurements cover this window.</p>
            )}
          </>
        )}
      </section>
      <SourceCoverage
        read={read}
        params={params}
        start={windowStart}
        end={windowEnd}
        version={tick}
        observations={observation}
      />
      <EventVolume
        read={read}
        params={params}
        start={windowStart}
        end={windowEnd}
      />
      {topics.length > 0 && (
        <section>
          <div className="section-head">
            <h2>Archive backlog</h2>
            <label>
              Partition
              <select
                aria-label="Partition"
                value={activeTopic}
                onChange={(e) => {
                  location.hash = link(params, "overview", {
                    topic: e.target.value,
                  });
                }}
              >
                {(topic && !topics.includes(topic)
                  ? [...topics, topic]
                  : topics
                ).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
          </div>
          {latest ? (
            <>
              <Facts
                values={{
                  "Latest backlog": latest.backlog + " records",
                  "Observed at": utc(latest.observed_at),
                }}
              />
              <details>
                <summary>Partition identifiers</summary>
                <Facts
                  values={{
                    Deployment: latest.deployment_id,
                    "Topic ID": latest.topic_id,
                  }}
                />
              </details>
              <p className="scope">
                Peak pending records per interval · {activeTopic} · partition{" "}
                {latest.partition}
              </p>
              <div
                className="bars"
                aria-label="Archive backlog by observed interval"
              >
                {series.map((p) => (
                  <a
                    key={p.start + p.topic_id}
                    href={events(p)}
                    title={utc(p.peak_at) + " · " + p.peak + " pending records"}
                    aria-label={
                      "Inspect " +
                      p.peak +
                      " pending records at " +
                      utc(p.peak_at)
                    }
                    style={{
                      left:
                        ((p.start - windowStart) / (windowEnd - windowStart)) *
                          100 +
                        "%",
                      width:
                        ((p.end - p.start) / (windowEnd - windowStart)) * 100 +
                        "%",
                      height: Math.max(3, (p.peak / maximum) * 100) + "%",
                    }}
                  />
                ))}
              </div>
              <div className="axis">
                <span>{utc(windowStart)}</span>
                <span>{utc(windowEnd)}</span>
              </div>
              <details open>
                <summary>Partition measurements</summary>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Interval (UTC)</th>
                        <th>Peak backlog (records)</th>
                        <th>Latest backlog (records)</th>
                        <th>Arrivals (physical records)</th>
                        <th>Arrival interval (UTC)</th>
                        <th>Observed at</th>
                      </tr>
                    </thead>
                    <tbody>
                      {series.map((p) => (
                        <tr key={p.start + p.topic_id}>
                          <td>
                            <a href={events(p)}>
                              {utc(p.start)} – {utc(p.end)}
                            </a>
                          </td>
                          <td>{p.peak}</td>
                          <td>{p.backlog}</td>
                          <td>
                            {p.arrivals ?? "Unknown"}
                            {p.arrivals != null && !p.coverage_complete
                              ? " · partial"
                              : ""}
                          </td>
                          <td>
                            {p.arrivals != null &&
                            p.arrival_start != null &&
                            p.arrival_end != null
                              ? `(${utc(p.arrival_start)}, ${utc(p.arrival_end)}]`
                              : "Unknown"}
                          </td>
                          <td>{utc(p.observed_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </>
          ) : (
            <p>The selected partition has no observations in this window.</p>
          )}
        </section>
      )}
    </>
  );
}
