export type Head = {
  deployment_id: string;
  expected_revision: number;
  expected_command_sha256: string | null;
};
type Result = {
  sources?: string[];
  mappings?: string[];
  flags?: Record<string, boolean>;
  state?: string;
  bundle_sha256?: string;
  head?: Head;
  command?: {
    action: string;
    deployment_id: string;
    participants: { worker_id: string; incarnation: string }[];
  };
  report?: { passed: boolean; cases: { id: string; category: string }[] };
};
type ReplayProgress = {
  mode: "historical" | "current";
  run_id: string;
  committed_units: number;
  total_units: number;
};
type Progress = {
  state: string;
  command_sha256: string;
  revision: number;
  participants: {
    worker_id: string;
    incarnation: string;
    durable: boolean;
    rejected: boolean;
  }[];
};
export type Job = {
  sequence: number;
  id: string;
  operation: string;
  state: string;
  error?: string;
  progress?: Progress | ReplayProgress;
  result?: Result;
};
export function JobView({ job }: { job: Job }) {
  const { result } = job;
  const progress =
    job.progress && "participants" in job.progress ? job.progress : undefined;
  const replay =
    job.progress && "committed_units" in job.progress
      ? job.progress
      : undefined;
  return (
    <section aria-label="Job status">
      <h2>Job status</h2>
      <p role="status">
        {job.operation} ·{" "}
        <strong>{progress?.state ?? result?.state ?? job.state}</strong>
      </p>
      <details>
        <summary>Job identifier</summary>
        <code>{job.id}</code>
      </details>
      {job.state === "queued" && (
        <p>
          Waiting for a configured worker. This job can be recovered after
          refresh.
        </p>
      )}
      {job.state === "running" && !job.progress && (
        <p>
          Waiting for a worker result. If this persists, check the worker
          process and refresh this job.
        </p>
      )}
      {result?.sources && (
        <dl>
          <dt>Compatible sources</dt>
          <dd>{result.sources.length}</dd>
          <dt>Mappings</dt>
          <dd>{result.mappings?.length ?? 0}</dd>
        </dl>
      )}
      {result?.command && (
        <dl>
          <dt>Prepared action</dt>
          <dd>{result.command.action}</dd>

          <dt>Expected signed revision</dt>
          <dd>{result.head?.expected_revision}</dd>
          <dt>Participating workers</dt>
          <dd>{result.command.participants.length}</dd>
        </dl>
      )}
      {result?.flags && (
        <dl>
          {Object.entries(result.flags).map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value ? "Yes" : "No"}</dd>
            </div>
          ))}
        </dl>
      )}
      {result?.report && (
        <>
          <h3>Sample report · {result.report.passed ? "Passed" : "Failed"}</h3>
          <p>{result.report.cases.length} sample cases</p>
          <details>
            <summary>Sample case identifiers and outcomes</summary>
            <ul>
              {result.report.cases.map((c) => (
                <li key={c.id}>
                  {c.id} · {c.category}
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
      {replay && (
        <p role="status">
          {replay.mode} replay · {replay.committed_units} of{" "}
          {replay.total_units}{" "}
          {replay.mode === "historical" ? "units" : "schedule steps"} committed
        </p>
      )}
      {progress && (
        <>
          <p>Revision {progress.revision}</p>
          <ul>
            {progress.participants.map((p, index) => (
              <li key={p.worker_id}>
                Worker {index + 1} ·{" "}
                {p.rejected
                  ? "Rejected"
                  : p.durable
                    ? "Acknowledged"
                    : "Waiting"}
              </li>
            ))}
          </ul>
          <details>
            <summary>Command and worker identifiers</summary>
            <p>
              Command · <code>{progress.command_sha256}</code>
            </p>
            {progress.participants.map((p, index) => (
              <p key={p.worker_id}>
                Worker {index + 1} · {p.worker_id} / {p.incarnation}
              </p>
            ))}
          </details>
        </>
      )}
      {result && (
        <details>
          <summary>Operation receipt</summary>
          <pre>{JSON.stringify(result, null, 2)}</pre>
        </details>
      )}
    </section>
  );
}
