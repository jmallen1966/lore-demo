// Match proposals: who judged each pair and why, with a person's decision for those still waiting.
import { useState } from "react";

export type Proposal = { proposal_id: string; type: string; a_id: string; a_name: string; a_sources: string[];
  b_id: string; b_name: string; b_sources: string[]; rule: string[]; judgement: string; reason: string;
  judged_by: string; status: string; decided_by: string; decided_at: string; created: string };
export type MatchesData = { status: string; entity_id: string; proposals: Proposal[] };

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

/** What the assistant concluded, in a sentence: "The assistant thinks so: <reason>". */
export function Verdict({ p }: { p: Proposal }) {
  const lead = p.judgement === "same" ? "The assistant thinks so" : p.judgement === "different" ? "The assistant thinks not"
    : "The assistant is unsure";
  return <div className="card-why">{lead}: {p.reason}</div>;
}

/** What a merge does, for the type in question. */
export function MergeNote({ p }: { p: Proposal }) {
  return <div className="card-why">Merged, it becomes one entity with both sources; name and fields come from the most trusted source for {p.type}s.</div>;
}

export function Decide({ p, act }: { p: Proposal; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async (op: string, verb: string) => {
    setBusy(true); setError(null);
    try {
      await act(op, { proposal_id: p.proposal_id }, `I ${verb} the match of ${p.a_name} and ${p.b_name} in the panel.`);
    } catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button disabled={busy} onClick={() => go("review_approve_match", "approved")}>Yes, merge them</button>{" "}
      <button className="quiet" disabled={busy} onClick={() => go("review_reject_match", "rejected")}>No, keep them apart</button>
      {error && <span className="error"> {error}</span>}
    </span>
  );
}

/** A person decides an unjudged pair by hand, from the card: the decision is recorded as a proposal of their own. */
export function DecidePair({ a, b, act }: { a: { id: string; name: string }; b: { id: string; name: string }; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async (op: string, verb: string) => {
    setBusy(true); setError(null);
    try {
      await act(op, { a_id: a.id, b_id: b.id, reason: "decided on the card" }, `I ${verb} ${a.name} and ${b.name} as one, on the card in the panel.`);
    } catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button disabled={busy} onClick={() => go("review_approve_match", "merged")}>Yes, merge them</button>{" "}
      <button className="quiet" disabled={busy} onClick={() => go("review_reject_match", "kept apart")}>No, keep them apart</button>
      {error && <span className="error"> {error}</span>}
    </span>
  );
}

export function Matches({ data, act }: { data: MatchesData; act: Act }) {
  return (
    <div className="profile matches">
      <p className="hint">matches · {data.status || "all"}{data.entity_id ? " · one entity" : ""} · {data.proposals.length}</p>
      {data.proposals.length === 0 && <p className="hint">Nothing {data.status || "recorded"}.</p>}
      {data.proposals.length > 0 && (
        <table className="grid">
          <thead><tr><th>Type</th><th>A</th><th>B</th><th>Judgement</th><th>Reason</th><th>Judged by</th><th>Decision</th></tr></thead>
          <tbody>
            {data.proposals.map((p) => (
              <tr key={p.proposal_id}>
                <td className="muted">{p.type}</td>
                <td>{p.a_name} <span className="muted small">{p.a_sources.join(", ")}</span></td>
                <td>{p.b_name} <span className="muted small">{p.b_sources.join(", ")}</span></td>
                <td className={p.judgement === "unsure" ? "warn" : ""}>{p.judgement}</td>
                <td className="muted">{p.reason}</td>
                <td className="muted">{p.judged_by}</td>
                <td>{p.status === "proposed" ? <Decide p={p} act={act} /> : <span className="muted">{p.status} by {p.decided_by}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
