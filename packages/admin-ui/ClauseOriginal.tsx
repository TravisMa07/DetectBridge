import { useState } from "react";
import { api, useResource, type Connection } from "./console";
import { sourceSpan, type SourceField } from "./clauseEvidence";

export type OriginalScope = {
  read: Connection;
  snapshot: string;
  occurrence: string;
  members: { record_id: string; evidence_sha256: string }[];
  linked: number[];
  refresh: number;
};
type Original = {
  record_id: string;
  evidence_sha256: string;
  content: string;
  encoding: "utf-8" | "base64";
  byte_length: number;
  shown_bytes: number;
  truncated: boolean;
};

export function ClauseOriginal({
  scope,
  field,
}: {
  scope: OriginalScope;
  field?: SourceField;
}) {
  const [selected, setSelected] = useState(scope.linked[0]);
  const index = scope.linked.includes(selected) ? selected : scope.linked[0];
  const member = scope.members[index];
  const original = useResource<Original>(
    scope.read,
    member
      ? api("originals/" + encodeURIComponent(scope.occurrence), {
          snapshot: scope.snapshot,
          member: index,
        })
      : null,
    scope.refresh,
  );
  const data = original.data;
  const verified =
    data &&
    member &&
    data.record_id === member.record_id &&
    data.evidence_sha256 === member.evidence_sha256;
  const span =
    verified && field && data.encoding === "utf-8"
      ? sourceSpan(data.content, field, data.truncated)
      : null;
  if (!member)
    return (
      <p>No receipt-linked original record is available for this occurrence.</p>
    );
  return (
    <>
      {scope.linked.length > 1 ? (
        <label>
          Original to inspect
          <select
            value={index}
            onChange={(e) => setSelected(Number(e.target.value))}
          >
            {scope.linked.map((i) => (
              <option key={i} value={i}>
                Record {i + 1} of {scope.members.length}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <h6>Original record {index + 1}</h6>
      )}
      {original.error && (
        <p role="status">Original unavailable · {original.error}</p>
      )}
      {original.loading && !data && <p role="status">Reading original…</p>}
      {data && !verified && (
        <p role="status">Original record identity could not be verified.</p>
      )}
      {verified &&
        (data.encoding === "base64" ? (
          <p>
            Binary original · {data.byte_length} bytes. View its base64 preview
            in Input records.
          </p>
        ) : (
          <>
            <p>
              {span
                ? "The highlight locates the mapped source value in this record."
                : "An exact source location could not be established in this preview."}
            </p>
            <pre className="original-log">
              {span ? (
                <>
                  {data.content.slice(0, span.start)}
                  <mark>{data.content.slice(span.start, span.end)}</mark>
                  {data.content.slice(span.end)}
                </>
              ) : (
                data.content
              )}
            </pre>
            <small>
              {data.truncated ? "Truncated preview" : "Complete record"} ·{" "}
              {data.shown_bytes} of {data.byte_length} bytes
            </small>
          </>
        ))}
    </>
  );
}
