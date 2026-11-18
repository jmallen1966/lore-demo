// The landing page: what Lore is and what it delivers, for someone new to it, in plain words. Each section is a short
// teaser (a headline and the names of its items) whose title links to the detail, one click away: How it works, the Virtual
// runbook tab, AI and agents, and Architecture.

import { LearnMore, learnTarget } from "./Explain";

// Each section: a headline and its items; its title opens the same detail page as the Learn more panel.
type Section = { title: string; headline?: string; items: string[]; numbered?: boolean };

const SECTIONS: Section[] = [
  { title: "What Lore does", numbered: true,
    headline: "Lore gathers your incident records and writes up how your team really works, unwritten rules included.",
    items: ["Gather", "Group", "Synthesize", "Capture the unwritten", "Validate", "Learn, again and again"] },
  { title: "What you get",
    headline: "A virtual runbook for each kind of incident.",
    items: ["Playbooks", "Guardrails", "Audit trail", "Pattern library"] },
  { title: "Who uses it",
    headline: "Everyone who keeps your systems running, people and AI alike.",
    items: ["On-call staff", "AI assistants", "New team members", "Team leads", "New organizations"] },
  { title: "How you'll know it's working",
    headline: "Measured in recovery time, in trust you can test, and in know-how that stays when people leave.",
    items: ["Faster recovery", "AI assistants proven on real incidents", "AI assistants you can trust", "More automation, safely", "Know-how captured"] },
  { title: "Why trust it",
    headline: "Every line is traceable, people approve every rule, and Lore says what it doesn't know.",
    items: [] },
];

export default function OverviewScreen() {
  return (
    <div className="ov">
      <header className="ovhero">
        <p className="ovproblem ovproblemtop">When systems break, your best people know what to do. Most of what they know isn't written down.
          Manuals go stale, people move on, and AI assistants don't know your team's unwritten rules.</p>
      </header>
      <div className="ovwithpanel">
      <LearnMore here="overview" />
      <div className="ovmain">

      {SECTIONS.map((s) => (
        <section key={s.title} className="ovsec ovteaser">
          <div className="ovrowhead">
            <h2><a href={`#/${learnTarget(s.title)}`} title="Learn more">{s.title} →</a></h2>
            {s.headline && <p className="ovsub">{s.headline}</p>}
          </div>
          <div>
            {s.items.length > 0 && (
              <ul className={"ovchips" + (s.numbered ? " numbered" : "")}>
                {s.items.map((i, n) => <li key={i}>{s.numbered && <span className="ovn">{n + 1}</span>}{i}</li>)}
              </ul>
            )}
          </div>
        </section>
      ))}
      </div>
      </div>
    </div>
  );
}
