import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, Report, ReportView, SOURCE, typeLabel, useData, when } from "../components";

// The Estate tab (#/estate): each source's state, what needs a person, and what changed with each load.
// Everything else runs by itself.

type Summary = { ok: boolean; why: string[]; adapter: string; pull: string; nodes: number; edges: number;
  by_type: Record<string, number>; new: number | null; gone: number | null };
type Source = { source: string; label: string; pull: string | null; adapter: string | null;
  adapter_state: string | null; load: string | null; last: Summary | null;
  pulling: { state: string; error: string | null } | null };
type Need = { kind: string; source: string; label: string; adapter: string; first: boolean; change: string | null;
  key: string; name: string; type: string; kindOf?: string; names: string[]; sources: string[]; reason: string;
  about: string; options: string[]; why: string; single?: boolean };
type BuildState = { state: string | null; stage: string | null; error: string | null;
  last: { build: string; things: number; links: number; matched: number; gaps?: Record<string, string[]> } | null };
type Change = Summary & { source: string; label: string; load: string; new_adapter: boolean };
type Data = { sources: Source[]; needs: Need[]; changes: Change[]; build: BuildState };
type Adapter = { label: string; adapter: string; text: string; changes: string[]; learnt: string[]; state: string;
  load: string | null; report: Report | null };

const stampOf = (name: string) => name.match(/\d{8}T\d{6}Z/)?.[0] || name;
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
// a pull or a build is running
const isBusy = (d: Data | null) => (d?.sources || []).some((s) => s.pulling && ["pulling", "loading"].includes(s.pulling.state))
  || d?.build.state === "running";

export default function EstateScreen() {
  const d = useData<Data>("/api/estate", [], (x) => isBusy(x) && 3000);   // while a pull runs, look again every few seconds
  const [open, setOpen] = useState<string | null>(null);   // "load:<source>:<stamp>" or "adapter:<source>:<name>"
  const toggle = (k: string) => setOpen(open === k ? null : k);
  const sources = d.data?.sources || [];
  const needs = d.data?.needs || [];
  const changes = d.data?.changes || [];
  const [err, setErr] = useState<unknown>(null);
  const busy = isBusy(d.data);
  const decide = async (body: { kind: string; key: string; value: string; about?: string }) => {
    setErr(null);
    try { await post("/api/estate/decide", body); } catch (e) { setErr(e); }
    d.reload();
  };
  const b = d.data?.build;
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

      <TrustCard onSaved={d.reload} />

      <h3>Needs you{needs.length ? ` (${needs.length})` : ""}</h3>
      {d.data && needs.length === 0 && <p className="muted">Nothing waiting.</p>}
      {(() => {
        // one card per thing: its unsure match and the disagreements to settle; each adapter version its own card
        const things: Record<string, Need[]> = {};
        needs.filter((n) => n.kind !== "adapter").forEach((n) => { (things[n.key] = things[n.key] || []).push(n); });
        return <>
          {Object.entries(things).map(([key, items]) => (
            <div key={key} className="nc-card">
              <div className="nc-head" onClick={() => { window.location.hash = `#/estate-graph?focus=${encodeURIComponent(key)}`; }}>
                <span className="nc-dot" /><span className="nc-name">{items[0].name}</span>
                <span className="nc-type">{typeLabel(items[0].type, items[0].kindOf)}</span>
                <span className="nc-count">{plural(items.length, "thing")} to settle</span><span className="nc-open">open in the graph ›</span>
              </div>
              {items.map((n) => n.kind === "match" ? (
                <div key="match" className="nc-body">
                  <div className="nc-q">Are these one thing?</div>
                  {n.names.map((x) => <div key={x} className="nc-row"><span className="nc-val">{x}</span></div>)}
                  <div className="nc-why">From {n.sources.map((x) => SOURCE[x] || x).join(", ")}. The AI is unsure: {n.reason}</div>
                  <div className="nc-row" style={{ marginTop: 6 }}>
                    <button className="nc-btn" onClick={() => decide({ kind: "match", key, value: "same" })}>Same thing</button>
                    <button className="nc-btn alt" onClick={() => decide({ kind: "match", key, value: "different" })}>Different things</button></div>
                </div>) : (
                <div key={n.about} className="nc-body">
                  <div className="nc-q">{n.about}</div>
                  {n.options.map((o) => <div key={o} className="nc-row"><span className="nc-val">{o}</span>
                    <button className="nc-btn" onClick={() => decide({ kind: "ask", key, about: n.about, value: o })}>Use</button></div>)}
                  {!n.single && <div className="nc-row"><span className="nc-val" /><button className="nc-btn alt" onClick={() => decide({ kind: "ask", key, about: n.about, value: "both" })}>Both stand</button></div>}
                  {n.why && <div className="nc-why">{n.why}</div>}
                </div>))}
            </div>))}
          {needs.filter((n) => n.kind === "adapter").map((n) => {
            const k = `adapter:${n.source}:${n.adapter}`;
            return (
              <div key={k} className="nc-card">
                <div className="nc-head" onClick={() => toggle(k)}>
                  <span className="nc-dot" /><span className="nc-name">{n.label}</span>
                  <span className="nc-type">{n.first ? "a first mapping to approve" : `its mapping changed${n.change ? `: ${n.change}` : ""}`}</span>
                  <span className="nc-open">{open === k ? "hide" : "see change ›"}</span>
                </div>
                {open === k && <div className="nc-body"><AdapterDetail source={n.source} name={n.adapter} onDone={() => { setOpen(null); d.reload(); }} /></div>}
              </div>);
          })}
        </>;
      })()}
      <p className="muted small">
        {b?.state === "running" ? `Building the estate${b.stage ? ` (${b.stage})` : ""}…`
          : b?.state === "failed" ? <span className="warn">The last estate build failed: {b.error}</span>
          : b?.last ? <>Estate built {when(b.last.build)}: {b.last.things} things, {b.last.links} links, {b.last.matched} matched across sources. <a href="#/estate-graph">See the graph</a></>
          : "The estate hasn't been built yet."}</p>
      {b?.last?.gaps && Object.keys(b.last.gaps).length > 0 && <>
        <h3>Gaps in the sources</h3>
        <p className="muted small">What no source gives, for any thing of its kind.</p>
        <table className="small"><tbody>
          {Object.entries(b.last.gaps).map(([k, fs]) => <tr key={k}><td>{k}</td><td>{fs.map((f) => f.replace(/_/g, " ")).join(", ")}</td></tr>)}
        </tbody></table>
      </>}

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

// Which source is trusted for each kind of fact, then the fallbacks: the trusted source's value is what the estate
// shows. Saving keeps the new table as its own file and rebuilds the estate.
type TrustRow = { fact: string; label: string; sources: string[] };

function TrustCard({ onSaved }: { onSaved: () => void }) {
  const t = useData<{ table: TrustRow[]; sources: Record<string, string> }>("/api/estate/trust");
  const [rows, setRows] = useState<TrustRow[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (t.data) setRows(t.data.table); }, [t.data]);
  if (!t.data || !rows) return null;
  const labels = t.data.sources;
  const changed = JSON.stringify(rows) !== JSON.stringify(t.data.table);
  const edit = (i: number, sources: string[]) => setRows(rows.map((r, j) => (j === i ? { ...r, sources } : r)));
  const move = (i: number, k: number, by: number) => {
    const s = [...rows[i].sources];
    [s[k], s[k + by]] = [s[k + by], s[k]];
    edit(i, s);
  };
  const save = async () => {
    setBusy(true); setErr(null);
    try { await post("/api/estate/trust", { table: rows }); t.reload(); onSaved(); } catch (e) { setErr(e); }
    setBusy(false);
  };
  return (
    <div className="nc-card" style={{ marginTop: 18 }}>
      <div className="nc-head" style={{ cursor: "default" }}>
        <span className="nc-name">Which source to trust</span>
        <span className="nc-type">the first is shown; the others fill its gaps, in order</span>
        {changed && <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
          <button className="nc-btn alt" disabled={busy} onClick={() => setRows(t.data!.table)}>Undo</button>
          <button className="nc-btn" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save and rebuild"}</button></span>}
      </div>
      <div className="nc-body">
        <ErrorNote error={err} />
        {rows.map((r, i) => {
          const unused = Object.keys(labels).filter((s) => !r.sources.includes(s));
          return (
            <div key={r.fact} className="nc-row" style={{ padding: "4px 0" }}>
              <span style={{ minWidth: 300, color: "#1e293b" }}>{r.label}</span>
              <span style={{ display: "flex", gap: 4, flexWrap: "wrap", flex: 1, alignItems: "center" }}>
                {r.sources.map((s, k) => (
                  <span key={s} className={`tr-chip${k === 0 ? " first" : ""}`}>
                    {k > 0 && <button onClick={() => move(i, k, -1)} title="Trust it more">‹</button>}
                    {labels[s] || s}
                    {k < r.sources.length - 1 && <button onClick={() => move(i, k, 1)} title="Trust it less">›</button>}
                    <button onClick={() => edit(i, r.sources.filter((x) => x !== s))} title="Don't use it for this">×</button>
                  </span>))}
                {!r.sources.length && <span className="muted small">none</span>}
                {unused.length > 0 && <select className="tr-add" value="" onChange={(e) => e.target.value && edit(i, [...r.sources, e.target.value])}>
                  <option value="">+ add</option>{unused.map((s) => <option key={s} value={s}>{labels[s]}</option>)}</select>}
              </span>
            </div>);
        })}
      </div>
    </div>
  );
}
