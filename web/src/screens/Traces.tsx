import { Fragment, useEffect, useMemo, useState } from "react";
import { ErrorNote, useData } from "../components";

// Traces (#/traces), a working tab: what Lore's runs did, step by step, from the traces it reports through
// OpenTelemetry (DESIGN.md, "Observability"). The recent runs and pulls (API requests when asked for), each summed up;
// choosing one shows its timeline, each span a bar, and choosing a span shows what it recorded. Read through the
// server from the trace viewer; metadata only.

type Summary = { id: string; name: string; kind: "run" | "pull" | "api" | "other"; started: string; ms: number;
  spans: number; jobs: number; saved_replies: number; model_calls: number; models: string[]; tokens_in: number;
  tokens_out: number; errors: number; group: string | null };
type Span = { id: string; parent: string | null; name: string; scope: string; at_ms: number; ms: number;
  error: boolean; attrs: Record<string, string | number | boolean | null> };
type List = { available: boolean; error: string | null; traces: Summary[] };

const WINDOWS: [number, string][] = [[1, "Last hour"], [6, "Last 6 hours"], [24, "Last 24 hours"], [168, "Last 7 days"]];

const took = (ms: number) => (ms >= 60000 ? `${(ms / 60000).toFixed(1)} min` : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s`
  : `${Math.round(ms)} ms`);
const when = (iso: string) => new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit",
  minute: "2-digit", second: "2-digit" });
const what = (t: Summary) => t.kind === "run" ? t.name.replace(/^lore\.run /, "") : t.kind === "pull" ? "pull" : t.name;
const n = (x: number) => x.toLocaleString();

// The kind of a span, for its colour: a model call, an AI job (saved reply or not), a step or run, or the rest.
function spanKind(s: Span): string {
  if (s.error) return "err";
  if (s.name.startsWith("chat ") || s.name === "anthropic.messages.create") return "call";
  if (s.name.startsWith("lore.ai.job ")) return s.attrs["lore.saved_reply"] ? "saved" : "job";
  if (s.name.startsWith("lore.run ") || s.name.startsWith("lore.step ")) return "step";
  return "other";
}

function Timeline({ id }: { id: string }) {
  const { data, error } = useData<{ trace: Summary & { timeline: Span[] } }>(`/api/traces/${id}`, [id]);
  const [pick, setPick] = useState<string | null>(null);
  const rows = useMemo(() => {
    const spans = data?.trace.timeline || [];
    const byId = new Map(spans.map((s) => [s.id, s]));
    const depth = (s: Span): number => (s.parent && byId.has(s.parent) ? 1 + depth(byId.get(s.parent)!) : 0);
    // Children right under their parent, in start order.
    const kids = new Map<string | null, Span[]>();
    for (const s of spans) {
      const p = s.parent && byId.has(s.parent) ? s.parent : null;
      kids.set(p, [...(kids.get(p) || []), s]);
    }
    const out: { s: Span; d: number }[] = [];
    const walk = (p: string | null) => (kids.get(p) || []).forEach((s) => { out.push({ s, d: depth(s) }); walk(s.id); });
    walk(null);
    return out;
  }, [data]);
  useEffect(() => setPick(null), [id]);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <p className="muted">Loading the trace…</p>;
  const total = Math.max(data.trace.ms, 1);
  const chosen = rows.find((r) => r.s.id === pick)?.s;
  return (
    <div className="trdetail">
      <div className="trhead">
        <strong>{what(data.trace)}</strong>
        <span className="muted">{when(data.trace.started)} · {took(data.trace.ms)} · {data.trace.spans} spans · trace {data.trace.id}</span>
      </div>
      <div className="trtl" role="list">
        {rows.map(({ s, d }) => (
          <button key={s.id} role="listitem" className={"trrow" + (pick === s.id ? " on" : "")} onClick={() => setPick(s.id === pick ? null : s.id)}>
            <span className="trname" style={{ paddingLeft: `${d * 14}px` }} title={s.name}>{s.name}</span>
            <span className="trtrack">
              <span className={"trbar " + spanKind(s)} style={{ left: `${(s.at_ms / total) * 100}%`, width: `${Math.max((s.ms / total) * 100, 0.4)}%` }} />
            </span>
            <span className="trms">{took(s.ms)}</span>
          </button>
        ))}
      </div>
      <div className="trkey">
        <span><i className="trbar step" />run or step</span><span><i className="trbar job" />AI job, model called</span>
        <span><i className="trbar saved" />AI job, saved reply</span><span><i className="trbar call" />model call</span>
        <span><i className="trbar err" />error</span>
      </div>
      {chosen && (
        <div className="trattrs">
          <div className="dlvsub">{chosen.name}</div>
          <table className="small"><tbody>
            <tr><th>Started</th><td>+{took(chosen.at_ms)}</td></tr>
            <tr><th>Took</th><td>{took(chosen.ms)}</td></tr>
            {Object.entries(chosen.attrs).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => (
              <tr key={k}><th>{k}</th><td>{String(v)}</td></tr>
            ))}
          </tbody></table>
        </div>
      )}
    </div>
  );
}

export default function TracesScreen() {
  const [hours, setHours] = useState(24);
  const [api, setApi] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const { data, error, reload } = useData<List>(`/api/traces?hours=${hours}&api=${api}&limit=100`, []);
  useEffect(() => {
    const t = setInterval(reload, 15000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hours, api]);
  return (
    <div>
      <p className="lede compact">What each of Lore's runs did, step by step: how long it took, its model calls, the saved replies it used, and its tokens.</p>
      <div className="controls">
        <select value={hours} onChange={(e) => setHours(Number(e.target.value))}>
          {WINDOWS.map(([h, label]) => <option key={h} value={h}>{label}</option>)}
        </select>
        <label className="trcheck"><input type="checkbox" checked={api} onChange={(e) => setApi(e.target.checked)} /> Include API requests</label>
        <button className="btn small" onClick={reload}>Refresh</button>
        {data && <span className="muted">{data.traces.length} trace{data.traces.length === 1 ? "" : "s"}</span>}
      </div>
      <ErrorNote error={error} />
      {data && !data.available && <div className="notice error">{data.error}</div>}
      {data && data.available && data.traces.length === 0 && <p className="muted">Nothing in this window yet.</p>}
      {data && data.traces.length > 0 && (
        <table className="small trtable">
          <thead><tr>
            <th>When</th><th>What</th><th>Group</th><th className="num">Took</th><th className="num">Model calls</th>
            <th className="num">Saved replies</th><th className="num">Tokens in</th><th className="num">Tokens out</th><th className="num">Errors</th>
          </tr></thead>
          <tbody>
            {data.traces.map((t) => (<Fragment key={t.id}>
              <tr className={"trpick" + (open === t.id ? " on" : "")} onClick={() => setOpen(open === t.id ? null : t.id)}>
                <td>{when(t.started)}</td>
                <td><span className={"trtag " + t.kind}>{t.kind}</span> {what(t)}{t.models.length > 0 && <span className="muted"> · {t.models.join(", ")}</span>}</td>
                <td>{t.group || ""}</td>
                <td className="num">{took(t.ms)}</td>
                <td className="num">{n(t.model_calls)}</td>
                <td className="num">{n(t.saved_replies)}</td>
                <td className="num">{n(t.tokens_in)}</td>
                <td className="num">{n(t.tokens_out)}</td>
                <td className={"num" + (t.errors ? " trbad" : "")}>{n(t.errors)}</td>
              </tr>
              {open === t.id && <tr className="tropen"><td colSpan={9}><Timeline id={t.id} /></td></tr>}
            </Fragment>))}
          </tbody>
        </table>
      )}
    </div>
  );
}
