import { useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The Capture tab (#/capture): incidents waiting to become runbooks, each with Build runbook (its graph made into a new
// runbook in the graph), and the runbooks built.

type Data = { queue: { number: string; trigger: string | null }[];
  runbooks: { id: string; label: string; health: { incidents: number } }[] };

export default function CaptureScreen() {
  const d = useData<Data>("/api/merge");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);

  const build = async (n: string) => {
    setErr(null); setBusy(n);
    try { await post(`/api/merge/incident/${n}/into`, { runbook: null }); } catch (e) { setErr(e); }
    setBusy(null); d.reload();
  };
  const queue = d.data?.queue || [];
  const books = d.data?.runbooks || [];
  return (
    <>
      <h1>Capture</h1>
      <p className="lede compact">Incidents waiting to become runbooks.</p>
      <ErrorNote error={err || d.error} />

      <h3>Waiting</h3>
      {d.data && queue.length === 0 ? <p className="muted">Nothing waiting.</p> :
        <table className="small"><tbody>{queue.map((q) => (
          <tr key={q.number}>
            <td>{q.number} · {q.trigger}</td>
            <td style={{ textAlign: "right" }}>
              <button className="btn primary" disabled={!!busy} onClick={() => build(q.number)}>
                {busy === q.number ? "Building…" : "Build runbook"}</button></td>
          </tr>))}</tbody></table>}

      <h3>Runbooks</h3>
      {d.data && books.length === 0 ? <p className="muted">None yet.</p> :
        <table className="small"><tbody>{books.map((b) => (
          <tr key={b.id}>
            <td><a href={`#/lake?prefix=${encodeURIComponent(`runbooks/${b.id}/`)}&key=${encodeURIComponent(`runbooks/${b.id}/runbook.json`)}`}>{b.label}</a>
              {" "}· {b.health.incidents} incident{b.health.incidents === 1 ? "" : "s"}</td>
          </tr>))}</tbody></table>}
    </>
  );
}
