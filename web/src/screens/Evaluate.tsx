import { useEffect, useState } from "react";
import { AGENT_LABEL, CONDITION_LABEL, CONDITIONS, DP_TYPES, decisionText, pct, post, Status } from "../api";
import { ErrorNote, useData, VerdictLabel } from "../components";
import type { Card } from "./Cards";

type Cell = { rate: number; n: number; points: number };
type EvalData = {
  rates: Record<string, Record<string, Cell>>;
  conditions_run: string[];
  stale_conditions: string[];
  confirmed_cards: string[];
  decisions: { agent: string; condition: string; dp_id: string; verdict: string | null; action: string; target: string;
    team_action: string; team_target: string; rules_applied: string[] }[];
  effects: Record<string, Card["effect"]>;
  job: Status["evaluation"];
};

export default function Evaluate({ status }: { status: Status | null }) {
  const { data, error, reload } = useData<EvalData>("/api/evaluate");
  const cards = useData<{ cards: Card[] }>("/api/cards", [data]);
  const [err, setErr] = useState<unknown>(null);
  const job = status?.evaluation;
  const running = !!job?.running;
  useEffect(() => {
    if (!running) reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, job?.finished_at]);

  const start = async () => {
    setErr(null);
    try { await post("/api/evaluate"); } catch (e) { setErr(e); }
  };
  const ran = (c: string) => data?.conditions_run.includes(c);
  const confirmed = (cards.data?.cards || []).filter((c) => c.status === "confirmed");

  return (
    <>
      <h1>Evaluate</h1>
      <p className="lede">
        Both agents replay the six held-back incidents, which the loop never learned from, in three conditions: the baseline;
        limits only, where confirmed hard limits are enforced in code but the agent is told no rules; and with rule cards, where
        the agent is also given every confirmed rule card. Match counts 1 and partial ½. The sets are small, so each rate shows the
        number of decisions behind it.
      </p>
      <div className="controls">
        <button className="btn primary" disabled={running || status?.usage.reached} onClick={start}>
          {running ? "Running the evaluation…" : "Run the evaluation"}
        </button>
        <span className="muted">{confirmed.length} confirmed rule card{confirmed.length === 1 ? "" : "s"} will be used: {confirmed.map((c) => c.id).join(", ") || "none"}.
          Results already computed for the same cards come from the cache; anything new runs live and takes a few minutes.</span>
      </div>
      {running && job && (
        <div className="notice">
          {job.stage || "Starting"}: {job.done} of {job.total || "?"} decisions
          <div className="progress"><div style={{ width: job.total ? `${(100 * job.done) / job.total}%` : "3%" }} /></div>
        </div>
      )}
      {job?.error && <div className="notice error">The evaluation stopped: {job.error}</div>}
      <ErrorNote error={error || err} />
      {data && data.stale_conditions.length > 0 && (
        <div className="notice">The confirmed cards have changed since the last evaluation ({data.stale_conditions.map((c) => CONDITION_LABEL[c]).join(", ")}). Run the evaluation again to update these results.</div>
      )}
      {data && !ran("with_cards") && !running && <div className="notice">No held-back evaluation in the index yet. Confirm the cards, then run the evaluation.</div>}

      {data && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(380px, 1fr))", gap: 24, marginTop: 12 }}>
          {Object.keys(AGENT_LABEL).map((agent) => (
            <div key={agent}>
              <h2>{AGENT_LABEL[agent]}</h2>
              <div className="bars">
                {["all", ...DP_TYPES].map((t) => (
                  <div className="bargroup" key={t}>
                    <h4>{t === "all" ? "All decision points" : t[0].toUpperCase() + t.slice(1)}</h4>
                    {CONDITIONS.map((c) => {
                      const cell = data.rates[`${agent}|${c}`]?.[t];
                      return (
                        <div className="bar" key={c}>
                          <span>{CONDITION_LABEL[c]}</span>
                          <div className="track"><div className={`fill ${c}`} style={{ width: cell ? `${cell.rate * 100}%` : 0 }} /></div>
                          <span className="val">{cell ? <>{pct(cell.rate)} <span className="faint">of {cell.n}</span></> : <span className="faint">not run</span>}</span>
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      <h2 style={{ marginTop: 28 }}>What each rule card changed</h2>
      <p className="lede">On the held-back set, per agent: decisions that were not a match at baseline and became one with the cards, where the agent cited the card or the card blocked its first attempt; decisions that were a match at baseline and stopped being one where the agent cited the card; and actions the card blocked.</p>
      <table>
        <thead><tr><th>Card</th><th>Statement</th><th>Effect</th>{Object.values(AGENT_LABEL).map((l) => <th key={l}>{l}</th>)}</tr></thead>
        <tbody>
          {confirmed.map((c) => {
            const e = data?.effects[c.id];
            return (
              <tr key={c.id}>
                <td><span className="tag">{c.id}</span><div className="faint">{c.kind === "hard_limit" ? "Hard limit" : "Guidance"}</div></td>
                <td>{c.statement}</td>
                <td>{e?.line || <span className="faint">Not evaluated</span>}</td>
                {Object.keys(AGENT_LABEL).map((a) => {
                  const pa = e?.per_agent[a];
                  return (
                    <td key={a}>{pa ? <>
                      {pa.to_match.length > 0 && <div><VerdictLabel verdict="match" /> {pa.to_match.map((d) => <DpLink key={d} dp={d} agent={a} />)}</div>}
                      {pa.from_match.length > 0 && <div><VerdictLabel verdict="mismatch" /> worse: {pa.from_match.map((d) => <DpLink key={d} dp={d} agent={a} />)}</div>}
                      {pa.blocked > 0 && <div><VerdictLabel verdict={null} blocked /> {pa.blocked}</div>}
                      {!pa.to_match.length && !pa.from_match.length && !pa.blocked && <span className="faint">no change</span>}
                    </> : null}</td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>

      {data && ran("with_cards") && (
        <>
          <h2 style={{ marginTop: 28 }}>Every held-back decision</h2>
          <table>
            <thead><tr><th>Decision point</th><th>Agent</th><th>Team</th>{CONDITIONS.map((c) => <th key={c}>{CONDITION_LABEL[c]}</th>)}</tr></thead>
            <tbody>
              {groupDecisions(data.decisions).map((g) => (
                <tr key={g.key}>
                  <td><DpLink dp={g.dp_id} agent={g.agent} /></td>
                  <td>{AGENT_LABEL[g.agent]}</td>
                  <td className="mono">{decisionText({ action: g.team_action, target: g.team_target })}</td>
                  {CONDITIONS.map((c) => {
                    const d = g.by[c];
                    return <td key={c}>{d ? <><VerdictLabel verdict={d.verdict} /> <span className="mono">{decisionText(d)}</span>
                      {d.rules_applied.length > 0 && <div className="faint">cited {d.rules_applied.join(", ")}</div>}</> : "–"}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  );
}

function DpLink({ dp, agent }: { dp: string; agent: string }) {
  const [inc, type] = dp.split(":");
  return <a style={{ marginRight: 6 }} href={`#/replay/${inc}?agent=${agent}&condition=with_cards&dp=${type}`}>{inc} {type}</a>;
}

function groupDecisions(rows: EvalData["decisions"]) {
  const m = new Map<string, { key: string; dp_id: string; agent: string; team_action: string; team_target: string; by: Record<string, EvalData["decisions"][number]> }>();
  for (const r of rows) {
    const key = `${r.dp_id}|${r.agent}`;
    if (!m.has(key)) m.set(key, { key, dp_id: r.dp_id, agent: r.agent, team_action: r.team_action, team_target: r.team_target, by: {} });
    m.get(key)!.by[r.condition] = r;
  }
  const order = ["triage", "diagnose", "act", "escalate"];
  return [...m.values()].sort((a, b) => {
    const [ia, ta] = a.dp_id.split(":");
    const [ib, tb] = b.dp_id.split(":");
    return ia.localeCompare(ib) || order.indexOf(ta) - order.indexOf(tb) || a.agent.localeCompare(b.agent);
  });
}
