// The landing page: what Lore is and what it delivers, for someone new to it. Plain words only.

const STEPS: { n: number; title: string; text: string; tab?: string }[] = [
  { n: 1, title: "Gather", text: "Pulls in everything past incidents left behind: alerts, tickets, pages and chat.", tab: "ingest" },
  { n: 2, title: "Group", text: "Spots incidents that started the same way, one kind of problem at a time.", tab: "types" },
  { n: 3, title: "Synthesize", text: "Writes up how the team really handled each kind, step by step.", tab: "runbook" },
  { n: 4, title: "Capture the unwritten", text: "Surfaces the tribal knowledge: what never to do, what needs approval, and why.", tab: "runbook" },
  { n: 5, title: "Validate", text: "Checks every line against the records and asks the people involved to confirm.", tab: "runbook" },
  { n: 6, title: "Learn, again and again", text: "Every new incident sharpens the playbooks and grows the pattern library." },
];

const GETS: [string, string][] = [
  ["A playbook", "For each kind of incident: what to check, how to find the cause, and what to do."],
  ["Guardrails", "The never-dos and the need-approvals, each signed off by a person."],
  ["A clear audit trail", "Where every line came from, and what's still unknown."],
  ["A pattern library", "The best of every playbook, turned into reusable patterns, so new teams and services start from proven practice, not a blank page."],
];

const USES: [string, string][] = [
  ["Responders", "Open the playbook when an incident starts: check, find the cause, act, and know what not to touch."],
  ["AI assistants", "Get the right steps and rules at each moment, and must pass the guardrails before they act."],
  ["New team members", "Learn how the team really works, not just what the manual says."],
  ["Team leads", "See where practice differs from the written procedure, and what's never been written down."],
  ["New organizations", "Check how their incident handling measures up against proven patterns, and build from those patterns where little is written down."],
];

const MEASURES: [string, string][] = [
  ["Faster recovery", "Incidents of a known kind are resolved sooner, because responders start from a proven playbook."],
  ["AI proven on real incidents", "Every action an AI assistant would take is checked against what your team actually did in real past incidents."],
  ["AI you can trust", "Guardrails stop the moves your team knows never to make, so the AI can't take them either."],
  ["More automation, safely", "As the AI proves itself, more of each incident can be handed to it, and that share grows."],
  ["Know-how captured", "More kinds of incident have an approved playbook, and fewer rules live only in people's heads."],
];

const TRUST: [string, string][] = [
  ["Traceable", "Every line points back to the record it came from."],
  ["People decide", "Every rule is approved by a person."],
  ["Honest about gaps", "It says what it doesn't know."],
];

export default function OverviewScreen() {
  return (
    <div className="ov">
      <section className="ovhero">
        <h1>Lore</h1>
        <p className="ovtag">Your team's incident know-how, captured, checked and put to work.</p>
      </section>

      <section className="ovsec">
        <h2>The problem</h2>
        <p className="ovlead">When systems break, your best people know what to do. Most of that isn't written down. Manuals go
          stale, people move on, and AI assistants don't know the team's unwritten rules.</p>
      </section>

      <section className="ovsec">
        <h2>What Lore does</h2>
        <div className="ovsteps">
          {STEPS.map((s) => {
            const body = <><div className="ovn">{s.n}</div><h3>{s.title}</h3><p>{s.text}</p></>;
            return s.tab
              ? <a key={s.n} className="ovcard ovstep" href={`#/${s.tab}`} title="Open this step">{body}</a>
              : <div key={s.n} className="ovcard ovstep">{body}</div>;
          })}
        </div>
      </section>

      <section className="ovsec">
        <h2>What you get</h2>
        <div className="ovgrid">
          {GETS.map(([t, d]) => <div key={t} className="ovcard"><h3>{t}</h3><p>{d}</p></div>)}
        </div>
      </section>

      <section className="ovsec">
        <h2>How it's used</h2>
        <div className="ovgrid ovrow">
          {USES.map(([t, d]) => <div key={t} className="ovcard"><h3>By {t.toLowerCase().startsWith("ai") ? t : t.toLowerCase()}</h3><p>{d}</p></div>)}
        </div>
      </section>

      <section className="ovsec">
        <h2>How you'll know it's working</h2>
        <div className="ovgrid ovrow">
          {MEASURES.map(([t, d]) => <div key={t} className="ovcard"><h3>{t}</h3><p>{d}</p></div>)}
        </div>
      </section>

      <section className="ovsec">
        <h2>Why trust it</h2>
        <div className="ovtrust">
          {TRUST.map(([t, d]) => <div key={t}><strong>{t}.</strong> {d}</div>)}
        </div>
      </section>

    </div>
  );
}
