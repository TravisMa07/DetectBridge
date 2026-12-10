import { Facts } from "./console";

export type PipelineDiagnosticData = {
  eligibility?: string;
  integrity?: string;
  closure?: string;
  clock?: Partial<
    Record<
      "quality" | "basis" | "source_utc" | "first_observed" | "received" | "processed",
      string
    >
  >;
  findings?: { code: string; field?: string }[];
  findings_total?: number;
};

const readable = (value?: string) => value?.replaceAll("_", " ");

export function PipelineDiagnostics({
  diagnostics,
}: {
  diagnostics?: PipelineDiagnosticData;
}) {
  if (!diagnostics) return null;
  const { clock, findings, findings_total: total } = diagnostics;
  const fields = {
    "Evaluation eligibility": readable(diagnostics.eligibility),
    "Input integrity": readable(diagnostics.integrity),
    "Assembly closed by": readable(diagnostics.closure),
    "Timestamp quality": readable(clock?.quality),
    "Event time basis": readable(clock?.basis),
    "Source time (UTC)": clock?.source_utc,
    "First observed (UTC)": clock?.first_observed,
    "Received (UTC)": clock?.received,
    "Processed (UTC)": clock?.processed,
  };
  const recorded = Object.entries(fields).filter(([, value]) => value !== undefined);
  if (!recorded.length && total === undefined) return null;
  return (
    <details>
      <summary>
        Pipeline diagnostics
        {total ? ` · ${total} quality finding${total === 1 ? "" : "s"}` : ""}
      </summary>
      <Facts values={Object.fromEntries(recorded)} />
      {total === 0 && <p>No normalization findings were recorded.</p>}
      {findings && findings.length > 0 && (
        <ul>
          {findings.map((finding, index) => (
            <li key={index}>
              {readable(finding.code)}
              {finding.field && <> · <code>{finding.field}</code></>}
            </li>
          ))}
        </ul>
      )}
      {total !== undefined && total > (findings?.length ?? 0) && (
        <p>Showing {findings?.length ?? 0} of {total} findings.</p>
      )}
    </details>
  );
}
