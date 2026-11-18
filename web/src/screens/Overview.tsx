// The landing page: what Lore is and what it delivers, for someone new to it, in plain words.
// One calm column. The steps are a real sequence, so they are numbered along a line; what you get is the product, so it
// is the one part set off as tiles; uses and measures are lists to read; trust closes the page.

type Item = { title: string; text: string; tab?: string };

const STEPS: Item[] = [
  { title: "Gather", text: "Pulls in what past incidents left behind: alerts, tickets, pages, chat.", tab: "ingest" },
  { title: "Group", text: "Spots incidents that started the same way.", tab: "types" },
  { title: "Synthesize", text: "Writes up how the team really handled each kind.", tab: "runbook" },
  { title: "Capture the unwritten", text: "Surfaces the tribal knowledge: never-dos, approvals, and why.", tab: "runbook" },
  { title: "Validate", text: "Checks every line against the records and the people involved.", tab: "runbook" },
  { title: "Learn, again and again", text: "Every incident sharpens the playbooks and grows the pattern library." },
];

const GETS: Item[] = [
  { title: "A playbook", text: "What to check, how to find the cause, what to do." },
  { title: "Guardrails", text: "The never-dos and need-approvals, each signed off by a person." },
  { title: "A clear audit trail", text: "Where every line came from, and what's still unknown." },
  { title: "A pattern library", text: "Proven patterns, so new teams start from practice, not a blank page." },
];

const USES: Item[] = [
  { title: "Responders", text: "Check, find the cause, act, and know what not to touch." },
  { title: "AI assistants", text: "The right steps at each moment, and the guardrails to pass first." },
  { title: "New team members", text: "Learn how the team really works, not just the manual." },
  { title: "Team leads", text: "See where practice differs from the procedure, and what's unwritten." },
  { title: "New organizations", text: "Measure up against proven patterns, and build from them." },
];

const MEASURES: Item[] = [
  { title: "Faster recovery", text: "Known incidents resolved sooner, starting from a proven playbook." },
  { title: "AI proven on real incidents", text: "AI actions checked against what your team did in real incidents." },
  { title: "AI you can trust", text: "Guardrails stop the moves your team never makes." },
  { title: "More automation, safely", text: "As the AI proves itself, more of each incident is handed to it." },
  { title: "Know-how captured", text: "More incidents with an approved playbook, fewer rules in people's heads." },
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
        <h1>Lore</h1>
        <p className="ovtag">Your team's incident know-how, captured, checked and put to work.</p>
        <p className="ovproblem">When systems break, your best people know what to do. Most of that isn't written down.
          Manuals go stale, people move on, and AI assistants don't know the team's unwritten rules.</p>
      </header>

      <section className="ovsec">
        <h2>What Lore does</h2>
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
          <h2>How it's used</h2>
          <List items={USES} />
        </section>
        <section className="ovsec">
          <h2>How you'll know it's working</h2>
          <List items={MEASURES} />
        </section>
      </div>

      <section className="ovsec ovtrust">
        <h2>Why trust it</h2>
        <div className="ovtrustrow">
          {TRUST.map((t) => <p key={t.title}><strong>{t.title}.</strong> {t.text}</p>)}
        </div>
      </section>
    </div>
  );
}
