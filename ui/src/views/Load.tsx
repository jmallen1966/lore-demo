// The load of one approved replay onto the graph, line by line (2026-12-18): one row per thing in the replay, with
// what the replay-load assistant proposes it becomes and the person's decision. The person accepts or skips a row
// here and asks for a change in the chat, where the assistant proposes it again; nothing is on the graph until the
// load is approved, which a later slice brings.
import { useContext, useState } from "react";
import { createPortal } from "react-dom";
import { CanvasTools } from "../slot";

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

export type LoadPart = { part: string; type: string; kind: string; name: string; entity_id: string; key: string; fields: Record<string, string>;
  relationship: string; from_line: string; to_line: string; when: string; confirms: string; text: string };
export type LoadLine = { line_id: string; source: string; text: string; step: string; time: string; kind: string; ref_id: string; steps: string;
  proposal: { parts: LoadPart[]; reason: string; proposed_by: string; proposed_at: string } | null;
  decision: { status: string; parts: LoadPart[]; decided_by: string; decided_at: string } | null };
export type LoadData = { load_id: string; number: string; replay_id: string; status: string; created: string; created_by: string;
  lines: LoadLine[]; decided: number; proposed: number; decided_by: string; decided_at: string; written: Record<string, number> };

const stamp = (s: string) => (s ? `${s.slice(4, 6)}-${s.slice(6, 8)} ${s.slice(9, 11)}:${s.slice(11, 13)}` : "");

/** One part in a line: what it puts on the graph. */
function part(p: LoadPart, line: string): string {
  // an extra node the line adds for a link's end, named by its key, after the line's own entity
  if (p.part === "entity") return `${p.key ? `${p.key} = ` : ""}${p.type}${p.kind ? `/${p.kind}` : ""} ${p.entity_id ? `${p.name} (on the graph)` : `new: ${p.name}`}`;
  if (p.part === "link") return `${p.relationship} ${p.from_line || line} → ${p.to_line}${p.when ? ` when ${p.when}` : ""}${p.confirms ? ` confirms ${p.confirms}` : ""}`;
  return `lesson: ${p.text}`;
}

/** The edges other rows point at this one (2026-12-18): a link is proposed on the later of its two lines, so a node and
 *  all its edges read together whichever row carried them. Each is "RELATIONSHIP from <line>" or "to <line>". */
function pointedAt(lines: LoadLine[], line_id: string): string[] {
  const out: string[] = [];
  for (const other of lines) {
    if (other.line_id === line_id) continue;
    const parts = other.decision ? other.decision.parts : other.proposal?.parts ?? [];
    for (const p of parts) {
      if (p.part === "link") {
        const from = p.from_line || other.line_id;
        if (p.to_line === line_id) out.push(`${p.relationship} from ${from === other.line_id ? `line ${other.line_id}` : from}`);
        else if (from === line_id) out.push(`${p.relationship} to ${p.to_line}`);
      } else if (p.part === "lesson" && (p.to_line || other.line_id) === line_id) {
        out.push(`lesson from line ${other.line_id}`);
      }
    }
  }
  return out;
}

function Row({ ln, act, number, data_status, lines }: { ln: LoadLine; act?: Act; number: string; data_status: string; lines: LoadLine[] }) {
  const parts = ln.decision ? ln.decision.parts : ln.proposal?.parts ?? null;
  const incoming = pointedAt(lines, ln.line_id);
  const decide = (decision: string) =>
    act?.("incident_update_load_line", { number, line_id: ln.line_id, decision }, `I ${decision} line ${ln.line_id} of the load of ${number} in the panel.`);
  return (
    <tr className={ln.decision ? `decided ${ln.decision.status}` : ""}>
      <td className="muted small">{ln.source === "step" ? `${ln.step} · ${ln.kind}` : ln.source === "referenced" ? `${ln.kind}` : ln.source}</td>
      <td>{ln.text}{ln.time && <span className="muted small"> · {ln.time}</span>}{ln.ref_id && ln.ref_id !== "—" && <span className="muted small"> · {ln.ref_id}</span>}</td>
      <td>
        {parts === null ? <span className="muted">not yet proposed</span>
          : parts.length === 0 ? <span className="muted">nothing on the graph</span>
          : parts.map((p, i) => <div key={i}>{part(p, ln.line_id)}</div>)}
        {incoming.map((e, i) => <div key={`in${i}`} className="muted small">{e}</div>)}
        {ln.proposal && !ln.decision && <div className="card-why">{ln.proposal.reason}</div>}
      </td>
      <td className="work-side">
        {ln.decision ? <span className="muted small">{ln.decision.status} by {ln.decision.decided_by} {stamp(ln.decision.decided_at)}</span>
          : act && data_status === "drafting" && (
            <span className="action">
              {ln.proposal && <button type="button" className="quiet" onClick={() => decide("accepted")} title="take the proposal as it is">accept</button>}
              <button type="button" className="quiet" onClick={() => decide("skipped")} title="this line puts nothing on the graph">skip</button>
            </span>
          )}
      </td>
    </tr>
  );
}

/** Approve, in the canvas header while the load is drafting and every line is decided (2026-12-18): the one
 *  decision that puts the lines' entities, links and lessons on the graph. */
function LoadApproval({ data, act }: { data: LoadData; act?: Act }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const slot = useContext(CanvasTools);
  if (!act || data.status !== "drafting") return null;
  const left = data.lines.length - data.decided;
  const approve = async () => {
    setBusy(true); setError(null);
    try { await act("incident_approve_load", { number: data.number }, `I approved the load of ${data.number} onto the graph in the panel.`); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const el = (
    <span className="action replay-decision">
      <button type="button" disabled={busy || left > 0} onClick={approve}
              title={left > 0 ? `${left} line${left === 1 ? "" : "s"} still to decide` : "Write every decided line to the graph"}>Approve</button>
      {error && <span className="error">{error}</span>}
    </span>
  );
  return slot ? createPortal(el, slot) : el;
}

const written = (w: Record<string, number>) =>
  [["entities", "new"], ["kept", "kept"], ["links", "links"], ["lessons", "lessons"], ["replays", "replay links"]].map(([k, l]) => `${w[k] ?? 0} ${l}`).join(", ");

export function LoadView({ data, act }: { data: LoadData; act?: Act }) {
  return (
    <div className="profile load">
      <LoadApproval data={data} act={act} />
      {data.status === "approved"
        ? <p className="hint">Load of the replay of {data.number} · approved by {data.decided_by} {stamp(data.decided_at)} · on the graph: {written(data.written)}</p>
        : <p className="hint">Load of the replay of {data.number} · {data.status} · {data.proposed} of {data.lines.length} proposed, {data.decided} decided
          · ask the replay assistant in the chat to propose the next line, or to change one; Approve when every line is decided</p>}
      <table className="grid load-lines">
        <thead><tr><th>Line</th><th>The replay says</th><th>Becomes</th><th></th></tr></thead>
        <tbody>{data.lines.map((ln) => <Row key={ln.line_id} ln={ln} act={act} number={data.number} data_status={data.status} lines={data.lines} />)}</tbody>
      </table>
    </div>
  );
}
