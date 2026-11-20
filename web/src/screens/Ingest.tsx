import { Fragment, useEffect, useState } from "react";
import { get, post } from "../api";
import { ErrorNote, Started, useData } from "../components";
import { STEPS } from "./HowItWorks";
import { Readable } from "./Md";

// The ingest panel (DESIGN.md, "Ingest"): find tickets, pull and fingerprint the selected ones in one step, and the
// batch just pulled with its trigger statements.

type Source = { id: string; label: string; from: string; to: string; tickets: number };
type Ticket = { number: string; opened_at?: string; short_description?: string; cmdb_ci?: string; priority?: string;
  state?: string; statement?: string | null; key: string; folder: string; holds: string[]; missing: string[]; summarized?: boolean;
  problem?: string | null; fired?: string | null };
type Stage = { id: string; label: string; built: boolean };
type PullResult = { from: string; new: string[]; updated: string[]; unchanged: string[]; not_selected: string[];
  failed: string[]; unlinked: string[]; unindexed: string[]; unsummarized?: string[] };
type Job = { running: boolean; stage?: string | null; done: number; total: number; error: string | null; result: PullResult | null };
type Data = { sources: Source[]; batch: { pulled_at: string | null; from: string | null; numbers: string[] };
  tickets: Ticket[]; stages: Stage[]; job: Job };
const LABEL: Record<string, string> = { ticket: "ticket", itsi: "episode", pagerduty: "page", slack: "channel" };
type Found = { number: string; opened_at: string; short_description: string; status: "new" | "updated" | "unchanged" };

export default function IngestScreen() {
  const d = useData<Data>("/api/ingest");
  const [source, setSource] = useState("servicenow");
  const [from, setFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [found, setFound] = useState<Found[] | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [owned, setOwned] = useState<{ number: string; opened_at: string; short_description: string }[] | null>(null);
  const [doomed, setDoomed] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState<{ number: string; text: string | null } | null>(null);   // the summary shown in place
  const read = async (n: string) => {
    if (open?.number === n) { setOpen(null); return; }
    setOpen({ number: n, text: null });
    try {
      const r = await get<{ summary: string }>(`/api/summarize/incident/${n}`);   // summary.md: narrative, then table
      setOpen({ number: n, text: r.summary });
    } catch (e) { setErr(e); setOpen(null); }
  };
  const src = d.data?.sources.find((s) => s.id === source);
  const job = d.data?.job;
  useEffect(() => { if (src && !from) setFrom(src.from); }, [src, from]);
  useEffect(() => {
    if (!job?.running) return;
    const t = setInterval(() => d.reload(), 1500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.running]);

  const findTickets = async () => {
    setErr(null); setBusy(true);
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
    setErr(null);
    try {
      await post("/api/ingest/pull", { source, opened_from: from, numbers: [...picked] });
      setFound(null);
      d.reload();
    } catch (e) { setErr(e); }
  };
  const openRemove = async () => {
    setErr(null);
    try { const r = await get<{ incidents: NonNullable<typeof owned> }>("/api/ingest/incidents"); setOwned(r.incidents); setDoomed(new Set()); }
    catch (e) { setErr(e); }
  };
  const toggleDoomed = (n: string) => setDoomed((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const removeSelected = async () => {
    if (!confirm(`Remove ${doomed.size} incident${doomed.size === 1 ? "" : "s"} and all their records? The source is not touched, so they can be pulled again.`)) return;
    setErr(null);
    try { await post("/api/ingest/remove", { numbers: [...doomed] }); await openRemove(); d.reload(); } catch (e) { setErr(e); }
  };

  const clearBatch = async () => {
    setErr(null);
    try { await post("/api/ingest/batch/clear", {}); d.reload(); } catch (e) { setErr(e); }
  };

  const tickets = d.data?.tickets || [];
  const res = job?.result;

  return (
    <>
      <h1>Replay</h1>
      <p className="lede compact">{STEPS[0].line}</p>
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
            <button className="btn primary" disabled={busy || !from || !!job?.running} onClick={findTickets}>{busy ? "Finding…" : "Find tickets"}</button>
            <button className="btn" disabled={!!job?.running} onClick={() => (owned ? setOwned(null) : openRemove())}>
              {owned ? "Close remove" : "Remove incidents"}</button>
          </div>
          {owned && <div className="found">
            <div className="controls">
              <span className="muted">{owned.length} ingested incidents</span>
              <button className="btn small" disabled={!owned.length} onClick={() => setDoomed(new Set(owned.map((t) => t.number)))}>Select all</button>
              <button className="btn small" disabled={!doomed.size} onClick={() => setDoomed(new Set())}>Deselect all</button>
              <button className="btn danger" disabled={!!job?.running || !doomed.size} onClick={removeSelected}>Remove selected ({doomed.size})</button>
            </div>
            {owned.length === 0 ? <div className="muted">Nothing ingested.</div> :
              <table className="small"><thead><tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th></tr></thead>
                <tbody>{owned.map((t) => (
                  <tr key={t.number}>
                    <td><input type="checkbox" checked={doomed.has(t.number)} onChange={() => toggleDoomed(t.number)} /></td>
                    <td>{t.number}</td><td>{t.opened_at?.slice(0, 16).replace("T", " ")}</td><td>{t.short_description}</td>
                  </tr>))}</tbody></table>}
          </div>}
          {found && <div className="found">
            <div className="controls">
              <span className="muted">{found.length} tickets: {found.filter((t) => t.status === "new").length} new,
                {" "}{found.filter((t) => t.status === "updated").length} updated, {found.filter((t) => t.status === "unchanged").length} unchanged</span>
              <button className="btn small" disabled={!selectable.length} onClick={() => setPicked(new Set(selectable.map((t) => t.number)))}>Select all</button>
              <button className="btn small" disabled={!picked.size} onClick={() => setPicked(new Set())}>Deselect all</button>
              <button className="btn primary" disabled={!!job?.running || !picked.size} onClick={pull}>Pull selected ({picked.size})</button>
            </div>
            <table className="small"><thead><tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th><th>Status</th></tr></thead>
              <tbody>{found.map((t) => (
                <tr key={t.number} className={t.status === "unchanged" ? "dim" : ""}>
                  <td>{t.status !== "unchanged" && <input type="checkbox" checked={picked.has(t.number)} onChange={() => toggle(t.number)} />}</td>
                  <td>{t.number}</td><td>{t.opened_at.slice(0, 16).replace("T", " ")}</td><td>{t.short_description}</td>
                  <td><span className={`fstat ${t.status}`}>{t.status}</span></td>
                </tr>))}</tbody></table>
          </div>}
          {job?.running && <div className="notice">{job.stage === "summarizing" ? "Summarizing" : "Pulling"}… {job.done} of {job.total}</div>}
          {res && !job?.running && <div className="notice">Pulled {res.new.length + res.updated.length}: {res.new.length} new,
            {" "}{res.updated.length} updated. Not selected {res.not_selected.length}; unchanged {res.unchanged.length}.
            {res.failed.length > 0 && <> No fingerprint for {res.failed.length} (retried on the next pull): {res.failed.join("; ")}</>}
            {res.unlinked.length > 0 && <> Links not followed: {res.unlinked.join("; ")}</>}
            {res.unindexed.length > 0 && <> Not in the graph index yet (caught up on the next pull): {res.unindexed.join("; ")}</>}
            {(res.unsummarized?.length ?? 0) > 0 && <> Not summarized (retried on the next pull): {res.unsummarized!.join("; ")}</>}</div>}
          {job?.error && <div className="notice error">{job.error}</div>}
        </div>
      </div>

      {tickets.length > 0 && !job?.running && <>
        <div className="controls">
          <h3 style={{ margin: 0 }}>This batch</h3>
          <button className="btn small" onClick={clearBatch}
            title="Forget this batch; the incidents stay in the Machine Data Lake">Clear</button>
        </div>
        {d.data?.batch.pulled_at && <div className="muted">{tickets.length} tickets pulled {d.data.batch.pulled_at.slice(0, 16).replace("T", " ")}
          {" "}(opened since {d.data.batch.from}) · everything ingested is in the{" "}
          <a href="#/lake?prefix=incidents%2F">Machine Data Lake</a></div>}
        <table className="small">
          <thead><tr><th>Ticket</th><th>Opened</th><th>Short description</th><th>CI</th><th>Priority</th><th>State</th><th>Holds</th><th>How it started</th><th>Summary</th></tr></thead>
          <tbody>{tickets.map((t) => (
            <Fragment key={t.number}><tr>
              <td><a href={`#/lake?prefix=${encodeURIComponent(t.folder)}&key=${encodeURIComponent(t.key)}`}
                title="Open in the Machine Data Lake">{t.number}</a></td>
              <td>{t.opened_at?.slice(0, 16).replace("T", " ")}</td>
              <td>{t.short_description}</td><td><code>{t.cmdb_ci}</code></td><td>{t.priority}</td><td>{t.state}</td>
              <td className="holds">{t.holds.map((h) => <span key={h} className="zone in">{LABEL[h] || h}</span>)}
                {t.missing.map((h) => <span key={h} className="zone miss" title="link could not be followed">{LABEL[h] || h}</span>)}</td>
              <td className="stmt" title={t.statement || undefined}>{t.statement ? <Started inc={t} /> : <span className="warn">no fingerprint</span>}</td>
              <td>{t.summarized
                ? <button className="btn small" onClick={() => read(t.number)}>{open?.number === t.number ? "Hide" : "Read"}</button>
                : <span className="warn">not summarized</span>}</td>
            </tr>
            {open?.number === t.number && <tr><td colSpan={9}>
              {open.text === null ? <span className="muted">Loading…</span> : <Readable text={open.text} />}</td></tr>}
            </Fragment>
          ))}</tbody>
        </table>
      </>}
    </>
  );
}
