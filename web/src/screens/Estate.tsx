import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The Estate tab (#/estate): each source's state, what needs a person, and what changed with each load.
// Everything else runs by itself.

type Summary = { ok: boolean; why: string[]; adapter: string; pull: string; nodes: number; edges: number;
  by_type: Record<string, number>; new: number | null; gone: number | null };
type Source = { source: string; label: string; pull: string | null; adapter: string | null;
  adapter_state: string | null; load: string | null; last: Summary | null;
  pulling: { state: string; error: string | null } | null };
type Need = { kind: string; source: string; label: string; adapter: string; first: boolean; change: string | null };
type Change = Summary & { source: string; label: string; load: string; new_adapter: boolean };
type Data = { sources: Source[]; needs: Need[]; changes: Change[] };

type Group = { source_file: string; records: string; in: number; mapped: number; skipped: Record<string, number>;
  failed: number; adds_up: boolean };
type Report = { ok: boolean; why: string[]; records: Group[]; failed: { record: string; reason: string }[];
  files: { new: string[]; ignored: string[] }; fields: { new: { source_file: string; field: string }[] };
  missing: Record<string, Record<string, { count: number; of: number; records: string[] }>>;
  not_from_this_source: Record<string, string[]>;
  references: { unresolved: Record<string, { count: number; examples: string[] }> };
  since_last: { gone: { count: number; records: string[] }; new: { count: number; records: string[] } } | null;
  counts: { nodes: Record<string, number>; edges: Record<string, number> } };
type Adapter = { label: string; adapter: string; text: string; changes: string[]; learnt: string[]; state: string;
  load: string | null; report: Report | null };

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function when(stamp: string | null): string {
  const m = stamp?.match(/(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/);
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[4]}:${m[5]}` : "—";
}
const stampOf = (name: string) => name.match(/\d{8}T\d{6}Z/)?.[0] || name;
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
const counts = (by: Record<string, number>) => Object.entries(by).map(([t, n]) => `${n} ${t}`).join(" · ");

export default function EstateScreen() {
  const d = useData<Data>("/api/estate");
  const [open, setOpen] = useState<string | null>(null);   // "load:<source>:<stamp>" or "adapter:<source>:<name>"
  const toggle = (k: string) => setOpen(open === k ? null : k);
  const sources = d.data?.sources || [];
  const needs = d.data?.needs || [];
  const changes = d.data?.changes || [];
  const [err, setErr] = useState<unknown>(null);
  const busy = sources.some((s) => s.pulling && ["pulling", "loading"].includes(s.pulling.state));
  useEffect(() => {                       // while a pull runs, look again every few seconds
    if (!busy) return;
    const t = setInterval(d.reload, 3000);
    return () => clearInterval(t);
  }, [busy]);
  const pull = async (names: string[] | null) => {
    setErr(null);
    try { await post("/api/estate/pull", { sources: names }); } catch (e) { setErr(e); }
    d.reload();
  };

  return (
    <>
      <h1>Estate</h1>
      <p className="lede compact">What each source says about the estate, and what needs you.</p>
      <ErrorNote error={err || d.error} />

      <h3 style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>Sources
        <button className="btn primary" disabled={busy} onClick={() => pull(null)}>Pull all</button></h3>
      <table className="small"><tbody>{sources.map((s) => {
        const waiting = s.adapter_state === "proposed" || (s.last && !s.last.ok);
        const k = `load:${s.source}:${s.load}`;
        const p = s.pulling;
        const running = !!p && ["pulling", "loading"].includes(p.state);
        return [
          <tr key={s.source}>
            <td><strong>{s.label}</strong></td>
            <td className="muted">{s.pull ? `pulled ${when(s.pull)}` : "nothing pulled yet"}</td>
            <td>{s.last ? `${s.last.ok ? "✓" : "✗"} ${plural(s.last.nodes, "thing")}, ${plural(s.last.edges, "link")}` : "not loaded"}</td>
            <td>{running ? <span className="muted">{p!.state === "pulling" ? "Pulling…" : "Loading…"}</span>
              : p?.state === "failed" ? <span className="warn" title={p.error || ""}>✗ failed: {p.error}</span>
              : waiting ? <span className="warn">● needs you</span> : <span className="muted">✓</span>}</td>
            <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
              {s.load && <button className="btn" onClick={() => toggle(k)}>{open === k ? "Hide" : "Last load"}</button>}{" "}
              <button className="btn" disabled={running} onClick={() => pull([s.source])}>Pull</button></td>
          </tr>,
          open === k && s.load && <tr key={k}><td colSpan={5}><LoadDetail source={s.source} stamp={s.load} /></td></tr>,
        ];
      })}</tbody></table>

      <h3>Needs you{needs.length ? ` (${needs.length})` : ""}</h3>
      {d.data && needs.length === 0 && <p className="muted">Nothing waiting.</p>}
      <table className="small"><tbody>{needs.map((n) => {
        const k = `adapter:${n.source}:${n.adapter}`;
        return [
          <tr key={k}>
            <td><span className="warn">●</span> <strong>{n.label}</strong>: {n.first ? "a first mapping to approve" : `its mapping changed${n.change ? `: ${n.change}` : ""}`}</td>
            <td style={{ textAlign: "right" }}><button className="btn primary" onClick={() => toggle(k)}>{open === k ? "Hide" : "See change"}</button></td>
          </tr>,
          open === k && <tr key={k + ":open"}><td colSpan={2}><AdapterDetail source={n.source} name={n.adapter} onDone={() => { setOpen(null); d.reload(); }} /></td></tr>,
        ];
      })}</tbody></table>
      <p className="muted small">Possible matches and conflicts between sources will come here once the sources are joined into one estate.</p>

      <h3>What changed</h3>
      {d.data && changes.length === 0 && <p className="muted">Nothing loaded yet.</p>}
      <table className="small"><tbody>{changes.map((c) => {
        const k = `load:${c.source}:${c.load}`;
        const what = c.new === null ? `first load: ${plural(c.nodes, "thing")}, ${plural(c.edges, "link")}`
          : `+${c.new} new · ${c.gone} gone · ${plural(c.nodes, "thing")} in all`;
        return [
          <tr key={k + ":c"}>
            <td className="muted">{when(c.load)}</td>
            <td>{c.label}</td>
            <td>{what}{c.new_adapter ? " · new mapping" : ""}{c.ok ? "" : " · ✗ not clean"}</td>
            <td style={{ textAlign: "right" }}><button className="btn" onClick={() => toggle(k + ":c")}>{open === k + ":c" ? "Hide" : "Details"}</button></td>
          </tr>,
          open === k + ":c" && <tr key={k + ":open"}><td colSpan={4}><LoadDetail source={c.source} stamp={c.load} /></td></tr>,
        ];
      })}</tbody></table>
    </>
  );
}

function LoadDetail({ source, stamp }: { source: string; stamp: string }) {
  const d = useData<Report>(`/api/estate/load/${source}/${stamp}`, [source, stamp]);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return <p className="muted">Loading…</p>;
  return <ReportView r={d.data} />;
}

function ReportView({ r }: { r: Report }) {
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

function AdapterDetail({ source, name, onDone }: { source: string; name: string; onDone: () => void }) {
  const d = useData<Adapter>(`/api/estate/adapter/${source}/${name}`, [source, name]);
  const [yaml, setYaml] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const decide = async (decision: string) => {
    setBusy(true); setErr(null);
    try { await post(`/api/estate/adapter/${source}/${name}/decide`, { decision }); onDone(); } catch (e) { setErr(e); }
    setBusy(false);
  };
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return <p className="muted">Loading…</p>;
  const a = d.data;
  return (
    <div style={{ padding: "4px 0 10px" }}>
      <ErrorNote error={err} />
      <p className="muted">Written by the AI {when(stampOf(a.adapter))}.</p>
      <h4>What it changed, and why</h4>
      <ul>{a.changes.map((c, i) => <li key={i}>{c}</li>)}</ul>
      <h4>What it does to the estate</h4>
      {a.report ? <ReportView r={a.report} /> : <p className="muted">Not run yet.</p>}
      <h4>What it learnt about the source</h4>
      <ul>{a.learnt.map((l, i) => <li key={i}>{l}</li>)}</ul>
      <p><a href="#" onClick={(e) => { e.preventDefault(); setYaml(!yaml); }}>{yaml ? "Hide the mapping" : "Show the mapping"}</a></p>
      {yaml && <pre className="rawtext" style={{ maxHeight: 400, overflow: "auto" }}>{a.text}</pre>}
      <p>
        <button className="btn primary" disabled={busy} onClick={() => decide("approved")}>Approve</button>{" "}
        <button className="btn" disabled={busy} onClick={() => decide("rejected")}>Reject</button>
      </p>
    </div>
  );
}
