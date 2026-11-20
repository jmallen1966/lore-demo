import { useEffect, useState } from "react";
import { ApiError, get, Status } from "./api";

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError ? error.message : String(error);
  const cap = error instanceof ApiError && error.status === 429;
  return <div className="notice error">{cap ? "Model-call cap reached. " : ""}{msg}</div>;
}

export function useStatus(intervalMs = 0): Status | null {
  const [status, setStatus] = useState<Status | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => get<Status>("/api/status").then((s) => alive && setStatus(s)).catch(() => {});
    load();
    const t = intervalMs ? setInterval(load, intervalMs) : undefined;
    return () => {
      alive = false;
      if (t) clearInterval(t);
    };
  }, [intervalMs]);
  return status;
}

export function useData<T>(path: string | null, deps: unknown[] = []): { data: T | null; error: unknown; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setError(null);
    get<T>(path).then((d) => alive && setData(d)).catch((e) => alive && setError(e));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps]);
  return { data, error, reload: () => setTick((t) => t + 1) };
}

// How an incident started, for people: the kind of problem as the headline, what fired under it in grey. Falls back
// to the full trigger statement, then the ticket's short description.
export function Started({ inc }: { inc?: { problem?: string | null; fired?: string | null; statement?: string | null;
  short_description?: string | null } }) {
  if (!inc) return null;
  if (!inc.problem) return <>{inc.statement || inc.short_description}</>;
  return <><strong>{inc.problem[0].toUpperCase() + inc.problem.slice(1)}</strong>
    {inc.fired && <div className="muted">{inc.fired}</div>}</>;
}
