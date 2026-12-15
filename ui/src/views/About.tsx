// What Lore is, for the person who has just opened the panel: the headline, where the data comes from, what Lore
// holds, what to ask, and who decides. Words only; the numbers are other views' business.
export type AboutData = {
  headline: string; paragraph: string;
  kinds: { kind: string; gives: string }[]; here: string[]; sources_note: string;
  holds: { what: string; detail: string }[]; holds_note: string;
  asks: string[]; asks_note: string;
  decides: string; decides_note: string;
};

export function About({ data }: { data: AboutData }) {
  return (
    <div className="profile about">
      <p className="hint">lore</p>
      <h2>{data.headline}</h2>
      <p>{data.paragraph}</p>
      <div className="about-bands">
        <section>
          <h3><span className="accent">1</span> Where it comes from</h3>
          <table className="grid">
            <thead><tr><th>Kind of source</th><th>What it gives</th></tr></thead>
            <tbody>{data.kinds.map((k) => <tr key={k.kind}><td>{k.kind}</td><td>{k.gives}</td></tr>)}</tbody>
          </table>
          {data.here.length > 0 && <p>Here: {data.here.join(", ")}.</p>}
          <p className="muted">{data.sources_note}</p>
        </section>
        <section>
          <h3><span className="accent">2</span> What Lore holds</h3>
          <div className="tiles">
            {data.holds.map((h) => (
              <div className="tile" key={h.what}><b>{h.what}</b><div className="muted">{h.detail}</div></div>
            ))}
          </div>
          <p className="muted">{data.holds_note}</p>
        </section>
        <section>
          <h3><span className="accent">3</span> What you can ask</h3>
          <ul className="asks">{data.asks.map((a) => <li key={a}>“{a}”</li>)}</ul>
          <p className="muted">{data.asks_note}</p>
        </section>
      </div>
      <section className="decides">
        <p><b className="accent">Who decides.</b> {data.decides} <span className="muted">{data.decides_note}</span></p>
      </section>
    </div>
  );
}
