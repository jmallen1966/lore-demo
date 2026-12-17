// Pairs the schema's match rules find across sources: waiting for the assistant's judgement, or judged and
// waiting for the person's decision.
import { Judge } from "../api";
import { Decide, Proposal } from "./Matches";
import { JudgeButton } from "./Work";

type Side = { id: string; name: string; type: string; kind: string; sources: string[]; fields: Record<string, unknown> };
type Candidate = { type: string; rule: string[]; score: number; a: Side; b: Side; proposal: Proposal | null };
export type CandidatesData = { type: string; candidates: Candidate[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

const show = (f: Record<string, unknown>) => Object.entries(f).map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(" · ");

export function Candidates({ data, act, judge }: { data: CandidatesData; act: Act; judge?: Judge }) {
  const unjudged = data.candidates.filter((c) => !c.proposal).length;
  return (
    <div className="profile candidates">
      <p className="hint">candidates · {data.type || "every type"} · {data.candidates.length}
        {judge && unjudged > 0 && <> · <JudgeButton judge={judge} type={data.type} label={`Judge the ${unjudged} unjudged`} /></>}</p>
      {data.candidates.length === 0 && <p className="hint">No pairs left to judge.</p>}
      {data.candidates.length > 0 && (
        <table className="grid">
          <thead><tr><th>Type</th><th>Paired by</th><th>A</th><th>B</th><th>Judgement</th><th>Decision</th></tr></thead>
          <tbody>
            {data.candidates.map((c) => (
              <tr key={c.a.id + c.b.id}>
                <td className="muted">{c.type}</td>
                <td className="muted">{c.rule[0] === "similar" ? `names alike, ${c.score.toFixed(2)}` : c.rule.join(" + ")}</td>
                <td><b>{c.a.name}</b> <span className="muted small">{c.a.kind} · {c.a.sources.join(", ")}</span><div className="muted small">{show(c.a.fields)}</div></td>
                <td><b>{c.b.name}</b> <span className="muted small">{c.b.kind} · {c.b.sources.join(", ")}</span><div className="muted small">{show(c.b.fields)}</div></td>
                <td>{c.proposal ? <><b>{c.proposal.judgement}</b><div className="muted small">{c.proposal.reason} · {c.proposal.judged_by}</div></> : <span className="muted">not judged yet</span>}</td>
                <td>{c.proposal ? <Decide p={c.proposal} act={act} /> : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
