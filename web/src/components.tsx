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

/** How often to reload, in milliseconds; falsy means don't. A function decides from the data last fetched, so a screen
 *  can poll only while the data says a job is running. */
export type Poll<T> = number | false | ((data: T | null) => number | false);

export function useData<T>(path: string | null, deps: unknown[] = [], poll?: Poll<T>): { data: T | null; error: unknown; reload: () => void } {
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
  const every = typeof poll === "function" ? poll(data) : poll;
  useEffect(() => {
    if (!every) return;
    const t = setInterval(() => setTick((n) => n + 1), every);
    return () => clearInterval(t);
  }, [every, path]);
  return { data, error, reload: () => setTick((t) => t + 1) };
}

// An incident, for people: its similarity statement (written from its narrative), or its ticket's short description
// until it is replayed.
export function Started({ inc }: { inc?: { statement?: string | null; short_description?: string | null } }) {
  if (!inc) return null;
  return <>{inc.statement || inc.short_description}</>;
}

// --- stamps ------------------------------------------------------------------------------------------------------------

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** A lake stamp (20251204T143200Z) as "4 Dec 14:32"; "—" when there is none. */
export function when(stamp: string | null): string {
  const m = stamp?.match(/(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/);
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[4]}:${m[5]}` : "—";
}
/** A lake stamp as its day only, "4 Dec"; the stamp itself when it isn't one. */
export const day = (stamp: string) => { const m = stamp.match(/(\d{4})(\d{2})(\d{2})T/); return m ? `${+m[3]} ${MONTHS[+m[2] - 1]}` : stamp; };

// --- the estate's things and sources, as they read ---------------------------------------------------------------------

// how each type, and each kind of a type with kinds, reads and is coloured
const LOOK: Record<string, [string, string]> = {
  LineOfBusiness: ["Line of business", "#f59e0b"],
  "Service:business": ["Business service", "#A100FF"], "Service:technical": ["Technical service", "#3b82f6"],
  "Service:platform": ["Platform", "#0d9488"], "Service:infrastructure": ["Infrastructure", "#059669"],
  "Service:api": ["API", "#65a30d"], Service: ["Service", "#3b82f6"],
  "Contact:team": ["Team", "#6366f1"], "Contact:person": ["Person", "#ec4899"], "Contact:rota": ["On-call rota", "#c2410c"],
  Contact: ["Contact", "#6366f1"], Role: ["Role", "#7c3aed"],
  "Rule:notify": ["Notify rule", "#ea580c"], "Rule:limit": ["Limit rule", "#b91c1c"], Rule: ["Rule", "#ea580c"],
  Agreement: ["Agreement", "#d97706"], Signal: ["Signal", "#0891b2"], Action: ["Action", "#16a34a"],
};
export const lookOf = (type: string, kind?: unknown) => LOOK[`${type}:${kind}`] || LOOK[type] || [type, "#94a3b8"];
/** What a thing is, as a card says it: "Service · platform", "Contact · person", "Agreement · sla". */
export const typeLabel = (type: string, kind?: unknown) => (kind ? `${type} · ${kind}` : lookOf(type)[0]);
export const SOURCE: Record<string, string> = { servicenow_cmdb: "CMDB", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty",
  ai: "AI" };

// --- a load's report ---------------------------------------------------------------------------------------------------

type Group = { source_file: string; records: string; in: number; mapped: number; skipped: Record<string, number>;
  failed: number; adds_up: boolean };
export type Report = { ok: boolean; why: string[]; records: Group[]; failed: { record: string; reason: string }[];
  files: { new: string[]; ignored: string[] }; fields: { new: { source_file: string; field: string }[] };
  missing: Record<string, Record<string, { count: number; of: number; records: string[] }>>;
  not_from_this_source: Record<string, string[]>;
  references: { unresolved: Record<string, { count: number; examples: string[] }> };
  since_last: { gone: { count: number; records: string[] }; new: { count: number; records: string[] } } | null;
  counts: { nodes: Record<string, number>; edges: Record<string, number> } };

const counts = (by: Record<string, number>) => Object.entries(by).map(([t, n]) => `${n} ${t}`).join(" · ");

export function ReportView({ r }: { r: Report }) {
  const setAside = r.records.flatMap((g) => Object.entries(g.skipped).map(([why, n]) => ({ why, n, file: g.source_file })));
  const unresolved = Object.entries(r.references.unresolved);
  const gaps = Object.entries(r.missing).flatMap(([t, fs]) => Object.entries(fs).map(([f, v]) => ({ t, f, ...v })));
  return (
    <div style={{ padding: "4px 0 10px" }}>
      <p>{r.ok ? "✓ Clean:" : "✗ Not clean:"} {counts(r.counts.nodes)}{r.why.length ? <span className="warn"> · {r.why.join(" · ")}</span> : null}</p>
      <table className="small">
        <thead><tr><th>Records from</th><th>in</th><th>mapped</th><th>set aside</th><th>failed</th></tr></thead>
        <tbody>{r.records.map((g) => (
          <tr key={g.source_file + g.records}>
            <td>{g.source_file} <span className="muted">{g.records}</span></td>
            <td>{g.in}</td><td>{g.mapped}</td><td>{Object.values(g.skipped).reduce((a, b) => a + b, 0) || ""}</td>
            <td>{g.failed ? <span className="warn">{g.failed}</span> : ""}{g.adds_up ? "" : <span className="warn"> doesn't add up</span>}</td>
          </tr>))}</tbody>
      </table>
      {setAside.length > 0 && <><h4>Set aside, and why</h4><ul>{setAside.map((s) => <li key={s.file + s.why}>{s.n} from {s.file}: {s.why}</li>)}</ul></>}
      {r.failed.length > 0 && <><h4>Failed</h4><ul>{r.failed.slice(0, 20).map((f, i) => <li key={i}>{f.record}: {f.reason}</li>)}</ul></>}
      {gaps.length > 0 && <><h4>Gaps in the source</h4><ul>{gaps.map((g) => <li key={g.t + g.f}>{g.t} {g.f}: missing on {g.count} of {g.of} ({g.records.join(", ")})</li>)}</ul></>}
      {r.files.new.length > 0 && <><h4>Files nothing reads</h4><p>{r.files.new.join(", ")}</p></>}
      {r.fields.new.length > 0 && <><h4>New fields</h4><p>{r.fields.new.map((f) => `${f.source_file} ${f.field}`).join(", ")}</p></>}
      {unresolved.length > 0 && <><h4>References that don't resolve</h4><ul>{unresolved.map(([rule, v]) => <li key={rule}>{rule}: {v.count}</li>)}</ul></>}
      {r.since_last && <p className="muted">Since the last load: {r.since_last.new.count} new, {r.since_last.gone.count} gone{r.since_last.gone.count ? ` (${r.since_last.gone.records.join(", ")})` : ""}.</p>}
      {Object.keys(r.not_from_this_source).length > 0 && <p className="muted">Not in this source: {Object.entries(r.not_from_this_source).map(([t, fs]) => `${t} ${fs.join(", ")}`).join("; ")}.</p>}
    </div>
  );
}
