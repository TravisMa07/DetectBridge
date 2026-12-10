import { useState } from "react";
import { api, link, State, useResource, utc, type Connection } from "./console";
import { comparisonRows } from "./comparisonModel";
import type { EventDetail } from "./Events";

function valueCell(value: unknown) {
  if (value === undefined)
    return <span className="scope">Absent from view</span>;
  return <code>{JSON.stringify(value)}</code>;
}

function EventHeading({ event }: { event: EventDetail }) {
  return (
    <>
      <strong>{event.source}</strong>
      <small>{utc(event.time ?? event.arrival_time)}</small>
      {event.log_excerpt && <p>{event.log_excerpt}</p>}
    </>
  );
}

export function EventComparison({
  read,
  params,
  snapshot,
  current,
}: {
  read: Connection;
  params: URLSearchParams;
  snapshot: string;
  current: EventDetail;
}) {
  const pinned = params.get("compare");
  const [showEqual, setShowEqual] = useState(false);
  const result = useResource<EventDetail>(
    read,
    pinned && pinned !== current.id
      ? api("events/" + encodeURIComponent(pinned), {
          profile: params.get("profile") ?? "archive",
          snapshot,
        })
      : null,
  );
  if (!pinned)
    return (
      <a
        className="compare-action"
        href={link(params, "events", { compare: current.id })}
      >
        Compare with another event
      </a>
    );
  const rows = result.data ? comparisonRows(result.data, current) : [];
  const equalCount = rows.filter((row) => row.same).length;
  return (
    <section className="event-comparison" aria-label="Compare events">
      <div className="section-head">
        <h3>Compare events</h3>
        <a href={link(params, "events", { compare: null })}>Clear comparison</a>
      </div>
      {pinned === current.id ? (
        <p>
          This event is pinned. Open another event in this timeline to compare
          their recorded fields.
        </p>
      ) : (
        <>
          <State request={result} />
          {result.data && (
            <>
              <p className="scope">
                Normalized fields and recorded outcome counts. Rule fields come
                from the available matched rule conditions.
              </p>
              <label className="compare-toggle">
                <input
                  type="checkbox"
                  checked={showEqual}
                  onChange={(e) => setShowEqual(e.target.checked)}
                />
                Show identical fields ({equalCount})
              </label>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Field</th>
                      <th>
                        Pinned event
                        <EventHeading event={result.data} />
                      </th>
                      <th>
                        Selected event
                        <EventHeading event={current} />
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows
                      .filter((row) => showEqual || !row.same)
                      .map((row) => (
                        <tr key={row.field}>
                          <th scope="row">
                            {row.field}
                            {row.ruleField && <small>Rule field</small>}
                          </th>
                          <td>{valueCell(row.first)}</td>
                          <td>{valueCell(row.second)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              {rows.length === equalCount && (
                <p>No differences in the available fields.</p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
