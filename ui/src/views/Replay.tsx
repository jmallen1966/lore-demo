// One incident's replay as the model wrote it and a reviewer decides it: the title and summary, the numbered
// timeline with each row's kind, what the records leave still open, every name the records use, and the manifest
// of the records it was written from. Proposed until approved or rejected in the panel: Approve and Reject sit in
// the canvas header beside Clear while the replay is proposed, so the decision is at hand wherever the page is
// scrolled and whichever of the incident's tabs is open (the incident view renders the same pair on its other
// tabs); Write again stays on the status line. Everything is untrusted text, shown as is.
import { useContext, useState } from "react";
import { createPortal } from "react-dom";
import { ViewRef } from "../api";
import { CanvasTools } from "../slot";

type Step = { step: string; time: string; kind: string; what: string };
type Reference = { type: string; name: string; id: string; steps: string };
type Manifest = { source: string; key: string; version_id: string; sha256: string; size: number; read_at: string };
export type ReplayData = { replay_id: string; number: string; status: string; created: string; created_by: string; model: string;
  prompt_sha256: string; manifest: Manifest[]; title: string; summary: string; timeline: Step[]; still_open: string[];
  referenced: Reference[]; decided_by: string; decided_at: string };

const stamp = (s: string) => (s ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)} ${s.slice(9, 11)}:${s.slice(11, 13)}` : "");
const depth = (step: string) => Math.min(step.split(".").length - 1, 3);

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type OnView = (view: ViewRef, said: string) => void;

/** Approve and Reject for a proposed replay, in the canvas header when there is one, else in place; an error
 *  from the decision shows where the pair is. */
export function ReplayDecision({ number, status, act, onView }: { number: string; status: string; act?: Act; onView?: OnView }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const slot = useContext(CanvasTools);
  if (!act || (status !== "proposed" && !(status === "approved" && onView))) return null;
  const decide = async (op: string, verb: string) => {
    setBusy(true); setError(null);
    try { await act(op, { number }, `I ${verb} the replay of ${number} in the panel.`); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  // an approved replay is loaded onto the graph line by line (2026-12-18): the load is started once and opened
  // after that, since starting it again would throw the lines already decided away
  const start = async () => {
    setBusy(true); setError(null);
    try {
      try { await act("incident_get_load", { number }); }
      catch { await act("incident_create_load", { number }, `I started loading the replay of ${number} onto the graph in the panel.`); }
      onView?.({ kind: "load", operation: "incident_get_load", arguments: { number } }, `I opened the load of ${number} on the canvas.`);
    } catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const pair = status === "proposed" ? (
    <span className="action replay-decision">
      <button type="button" disabled={busy} onClick={() => decide("incident_approve_replay", "approved")}>Approve</button>
      <button type="button" className="quiet" disabled={busy} onClick={() => decide("incident_reject_replay", "rejected")}>Reject</button>
      {error && <span className="error">{error}</span>}
    </span>
  ) : (
    <span className="action replay-decision">
      <button type="button" disabled={busy} onClick={start} title="Walk the replay onto the graph line by line with the replay assistant">Load onto the graph</button>
      {error && <span className="error">{error}</span>}
    </span>
  );
  return slot ? createPortal(pair, slot) : pair;
}

export function Replay({ data, act, again, decision = true, onView }: { data: ReplayData; act?: Act; again?: () => void; decision?: boolean; onView?: OnView }) {
  return (
    <div className="replay">
      {decision && <ReplayDecision number={data.number} status={data.status} act={act} onView={onView} />}
      <div className="incident-head">{data.title}</div>
      <div className="card-why replay-status">
        <span className={`incident-tag tag-${data.status}`}>{data.status}</span>
        {" "}written {stamp(data.created)} by {data.model} for {data.created_by}
        {data.decided_by && ` · ${data.status} by ${data.decided_by} ${stamp(data.decided_at)}`}
        {again && <span className="replay-actions"><button type="button" className="clear" onClick={again} title="A new replay from the records; this one stays in the history">Write again</button></span>}
      </div>
      {data.summary.split("\n").filter((p) => p.trim()).map((p, i) => <p key={i} className="plain">{p}</p>)}
      <h4 className="card-slot">Timeline · {data.timeline.length}</h4>
      <table className="grid replay-steps">
        <thead><tr><th>Step</th><th>Time</th><th>Kind</th><th>What happened</th></tr></thead>
        <tbody>
          {data.timeline.map((s) => (
            <tr key={s.step} className={`depth-${depth(s.step)}`}>
              <td className="nowrap">{s.step}</td>
              <td className="nowrap muted">{s.time}</td>
              <td><span className={`incident-tag tag-${s.kind.toLowerCase()}`}>{s.kind}</span></td>
              <td className="plain">{s.what}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h4 className="card-slot">Still open</h4>
      {data.still_open.length === 0 ? <p className="card-why">Nothing.</p>
        : <ul className="plain">{data.still_open.map((s, i) => <li key={i}>{s}</li>)}</ul>}
      <details className="card-section">
        <summary className="card-slot">Referenced · {data.referenced.length}</summary>
        <table className="grid narrow">
          <thead><tr><th>Type</th><th>Name</th><th>Id</th><th>Steps</th></tr></thead>
          <tbody>{data.referenced.map((r, i) => <tr key={i}><td>{r.type}</td><td className="plain">{r.name}</td><td className="plain muted">{r.id}</td><td className="nowrap">{r.steps}</td></tr>)}</tbody>
        </table>
      </details>
      <details className="card-section">
        <summary className="card-slot">Written from · {data.manifest.length} records</summary>
        <table className="grid narrow">
          <thead><tr><th>Source</th><th>Key</th><th>Version</th><th>Hash</th><th>Size</th><th>Read</th></tr></thead>
          <tbody>{data.manifest.map((m) => <tr key={m.key}><td>{m.source}</td><td className="plain">{m.key}</td><td className="muted">{m.version_id || "—"}</td><td className="muted">{m.sha256.slice(0, 12)}</td><td className="nowrap">{m.size}</td><td className="nowrap muted">{m.read_at.replace("T", " ").slice(0, 16)}</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}
