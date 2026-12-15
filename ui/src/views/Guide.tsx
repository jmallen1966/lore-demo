// One of Lore's processes, as a person reads it: what to ask or do at each stage, in their words, with what happens;
// then what helps. The steps the assistant follows are in the same data and are not shown here.
export type GuideData = {
  processes: { process: string; when: string }[];
  guide: null | {
    process: string; when: string; ends: string; helps: string;
    sections: { title: string; asks: { say: string; happens: string }[] }[];
    steps: unknown[];
  };
};

export function Guide({ data }: { data: GuideData }) {
  const g = data.guide;
  if (!g) {
    return (
      <div className="profile guide">
        <p className="hint">guides · what Lore walks you through · ask for one by name</p>
        <table className="grid">
          <thead><tr><th>Process</th><th>When</th></tr></thead>
          <tbody>{data.processes.map((p) => <tr key={p.process}><td>{p.process}</td><td>{p.when}</td></tr>)}</tbody>
        </table>
      </div>
    );
  }
  return (
    <div className="profile guide">
      <p className="hint">guide · {g.process} · everything here is something you say to the assistant</p>
      {g.sections.map((s) => (
        <section key={s.title}>
          <h3>{s.title}</h3>
          <ul>
            {s.asks.map((a, i) => (
              <li key={i}>
                {a.say ? <><b>“{a.say}”</b> {a.happens}</> : <span className="muted">{a.happens}</span>}
              </li>
            ))}
          </ul>
        </section>
      ))}
      {g.helps && <p><b>What helps.</b> {g.helps}</p>}
    </div>
  );
}
