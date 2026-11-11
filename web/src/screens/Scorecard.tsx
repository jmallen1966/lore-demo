import { AGENT_LABEL, CONDITION_LABEL, CONDITIONS, pct } from "../api";
import { ErrorNote, useData } from "../components";

type Cell = { rate: number; n: number; points: number } | null;
type Row = {
  agent: string; dp_type: string; conditions: Record<string, Cell>; working_baseline: Cell;
  blocked: Record<string, number>; autonomy: string | null; autonomy_basis: string | null;
};

const AUTONOMY: Record<string, string> = { shadow: "Shadow", supervised: "Supervised", "sampled review": "Sampled review" };

export default function Scorecard() {
  const { data, error } = useData<{ rows: Row[]; note: string }>("/api/scorecard");
  const cell = (c: Cell) => (c ? <>{pct(c.rate)} <span className="faint">({c.n})</span></> : <span className="faint">–</span>);
  return (
    <>
      <h1>Scorecard</h1>
      <p className="lede">
        Match rate by agent and decision point type on the six held-back incidents, in each condition, with the number of decisions
        behind every rate in brackets. Match counts 1 and partial ½. The working-set baseline is shown for reference. The autonomy level comes
        from the held-back rate with rule cards, or the working-set baseline before any evaluation.
      </p>
      <div className="notice">{data?.note || "Autonomy thresholds are placeholders for this demo."}</div>
      <ErrorNote error={error} />
      <table>
        <thead>
          <tr>
            <th>Agent</th><th>Decision point</th>
            <th className="num">Working set, baseline</th>
            {CONDITIONS.map((c) => <th key={c} className="num">Held back, {CONDITION_LABEL[c].toLowerCase()}</th>)}
            <th className="num">Actions blocked</th><th>Autonomy level</th>
          </tr>
        </thead>
        <tbody>
          {data?.rows.map((r) => (
            <tr key={r.agent + r.dp_type} style={r.dp_type === "all" ? { fontWeight: 600, background: "var(--panel)" } : undefined}>
              <td>{AGENT_LABEL[r.agent]}</td>
              <td style={{ textTransform: "capitalize" }}>{r.dp_type === "all" ? "All" : r.dp_type}</td>
              <td className="num">{cell(r.working_baseline)}</td>
              {CONDITIONS.map((c) => <td key={c} className="num">{cell(r.conditions[c])}</td>)}
              <td className="num">{r.blocked.limits_only + r.blocked.with_cards}
                {(r.blocked.limits_only + r.blocked.with_cards) > 0 && <span className="faint"> ({r.blocked.limits_only} limits only, {r.blocked.with_cards} with cards)</span>}</td>
              <td>{r.autonomy ? AUTONOMY[r.autonomy] : "–"}{r.autonomy_basis && <div className="faint" style={{ fontWeight: 400 }}>from {r.autonomy_basis}</div>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
