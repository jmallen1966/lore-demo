// The landing page: what Lore is and what it delivers, for someone new to it, in plain words. The explanation pages
// (How it works, Architecture, AI and agents) are reached from here, not from the tab bar.
import { EXPLAINERS } from "./Explain";
// One calm column. The steps are a real sequence, so they are numbered along a line; what you get is the product, so it
// is the one part set off as tiles; uses and measures are lists to read; trust closes the page.

type Item = { title: string; text: string; tab?: string };

const STEPS: Item[] = [
  { title: "Gather", text: "Collects the records past incidents left behind: alerts, tickets, on-call call-outs, chat.", tab: "ingest" },
  { title: "Group", text: "Spots incidents that started the same way.", tab: "types" },
  { title: "Synthesize", text: "Writes a playbook for each kind: how the team really handled it.", tab: "runbook" },
  { title: "Capture the unwritten", text: "Surfaces the tribal knowledge: the team's unwritten rules, and the reasons behind them.", tab: "runbook" },
  { title: "Validate", text: "Checks every line against the records and the people involved.", tab: "runbook" },
  { title: "Learn, again and again", text: "Every incident sharpens the playbooks and grows the pattern library." },
];

const GETS: Item[] = [
  { title: "Playbooks", text: "What to check, how to find the cause, what to do." },
  { title: "Guardrails", text: "Rules for what never to do and what needs approval first, each signed off by a person." },
  { title: "Audit trail", text: "Where every line came from, and what's still unknown." },
  { title: "Pattern library", text: "Proven ways to handle common incidents, so other teams and organizations start from what works, not a blank page." },
];

const USES: Item[] = [
  { title: "On-call staff", text: "Follow the playbook, and know what not to touch." },
  { title: "AI assistants", text: "Get the right step at each moment, and pass the guardrails before acting." },
  { title: "New team members", text: "Learn how the team really works, not just the manual." },
  { title: "Team leads", text: "See where practice differs from the manual, and what's never been written down." },
  { title: "New organizations", text: "Compare their practice with proven patterns, and build on them." },
];

const MEASURES: Item[] = [
  { title: "Faster recovery", text: "Repeat incidents fixed sooner, starting from a proven playbook." },
  { title: "AI assistants proven on real incidents", text: "Their actions are checked against what your team really did." },
  { title: "AI assistants you can trust", text: "Guardrails block the moves your team would never make." },
  { title: "More automation, safely", text: "As an AI assistant proves itself, it handles more of each incident." },
  { title: "Know-how captured", text: "More kinds of incident with an approved playbook, fewer rules living only in people's heads." },
];

const TRUST: Item[] = [
  { title: "Traceable", text: "Every line points back to the record it came from." },
  { title: "People decide", text: "Every rule is approved by a person." },
  { title: "Honest about gaps", text: "It says what it doesn't know." },
];

function List({ items }: { items: Item[] }) {
  return <dl className="ovlist">{items.map((i) => <div key={i.title}><dt>{i.title}</dt><dd>{i.text}</dd></div>)}</dl>;
}

export default function OverviewScreen() {
  return (
    <div className="ov">
      <header className="ovhero">
        <div className="ovtitle">
          <h1>Lore</h1>
          <nav className="ovmore" aria-label="Learn more">
            <span className="ovmorelabel">Learn more</span>
            {EXPLAINERS.map((e) => <a key={e.id} href={`#/${e.id}`}>{e.title}</a>)}
          </nav>
        </div>
        <p className="ovtag">Your team's incident know-how, captured, checked and put to work.</p>
        <p className="ovproblem">When systems break, your best people know what to do. Most of what they know isn't written down.
          Manuals go stale, people move on, and AI assistants don't know your team's unwritten rules.</p>
      </header>


      <section className="ovsec">
        <h2>What Lore does <a className="ovsee" href="#/how">How it works →</a></h2>
        <ol className="ovsteps">
          {STEPS.map((s, i) => {
            const body = <><span className="ovdot">{i + 1}</span><strong>{s.title}</strong><span className="ovtext">{s.text}</span></>;
            return <li key={s.title}>{s.tab ? <a href={`#/${s.tab}`} title="Open this step">{body}</a> : <div>{body}</div>}</li>;
          })}
        </ol>
      </section>

      <section className="ovsec">
        <h2>What you get</h2>
        <div className="ovgets">
          {GETS.map((g) => <div key={g.title} className="ovget"><h3>{g.title}</h3><p>{g.text}</p></div>)}
        </div>
      </section>

      <div className="ovpair">
        <section className="ovsec">
          <h2>Who uses it <a className="ovsee" href="#/ai">AI and agents →</a></h2>
          <List items={USES} />
        </section>
        <section className="ovsec">
          <h2>How you'll know it's working</h2>
          <List items={MEASURES} />
        </section>
      </div>

      <section className="ovsec ovtrust">
        <h2>Why trust it <a className="ovsee" href="#/architecture">Architecture →</a></h2>
        <div className="ovtrustrow">
          {TRUST.map((t) => <p key={t.title}><strong>{t.title}.</strong> {t.text}</p>)}
        </div>
      </section>
    </div>
  );
}
