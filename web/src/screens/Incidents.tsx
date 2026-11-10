import { AGENT_LABEL, day, hhmm, Incident, pct } from "../api";
import { ErrorNote, useData } from "../components";
import { go } from "../main";

export default function Incidents() {
  const { data, error } = useData<Incident[]>("/api/incidents");
  const working = data?.filter((i) => i.split === "working").length ?? 0;
  const held = data?.filter((i) => i.split === "held_back").length ?? 0;
  return (
    <>
      <h1>Incidents</h1>
      <p className="lede">
        {data ? data.length : 18} past incidents of one type: database connection exhaustion on a payments service.
        The loop learns from the {working} in the working set; the {held} held back are kept for evaluation and start later.
        Each agent's baseline match rate counts match as 1 and partial as ½, with the number of decisions behind it.
      </p>
      <ErrorNote error={error} />
      <table>
        <thead>
          <tr>
            <th>Incident</th><th>Date</th><th>Service</th><th>What happened</th><th>Set</th>
            <th className="num">Decision points</th>
            {Object.entries(AGENT_LABEL).map(([a, l]) => <th key={a} className="num">{l} baseline</th>)}
          </tr>
        </thead>
        <tbody>
          {data?.map((inc) => (
            <tr key={inc.id} className="clickable" onClick={() => go(`replay/${inc.id}`)}>
              <td><a href={`#/replay/${inc.id}`}>{inc.id}</a></td>
              <td>{day(inc.start)} <span className="faint">{hhmm(inc.start)}</span></td>
              <td>{inc.service}</td>
              <td>{inc.title}</td>
              <td><span className={`tag ${inc.split}`}>{inc.split === "working" ? "Working" : "Held back"}</span></td>
              <td className="num">{inc.decision_points}</td>
              {Object.keys(AGENT_LABEL).map((a) => {
                const r = inc.baseline[a];
                return <td key={a} className="num">{r ? <>{pct(r.rate)} <span className="faint">({r.n})</span></> : <span className="faint">not run</span>}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
