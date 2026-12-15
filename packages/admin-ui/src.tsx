import { Capacity } from "./Capacity";
import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";

import { JobView, type Job, type Head } from "./JobView";
import { link, useRoute, views, type Connection, type View } from "./console";
import { Overview } from "./Overview";
import { Events } from "./Events";
import { Replays } from "./Replays";
import { ReviewedInputs } from "./ReviewedInputs";
type Pending = { body: string; key: string };
type Args = Record<string, string | number | null>;
const digest = /^[0-9a-f]{64}$/;
const terminal = (j: Job) => ["failed", "succeeded"].includes(j.state);
function App() {
  const { view, params } = useRoute();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [plan, setPlan] = useState("");
  const [bundle, setBundle] = useState("");
  const [suite, setSuite] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [id, setId] = useState(sessionStorage.getItem("job") ?? "");
  const [binding, setBinding] = useState<{ target: string; head: Head } | null>(
    null,
  );
  const [error, setError] = useState("");
  const [history, setHistory] = useState<Job[] | null>(null);
  const [nextJobs, setNextJobs] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const alert = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (error) alert.current?.focus();
  }, [error]);
  const request = useCallback(async function <T = Job>(
    url: string,
    bearer: string,
    init: RequestInit = {},
  ): Promise<T> {
    const res = await fetch(url, {
      ...init,
      headers: { ...init.headers, Authorization: "Bearer " + bearer },
      cache: "no-store",
      signal: init.signal
        ? AbortSignal.any([init.signal, AbortSignal.timeout(8000)])
        : AbortSignal.timeout(8000),
    });
    if (res.status === 401) {
      setToken("");
      setPassword("");
      throw Error(
        "Credential expired or invalid. Enter the current bearer credential.",
      );
    }
    const data = await res.json();
    if (!res.ok) {
      const code = data.error?.code ?? "management_api_unavailable";
      if (
        res.status === 410 &&
        [
          "cursor_expired",
          "snapshot_expired",
          "archive_snapshot_expired",
        ].includes(code)
      )
        throw Error("The retained snapshot expired. Start a fresh query.");
      if (code === "unavailable")
        throw Error(
          "Management query failed. Refresh after the backing service recovers.",
        );
      throw Error(String(code).replaceAll("_", " "));
    }
    return data;
  }, []);
  const read: Connection = useCallback(
    <T,>(url: string, init?: RequestInit) => request<T>(url, token, init),
    [request, token],
  );
  function fail(err: unknown) {
    setError(err instanceof Error ? err.message : "Management API unavailable");
    alert.current?.focus();
  }
  function observe(next: Job) {
    setJob(next);
    if (next.error) fail(Error(next.error.replaceAll("_", " ")));
    const result = next.result;
    if (result?.bundle_sha256) setBundle(result.bundle_sha256);
    if (next.operation === "inspect_candidate") {
      setBinding(
        result?.bundle_sha256 && result.head
          ? { target: result.bundle_sha256, head: result.head }
          : null,
      );
    }
  }
  const selectedJobId = view === "replays" ? (params.get("job") ?? id) : id;
  useEffect(() => {
    if (!selectedJobId || !token) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next: Job = await request(
          "/v1/jobs/" + encodeURIComponent(selectedJobId),
          token,
        );
        if (!live) return;
        observe(next);
        if (!terminal(next)) timer = setTimeout(poll, 850);
      } catch (err) {
        if (live) fail(err);
      }
    }
    void poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [selectedJobId, token, retry]);

  async function submit(operation: string, args: Args) {
    setError("");
    for (const key of ["plan_sha256", "bundle_sha256", "suite_sha256"]) {
      if (key in args && !digest.test(String(args[key]))) {
        fail(
          Error(
            "Enter a 64-character lowercase SHA-256 for " +
              key.split("_")[0] +
              ".",
          ),
        );
        return;
      }
    }
    const body = JSON.stringify({ operation, arguments: args });
    const old: Pending | null = JSON.parse(
      sessionStorage.getItem("pending") ?? "null",
    );
    if (old && old.body !== body) {
      fail(
        Error(
          "Recover the outstanding submission before starting another job.",
        ),
      );
      return;
    }
    const key = old?.key ?? crypto.randomUUID();
    sessionStorage.setItem("pending", JSON.stringify({ body, key }));
    setBusy(true);
    try {
      const next: Job = await request("/v1/jobs", token, {
        method: "POST",
        body,
        headers: { "Content-Type": "application/json", "Idempotency-Key": key },
      });
      sessionStorage.setItem("job", next.id);
      sessionStorage.removeItem("pending");
      observe(next);
      setId(next.id);
      if (operation === "replay")
        location.hash = link(params, "replays", {
          job: next.id,
          result_offset: null,
        });
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }
  async function jobsPage(before: number | null) {
    setBusy(true);
    try {
      const rows = await read<{ items: (Job & { sequence: number })[] }>(
        "/v1/jobs?limit=25" + (before ? "&before=" + before : ""),
      );
      setHistory((previous) =>
        before ? [...(previous ?? []), ...rows.items] : rows.items,
      );
      setNextJobs(
        rows.items.length === 25 ? rows.items.at(-1)!.sequence : null,
      );
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }
  const target = { bundle_sha256: bundle };
  function act(label: string, op: string, args: Args) {
    return (
      <button disabled={busy} onClick={() => void submit(op, args)}>
        {label}
      </button>
    );
  }
  function input(
    label: string,
    value: string,
    change: (value: string) => void,
  ) {
    return (
      <details>
        <summary>Enter digest manually</summary>
        <label>
          {label}
          <input
            spellCheck={false}
            value={value}
            onChange={(e) => change(e.target.value.trim())}
          />
        </label>
      </details>
    );
  }
  const prepared =
    job?.operation === "prepare_candidate" ? job.result : undefined;
  return (
    <>
      <header>
        <strong>DetectBridge</strong>
        {token && (
          <button
            onClick={() => {
              setToken("");
              setJob(null);
              setBinding(null);
              setHistory(null);
            }}
          >
            Disconnect
          </button>
        )}
      </header>
      {token && (
        <nav aria-label="Operator views">
          {(Object.keys(views) as View[]).map((v) => (
            <a
              key={v}
              href={link(params, v)}
              aria-current={view === v ? "page" : undefined}
            >
              {views[v]}
            </a>
          ))}
        </nav>
      )}
      <main>
        <h1>
          {token
            ? view === "events"
              ? "Log explorer"
              : views[view]
            : "Operator console"}
        </h1>
        {error && (
          <div ref={alert} tabIndex={-1} role="alert">
            {error}
          </div>
        )}
        {!token ? (
          <section>
            <h2>Operator access</h2>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setBusy(true);
                setError("");
                try {
                  await request("/v1/jobs?limit=1", password);
                  setToken(password);
                  setPassword("");
                } catch (err) {
                  fail(err);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                Bearer credential
                <input
                  type="password"
                  autoComplete="off"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              <button disabled={busy}>Connect</button>
            </form>
          </section>
        ) : (
          <>
            {sessionStorage.getItem("pending") && (
              <button
                disabled={busy}
                onClick={() => {
                  const stored = JSON.parse(sessionStorage.getItem("pending")!);
                  const pending = JSON.parse(stored.body);
                  void submit(pending.operation, pending.arguments);
                }}
              >
                Retry outstanding submission
              </button>
            )}
            {view === "overview" && <Overview read={read} params={params} />}
            {view === "capacity" && <Capacity read={read} />}
            {view === "events" && <Events read={read} params={params} />}
            {view === "replays" && (
              <Replays
                read={read}
                params={params}
                job={job}
                busy={busy}
                launch={(args) => submit("replay", args)}
              />
            )}
            {view === "sources" && (
              <>
                <section>
                  <h2>Source readiness</h2>
                  <ReviewedInputs
                    read={read}
                    kind="plan"
                    value={plan}
                    onSelect={setPlan}
                  />
                  {input("Reviewed plan SHA-256", plan, setPlan)}
                  {act("Inspect source", "inspect_source", {
                    plan_sha256: plan,
                  })}
                  {act("Import candidate", "import_candidate", {
                    plan_sha256: plan,
                  })}
                </section>
                <section>
                  <h2>Candidate lifecycle</h2>
                  <ReviewedInputs
                    read={read}
                    kind="candidate"
                    value={bundle}
                    onSelect={setBundle}
                  />
                  {input("Bundle SHA-256", bundle, setBundle)}
                  {act("Inspect candidate", "inspect_candidate", target)}
                  {act("Validate", "validate_candidate", target)}
                  <ReviewedInputs
                    read={read}
                    kind="suite"
                    value={suite}
                    onSelect={setSuite}
                  />
                  {input("Reviewed sample suite SHA-256", suite, setSuite)}
                  {act("Run samples", "test_candidate", {
                    ...target,
                    suite_sha256: suite,
                  })}
                  {act("Stage", "stage_candidate", target)}
                </section>
                <section>
                  <h2>Deployment</h2>
                  {binding?.target === bundle && binding ? (
                    <>
                      <p>Observed revision {binding.head.expected_revision}</p>
                      <details>
                        <summary>Deployment identifier</summary>
                        <code>{binding.head.deployment_id}</code>
                      </details>
                      {act("Prepare activation", "prepare_candidate", {
                        ...target,
                        action: "activate",
                        ...binding.head,
                      })}
                      {act("Prepare rollback", "prepare_candidate", {
                        ...target,
                        action: "rollback",
                        ...binding.head,
                      })}
                    </>
                  ) : (
                    <p>
                      Inspect a staged candidate to load its deployment head.
                    </p>
                  )}
                  {prepared?.head &&
                    prepared.command &&
                    prepared.bundle_sha256 === bundle &&
                    job &&
                    act(
                      prepared.command.action === "rollback"
                        ? "Publish rollback"
                        : "Activate",
                      prepared.command.action,
                      { ...prepared.head, proposal_id: job.id },
                    )}
                </section>
              </>
            )}
            {(view === "sources" || view === "replays") && (
              <>
                {job &&
                  job.id === selectedJobId &&
                  (view === "replays"
                    ? job.operation === "replay"
                    : job.operation !== "replay") && <JobView job={job} />}
                {id && (
                  <button
                    onClick={() => {
                      setError("");
                      setRetry((v) => v + 1);
                    }}
                  >
                    Refresh job status
                  </button>
                )}
                <section>
                  <h2>Recent jobs</h2>
                  <button disabled={busy} onClick={() => void jobsPage(null)}>
                    Load recent jobs
                  </button>
                  {history && nextJobs && (
                    <button
                      disabled={busy}
                      onClick={() => void jobsPage(nextJobs)}
                    >
                      Load older jobs
                    </button>
                  )}
                  {history && (
                    <ul>
                      {history.map((item) => (
                        <li key={item.id}>
                          <button
                            onClick={() => {
                              setError("");
                              sessionStorage.setItem("job", item.id);
                              setId(item.id);
                              observe(item);
                              location.hash = link(
                                params,
                                item.operation === "replay"
                                  ? "replays"
                                  : "sources",
                                {
                                  job:
                                    item.operation === "replay"
                                      ? item.id
                                      : null,
                                  result_offset: null,
                                },
                              );
                              setRetry((v) => v + 1);
                            }}
                          >
                            {item.operation.replaceAll("_", " ")} · job{" "}
                            {item.sequence}
                          </button>{" "}
                          {item.state}
                          <details>
                            <summary>Job reference</summary>
                            <code>{item.id}</code>
                          </details>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </>
            )}
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
