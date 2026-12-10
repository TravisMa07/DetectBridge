import { useEffect, useState } from "react";
import type { ReactNode } from "react";

export const views = {
  events: "Events & detections",
  overview: "Overview",
  replays: "Replays",
  sources: "Sources & rules",
} as const;
export type View = keyof typeof views;
export type Connection = <T>(path: string, init?: RequestInit) => Promise<T>;
export type Changes = Record<string, string | number | null | undefined>;

export function useRoute() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const params = new URLSearchParams(hash.slice(1));
  const candidate = params.get("view") ?? "events";
  const view: View = Object.hasOwn(views, candidate)
    ? (candidate as View)
    : "events";
  return { view, params };
}

export function link(
  params: URLSearchParams,
  view: View,
  changes: Changes = {},
) {
  const next = new URLSearchParams(params);
  next.set("view", view);
  for (const [name, value] of Object.entries(changes)) {
    if (value == null || value === "") next.delete(name);
    else next.set(name, String(value));
  }
  return "#" + next.toString();
}

export function api(path: string, values: Changes = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value != null && value !== "") query.set(key, String(value));
  }
  return "/v1/console/" + path + (query.size ? "?" + query.toString() : "");
}

export type Resource<T> = { data?: T; error?: string; loading: boolean };
export function useResource<T>(
  read: (path: string, init?: RequestInit) => Promise<T>,
  url: string | null,
  version = 0,
): Resource<T> {
  const [resource, setResource] = useState<
    Resource<T> & { key: string | null }
  >({
    key: null,
    loading: true,
  });
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    let active = true;
    // Keep a successful response visible while refreshing the same scope.
    setResource((old) => ({
      key: url,
      loading: true,
      data: old.key === url ? old.data : undefined,
    }));
    read(url, { signal: controller.signal }).then(
      (data) => {
        if (active) setResource({ key: url, loading: false, data });
      },
      (e: unknown) => {
        if (active)
          setResource({ key: url, loading: false, error: message(e) });
      },
    );
    return () => {
      active = false;
      controller.abort();
    };
  }, [url, read, version]);
  return url && resource.key === url ? resource : { loading: !!url };
}

export const message = (err: unknown) =>
  err instanceof Error ? err.message : "Management API unavailable";
export function utc(value: number | string | null | undefined) {
  if (value == null) return "Unknown";
  if (typeof value === "string") return value;
  const date = new Date(value * 1000);
  return Number.isFinite(date.getTime())
    ? date.toISOString().replace(".000Z", "Z")
    : "Invalid time";
}
export const short = (id: string) =>
  id.length > 24 ? id.slice(0, 14) + "…" + id.slice(-6) : id;
export function State({
  request,
  children,
}: {
  request: Resource<unknown>;
  children?: ReactNode;
}) {
  if (request.error)
    return (
      <div className="notice" role="status">
        <strong>Query unavailable</strong>
        <p>{request.error}</p>
        {children}
      </div>
    );
  if (!request.data && request.loading) return <p role="status">Loading…</p>;
  return null;
}
export function Facts({ values }: { values: Record<string, ReactNode> }) {
  return (
    <dl className="facts">
      {Object.entries(values).map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{value ?? "Unavailable"}</dd>
        </div>
      ))}
    </dl>
  );
}
export function RecordDetails({
  value,
  title,
}: {
  value: unknown;
  title: string;
}) {
  return (
    <details>
      <summary>{title}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}
