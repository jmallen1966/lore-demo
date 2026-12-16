// What Lore is, for the person who has just opened the panel: the headline, where the data comes from, what Lore
// holds, what to ask, and who decides. Words only, and no one-line definitions: the names carry it. The notes the
// data carries beside each section are not shown here; the chat says them when asked.
export type AboutData = {
  headline: string; paragraph: string;
  kinds: { kind: string; gives: string }[]; sources_note: string;
  holds: { what: string; detail: string }[]; holds_note: string;
  delivers: string[];
  decides: string; decides_note: string;
};

export function About({ data }: { data: AboutData }) {
  return (
    <div className="profile about">
      <h2>{data.headline}</h2>
      <p>{data.paragraph}</p>
      <div className="about-bands">
        <section>
          <h3><span className="accent">1</span> Where it comes from</h3>
          <div className="tiles">{data.kinds.map((k) => <div className="tile" key={k.kind} title={k.gives}>{k.kind}</div>)}</div>
        </section>
        <section>
          <h3><span className="accent">2</span> What Lore holds</h3>
          <HoldsGraph />
        </section>
        <section>
          <h3><span className="accent">3</span> What Lore delivers</h3>
          <ul className="asks">{data.delivers.map((d) => <li key={d}>{d}</li>)}</ul>
        </section>
      </div>
      <section className="decides">
        <p><b className="accent">Who decides.</b> {data.decides}</p>
      </section>
    </div>
  );
}

// The graph in one picture: services, people and processes, and how they bear on each other. Lore holds the nodes
// and the links; the words on the links are the questions people ask across them.
function HoldsGraph() {
  const node = (x: number, y: number, label: string) => (
    <g>
      <circle cx={x} cy={y} r="34" fill="var(--panel)" stroke="var(--accent)" strokeWidth="1.5" />
      <text x={x} y={y + 4} textAnchor="middle" fill="var(--text)" fontSize="12" fontWeight="600">{label}</text>
    </g>
  );
  const edge = (x1: number, y1: number, x2: number, y2: number, label: string, lx: number, ly: number) => (
    <g>
      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--line)" strokeWidth="1.5" />
      <text x={lx} y={ly} textAnchor="middle" fill="var(--muted)" fontSize="11">{label}</text>
    </g>
  );
  return (
    <svg className="holds-graph" viewBox="0 0 320 190" role="img" aria-label="Services, people and processes, linked">
      {edge(160, 70, 70, 155, "own, run", 95, 108)}
      {edge(160, 70, 250, 155, "depend on, act on", 240, 108)}
      {edge(104, 155, 216, 155, "follow", 160, 172)}
      {node(160, 40, "Services")}
      {node(70, 155, "People")}
      {node(250, 155, "Processes")}
    </svg>
  );
}
