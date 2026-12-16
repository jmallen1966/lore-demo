// One page of Lore's manual, as a person reads it: what the job is, its artifacts, what it needs, the ways to do it, and
// the steps as what they do and what the assistant does. The steps the assistant follows are in the same data and are
// not shown here. With no page named, the index: every page with when it applies, each opening on a click.
export type GuideData = {
  processes: { process: string; title: string; when: string }[];
  guide: null | {
    process: string; title: string; when: string; intro: string;
    sections: { title: string; text: string; columns: string[]; rows: string[][]; numbered: boolean; items: string[]; after: string }[];
    steps: unknown[];
  };
};

export function Guide({ data, open }: { data: GuideData; open?: (process: string, title: string) => void }) {
  const g = data.guide;
  if (!g) {
    return (
      <div className="profile guide">
        <h2>Manual</h2>
        <table className="grid">
          <thead><tr><th>Page</th><th>When</th></tr></thead>
          <tbody>
            {data.processes.map((p, i) => (
              <tr key={p.process} className={open ? "pick" : undefined} onClick={open ? () => open(p.process, p.title) : undefined}>
                <td><span className="accent">{i + 1}</span> {p.title}</td><td>{p.when}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  const n = data.processes.findIndex((p) => p.process === g.process) + 1;
  return (
    <div className="profile guide">
      <h2>{n > 0 && <span className="accent">{n}</span>} {g.title}</h2>
      <p>{g.intro}</p>
      {g.sections.map((s, i) => (
        <section key={s.title}>
          <h3>{n > 0 && <span className="accent">{n}.{i + 1}</span>} {s.title}</h3>
          {s.text && <p>{s.text}</p>}
          {s.columns.length > 0 && (
            <table className="grid">
              <thead><tr>{s.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>
                {s.rows.map((r, j) => (
                  <tr key={j}>
                    {s.numbered && <td className="step-no">{j + 1}</td>}
                    {r.map((cell, k) => <td key={k}>{cell}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {s.items.length > 0 && <ul>{s.items.map((it) => <li key={it}>{it}</li>)}</ul>}
          {s.after && <p>{s.after}</p>}
        </section>
      ))}
    </div>
  );
}
