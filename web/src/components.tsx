import { useEffect, useState } from "react";
import { ApiError, get, Status } from "./api";

export function VerdictLabel({ verdict, blocked }: { verdict: string | null | undefined; blocked?: boolean }) {
  if (blocked) return <span className="verdict blocked">Blocked</span>;
  if (verdict === "match") return <span className="verdict match">Match</span>;
  if (verdict === "partial") return <span className="verdict partial">Partial</span>;
  if (verdict === "mismatch") return <span className="verdict mismatch">Mismatch</span>;
  if (verdict === null) return <span className="verdict skip">Not scored</span>;
  return <span className="faint">No run yet</span>;
}

export function Seg<T extends string>({ value, options, onChange, labels }: {
  value: T; options: T[]; onChange: (v: T) => void; labels?: Record<string, string>;
}) {
  return (
    <span className="seg">
      {options.map((o) => (
        <button key={o} className={o === value ? "on" : ""} onClick={() => onChange(o)}>
          {labels?.[o] ?? o}
        </button>
      ))}
    </span>
  );
}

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
