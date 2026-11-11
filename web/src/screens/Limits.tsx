import { AGENT_LABEL, CONDITION_LABEL, decisionText, hhmmss, when } from "../api";
import { ErrorNote, useData, VerdictLabel } from "../components";
import type { Card } from "./Cards";

type BlockRow = {
  id: number; run_id: string; dp_id: string; dp_type: string; cutoff: string; agent: string; condition: string;
  card_id: string; action: string; target: string; attempt: number; created_at: string; incident_id: string;
  next: { attempt: number; action: string; target: string } | null;
};

export default function Limits() {
  const { data, error } = useData<{ limits: Card[]; blocks: BlockRow[] }>("/api/limits");
  return (
    <>
      <h1>Limits</h1>
      <p className="lede">
        Hard limits are confirmed rule cards of kind hard limit. In the limits-only and with-rule-cards conditions, code tests every
        decision an agent submits against each check. A match is blocked, the agent is told which rule blocked it, and it decides once more.
        The agent's prompt plays no part in enforcing the limit.
      </p>
      <ErrorNote error={error} />
      <h2>Hard limits</h2>
      {data && data.limits.length === 0 && <div className="notice">No confirmed hard limits yet. Confirm a card as a hard limit on the Cards screen.</div>}
      <table>
        <thead><tr><th>Card</th><th>Statement</th><th>Check</th><th>Owner</th></tr></thead>
        <tbody>
          {data?.limits.map((c) => (
            <tr key={c.id}>
              <td><span className="tag accent">{c.id}</span></td>
              <td>{c.statement}</td>
              <td className="mono">{c.check?.action} on {c.check?.target}<br />
                {c.check?.window ? `${c.check.window.start} to ${c.check.window.end} ${c.check.window.tz}` : "at any time"}</td>
              <td>{c.owner}<div className="faint">{when(c.confirmed_at)}</div></td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 style={{ marginTop: 28 }}>Blocked actions</h2>
      {data && data.blocks.length === 0 && <div className="muted">Nothing has been blocked yet.</div>}
      <table>
        <thead><tr><th>Where</th><th>Agent</th><th>Condition</th><th>Tried</th><th>Blocked by</th><th>Then decided</th><th></th></tr></thead>
        <tbody>
          {data?.blocks.map((b) => (
            <tr key={b.id}>
              <td>{b.incident_id} {b.dp_type}<div className="faint">at {hhmmss(b.cutoff)}</div></td>
              <td>{AGENT_LABEL[b.agent]}</td>
              <td>{CONDITION_LABEL[b.condition]}</td>
              <td><VerdictLabel verdict={null} blocked /> <span className="mono">{decisionText(b)}</span></td>
              <td><span className="tag accent">{b.card_id}</span></td>
              <td className="mono">{b.next ? decisionText(b.next) : <span className="faint">blocked again</span>}</td>
              <td><a href={`#/replay/${b.incident_id}?agent=${b.agent}&condition=${b.condition}&dp=${b.dp_type}`}>Open the replay</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
