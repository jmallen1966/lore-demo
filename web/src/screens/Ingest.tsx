import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The ingest panel (DESIGN.md, "Ingest"): one button per stage, and the tickets with the zone each is in.

type Source = { id: string; label: string; from: string; to: string; tickets: number };
type Ticket = { number: string; zones: string[]; opened_at?: string; short_description?: string; cmdb_ci?: string;
  priority?: string; state?: string; landing_key?: string; statement?: string };
type Stage = { id: string; label: string; built: boolean };
type Job = { running: boolean; stage: string | null; done: number; total: number; error: string | null;
  result: { vectorized: string[]; unchanged: string[]; failed: string[] } | null };
type Data = { sources: Source[]; tickets: Ticket[]; stages: Stage[]; job: Job;
  models: { trigger: string; embed: string } };
type PullResult = { source: string; from: string; up_to: string; new: string[]; updated: string[]; unchanged: string[] };

const ZONES = ["landing", "vector"];

export default function IngestScreen() {
  const d = useData<Data>("/api/ingest");
  const [source, setSource] = useState("servicenow");
  const [from, setFrom] = useState("");
  const [upTo, setUpTo] = useState(new Date().toISOString().slice(0, 10));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [last, setLast] = useState<PullResult | null>(null);
  const src = d.data?.sources.find((s) => s.id === source);
  useEffect(() => { if (src && !from) setFrom(src.from); }, [src, from]);
  const job = d.data?.job;
  useEffect(() => {
    if (!job?.running) return;
    const t = setInterval(() => d.reload(), 1500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.running]);
  const vectorize = async () => {
    setErr(null);
    try { await post("/api/ingest/vectorize"); d.reload(); } catch (e) { setErr(e); }
  };


  const pull = async () => {
    setErr(null); setBusy(true);
    try {
      setLast(await post<PullResult>("/api/ingest/pull", { source, opened_from: from, up_to: upTo }));
      d.reload();
    } catch (e) { setErr(e); }
    setBusy(false);
  };

  const clear = async (zone: string) => {
    if (!confirm(`Clear the ${zone} zone? This deletes every ticket in it so the stage can be replayed. The source is not touched.`)) return;
    setErr(null);
    try { await post("/api/ingest/clear", { zone }); setLast(null); d.reload(); } catch (e) { setErr(e); }
  };

  const tickets = d.data?.tickets || [];
  const inZone = (z: string) => tickets.filter((t) => t.zones.includes(z)).length;

  return (
    <>
      <h1>Ingest</h1>
      <p className="lede">From raw tickets to incident types: pull them in, fingerprint how each one started, and let
        incidents that began the same way find each other.</p>
      <ErrorNote error={d.error || err} />

      <div className="stages">
        <div className="stage on">
          <div className="sh"><span className="step">1</span> Pull</div>
          <div className="controls">
            <label>Source</label>
            <select value={source} onChange={(e) => { setSource(e.target.value); setFrom(""); }}>
              {(d.data?.sources || []).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
            </select>
            <label>Opened from</label><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
            <label>up to</label><input type="date" value={upTo} onChange={(e) => setUpTo(e.target.value)} />
            <button className="btn primary" disabled={busy || !from || !upTo} onClick={pull}>{busy ? "Pulling…" : "Pull"}</button>
            <button className="btn" disabled={busy || !!job?.running || inZone("landing") === 0} onClick={() => clear("landing")}>Clear landing</button>
          </div>
          <div className="muted">Brings across tickets in the range that are new or updated since they were landed.</div>
          {last && <div className="notice">Tickets opened {last.from} to {last.up_to}: {last.new.length} new,
            {" "}{last.updated.length} updated{last.updated.length ? ` (${last.updated.join(", ")})` : ""}, {last.unchanged.length} unchanged.</div>}
        </div>
        <div className="stage on">
          <div className="sh"><span className="step">2</span> Vectorize</div>
          <div className="controls">
            <button className="btn primary" disabled={!!job?.running || inZone("landing") === 0} onClick={vectorize}>
              {job?.running ? `Vectorizing… ${job.done} of ${job.total}` : "Vectorize"}</button>
            <button className="btn" disabled={!!job?.running || inZone("vector") === 0} onClick={() => clear("vector")}>Clear vector</button>
            <span className="muted">Each ticket in landing gets a trigger statement ({d.data?.models.trigger}) from its opening fields
              only, then its vector ({d.data?.models.embed}), and moves to the vector zone. Tickets already vectorized are skipped.</span>
          </div>
          {job?.result && !job.running && <div className="notice">Vectorized {job.result.vectorized.length}, unchanged {job.result.unchanged.length}
            {job.result.failed.length > 0 && <>, failed {job.result.failed.length}: {job.result.failed.join("; ")}</>}.</div>}
          {job?.error && <div className="notice error">{job.error}</div>}
        </div>
        {(d.data?.stages || []).filter((s) => s.id !== "pull" && s.id !== "vectorize").map((s, i) => (
          <div key={s.id} className={`stage ${s.built ? "on" : "off"}`}>
            <div className="sh"><span className="step">{i + 3}</span> {s.label}</div>
            <button className="btn" disabled={!s.built}>{s.label}</button>
            {!s.built && <span className="muted"> not built yet</span>}
          </div>
        ))}
      </div>

      <h3>Tickets</h3>
      <div className="muted">{tickets.length} tickets · {ZONES.map((z) => `${inZone(z)} in ${z}`).join(" · ")}</div>
      {tickets.length === 0 ? <p className="muted">Nothing ingested yet. Choose a date range and press Pull.</p> : (
        <table className="small">
          <thead><tr><th>Ticket</th><th>Opened</th><th>Short description</th><th>CI</th><th>Priority</th><th>State</th><th>Zone</th><th>Trigger statement</th></tr></thead>
          <tbody>{tickets.map((t) => (
            <tr key={t.number}>
              <td><a href={`#/lake?prefix=${encodeURIComponent("servicenow/landing/")}&key=${encodeURIComponent(t.landing_key || "")}`}
                title="Open in the Machine Data Lake">{t.number}</a></td>
              <td>{t.opened_at?.slice(0, 16).replace("T", " ")}</td>
              <td>{t.short_description}</td><td><code>{t.cmdb_ci}</code></td><td>{t.priority}</td><td>{t.state}</td>
              <td>{ZONES.map((z) => <span key={z} className={`zone ${t.zones.includes(z) ? "in" : ""}`}>{z}</span>)}</td>
              <td className="stmt">{t.statement || <span className="muted">–</span>}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}
