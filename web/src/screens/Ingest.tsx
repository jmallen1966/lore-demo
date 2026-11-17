import { useEffect, useState } from "react";
import { get, post } from "../api";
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
type PullResult = { source: string; from: string; new: string[]; updated: string[]; unchanged: string[]; not_selected: string[] };
type Found = { number: string; opened_at: string; short_description: string; cmdb_ci: string; priority: string;
  status: "new" | "updated" | "unchanged" };

const ZONES = ["landing", "vector"];

export default function IngestScreen() {
  const d = useData<Data>("/api/ingest");
  const [source, setSource] = useState("servicenow");
  const [from, setFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [last, setLast] = useState<PullResult | null>(null);
  const [found, setFound] = useState<Found[] | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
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


  const findTickets = async () => {
    setErr(null); setBusy(true); setLast(null);
    try {
      const r = await get<{ tickets: Found[] }>(`/api/ingest/find?source=${source}&opened_from=${from}`);
      setFound(r.tickets);
      setPicked(new Set(r.tickets.filter((t) => t.status !== "unchanged").map((t) => t.number)));
    } catch (e) { setErr(e); }
    setBusy(false);
  };
  const toggle = (n: string) => setPicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const selectable = (found || []).filter((t) => t.status !== "unchanged");
  const pull = async () => {
    setErr(null); setBusy(true);
    try {
      setLast(await post<PullResult>("/api/ingest/pull", { source, opened_from: from, numbers: [...picked] }));
      setFound(null);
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
            <select value={source} onChange={(e) => { setSource(e.target.value); setFrom(""); setFound(null); }}>
              {(d.data?.sources || []).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
            </select>
            <label>Opened from</label><input type="date" value={from} onChange={(e) => { setFrom(e.target.value); setFound(null); }} />
            <button className="btn primary" disabled={busy || !from} onClick={findTickets}>{busy && !found ? "Finding…" : "Find tickets"}</button>
            <button className="btn" disabled={busy || !!job?.running || inZone("landing") === 0} onClick={() => clear("landing")}>Clear landing</button>
          </div>
          <div className="muted">Finds the tickets opened since that date that are new or updated since they were landed; choose which to pull.</div>
          {found && <div className="found">
            <div className="controls">
              <span className="muted">{found.length} tickets: {found.filter((t) => t.status === "new").length} new,
                {" "}{found.filter((t) => t.status === "updated").length} updated, {found.filter((t) => t.status === "unchanged").length} unchanged</span>
              <button className="btn small" disabled={!selectable.length} onClick={() => setPicked(new Set(selectable.map((t) => t.number)))}>Select all</button>
              <button className="btn small" disabled={!picked.size} onClick={() => setPicked(new Set())}>Deselect all</button>
              <button className="btn primary" disabled={busy || !picked.size} onClick={pull}>{busy ? "Pulling…" : `Pull selected (${picked.size})`}</button>
            </div>
            <table className="small"><thead><tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th><th>CI</th><th>Priority</th><th>Status</th></tr></thead>
              <tbody>{found.map((t) => (
                <tr key={t.number} className={t.status === "unchanged" ? "dim" : ""}>
                  <td>{t.status !== "unchanged" && <input type="checkbox" checked={picked.has(t.number)} onChange={() => toggle(t.number)} />}</td>
                  <td>{t.number}</td><td>{t.opened_at.slice(0, 16).replace("T", " ")}</td><td>{t.short_description}</td>
                  <td><code>{t.cmdb_ci}</code></td><td>{t.priority}</td><td><span className={`fstat ${t.status}`}>{t.status}</span></td>
                </tr>))}</tbody></table>
          </div>}
          {last && <div className="notice">Pulled {last.new.length + last.updated.length}: {last.new.length} new,
            {" "}{last.updated.length} updated{last.updated.length ? ` (${last.updated.join(", ")})` : ""}. Not selected {last.not_selected.length};
            {" "}unchanged {last.unchanged.length}.</div>}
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
