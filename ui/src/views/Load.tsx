// The load of one approved replay onto the graph, line by line (2026-12-18): one row per thing in the replay, with
// what the replay-load assistant proposes it becomes and the person's decision. The person accepts or skips a row
// here and asks for a change in the chat, where the assistant proposes it again; nothing is on the graph until the
// load is approved, which a later slice brings.
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

export type LoadPart = { part: string; type: string; kind: string; name: string; entity_id: string; fields: Record<string, string>;
  relationship: string; from_line: string; to_line: string; when: string; confirms: string; text: string };
export type LoadLine = { line_id: string; source: string; text: string; step: string; time: string; kind: string; ref_id: string; steps: string;
  proposal: { parts: LoadPart[]; reason: string; proposed_by: string; proposed_at: string } | null;
  decision: { status: string; parts: LoadPart[]; decided_by: string; decided_at: string } | null };
export type LoadData = { load_id: string; number: string; replay_id: string; status: string; created: string; created_by: string;
  lines: LoadLine[]; decided: number; proposed: number };

const stamp = (s: string) => (s ? `${s.slice(4, 6)}-${s.slice(6, 8)} ${s.slice(9, 11)}:${s.slice(11, 13)}` : "");

/** One part in a line: what it puts on the graph. */
function part(p: LoadPart, line: string): string {
  if (p.part === "entity") return `${p.type}${p.kind ? `/${p.kind}` : ""} ${p.entity_id ? `${p.name} (on the graph)` : `new: ${p.name}`}`;
  if (p.part === "link") return `${p.relationship} ${p.from_line || line} → ${p.to_line}${p.when ? ` when ${p.when}` : ""}${p.confirms ? ` confirms ${p.confirms}` : ""}`;
  return `lesson: ${p.text}`;
}

function Row({ ln, act, number }: { ln: LoadLine; act?: Act; number: string }) {
  const parts = ln.decision ? ln.decision.parts : ln.proposal?.parts ?? null;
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
        {ln.proposal && !ln.decision && <div className="card-why">{ln.proposal.reason}</div>}
      </td>
      <td className="work-side">
        {ln.decision ? <span className="muted small">{ln.decision.status} by {ln.decision.decided_by} {stamp(ln.decision.decided_at)}</span>
          : act && (
            <span className="action">
              {ln.proposal && <button type="button" className="quiet" onClick={() => decide("accepted")} title="take the proposal as it is">accept</button>}
              <button type="button" className="quiet" onClick={() => decide("skipped")} title="this line puts nothing on the graph">skip</button>
            </span>
          )}
      </td>
    </tr>
  );
}

export function LoadView({ data, act }: { data: LoadData; act?: Act }) {
  return (
    <div className="profile load">
      <p className="hint">Load of the replay of {data.number} · {data.status} · {data.proposed} of {data.lines.length} proposed, {data.decided} decided
        · ask the replay assistant in the chat to propose the next line, or to change one</p>
      <table className="grid load-lines">
        <thead><tr><th>Line</th><th>The replay says</th><th>Becomes</th><th></th></tr></thead>
        <tbody>{data.lines.map((ln) => <Row key={ln.line_id} ln={ln} act={act} number={data.number} />)}</tbody>
      </table>
    </div>
  );
}
