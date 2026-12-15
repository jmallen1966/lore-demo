// What Lore is, for the person who has just opened the panel: the headline, where the data comes from, what Lore
// holds right now, what to ask, and who decides. Reads left to right in the order the data moves.
export type AboutData = {
  headline: string; paragraph: string; as_of: string; last_load: string;
  sources: { name: string; gives: string; loaded: string }[];
  holds: { count: number; what: string; detail: string }[];
  asks: string[];
  decides: string; decides_note: string; waiting: number;
};

const NAMES: Record<string, string> = { servicenow: "ServiceNow", itsi: "Splunk ITSI", pagerduty: "PagerDuty", slack: "Slack", confluence: "Confluence", workday: "Workday" };
const when = (stamp: string) => (stamp ? stamp.replace("T", " ").replace(/Z$/, "").slice(0, 16) : "");

export function About({ data }: { data: AboutData }) {
  return (
    <div className="profile about">
      <p className="hint">lore{data.last_load ? ` · last load ${when(data.last_load)}` : " · nothing loaded yet"}</p>
      <h2>{data.headline}</h2>
      <p>{data.paragraph}</p>
      <div className="about-bands">
        <section>
          <h3><span className="accent">1</span> Where it comes from</h3>
          <table className="grid">
            <thead><tr><th>Source</th><th>What it gives</th><th>Loaded</th></tr></thead>
            <tbody>
              {data.sources.length === 0 && <tr><td colSpan={3} className="muted">none yet · ask to load one</td></tr>}
              {data.sources.map((s) => (
                <tr key={s.name}><td>{NAMES[s.name] ?? s.name}</td><td>{s.gives}</td>
                  <td>{s.loaded ? when(s.loaded) : <span className="muted">not yet</span>}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="muted">{data.sources.length} sources, taken as they are. Lore reads them; it never writes back.</p>
        </section>
        <section>
          <h3><span className="accent">2</span> What Lore holds</h3>
          <div className="tiles">
            {data.holds.map((h) => (
              <div className="tile" key={h.what}>
                <div className="big">{h.count.toLocaleString()}</div>
                <div>{h.what}</div>
                <div className="muted">{h.detail}</div>
              </div>
            ))}
          </div>
          <p className="muted">One picture: what depends on what, who looks after it, what happened, what was learned.</p>
        </section>
        <section>
          <h3><span className="accent">3</span> What you can ask</h3>
          <ul className="asks">{data.asks.map((a) => <li key={a}>“{a}”</li>)}</ul>
          <p className="muted">Ask in your own words. The answer appears here; the chat says what you are looking at.</p>
        </section>
      </div>
      <section className="decides">
        <p><b className="accent">Who decides.</b> {data.decides} <span className="muted">{data.decides_note}</span></p>
        <p className="accent">{data.waiting} {data.waiting === 1 ? "proposal is" : "proposals are"} waiting for a decision.</p>
      </section>
    </div>
  );
}
