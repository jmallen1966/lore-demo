// The landing page: what Lore is and what it delivers, for someone new to it, in plain words. Each section is a short
// teaser (a headline and the names of its items) whose title links to the detail, one click away: How it works, the Virtual
// runbook tab, AI and agents, and Architecture.

// Each section: a headline, its items, and the detail page its title (and the Learn more panel) opens.
type Section = { title: string; headline?: string; items: string[]; numbered?: boolean; panel: string };

const SECTIONS: Section[] = [
  { title: "What Lore does", numbered: true,
    headline: "Gathers your incident records and writes up how your team really works, unwritten rules included.",
    items: ["Gather", "Group", "Synthesize", "Capture the unwritten", "Validate", "Learn, again and again"],
    panel: "how" },
  { title: "What you get",
    headline: "A virtual runbook for each kind of incident.",
    items: ["Playbooks", "Guardrails", "Audit trail", "Pattern library"],
    panel: "runbook" },
  { title: "Who uses it",
    headline: "Everyone who keeps your systems running, people and AI alike.",
    items: ["On-call staff", "AI assistants", "New team members", "Team leads", "New organizations"],
    panel: "how" },
  { title: "How you'll know it's working",
    headline: "Measured in recovery time, in trust you can test, and in know-how that stays when people leave.",
    items: ["Faster recovery", "AI assistants proven on real incidents", "AI assistants you can trust", "More automation, safely", "Know-how captured"],
    panel: "ai" },
  { title: "Why trust it",
    headline: "Every line is traceable, people approve every rule, and Lore says what it doesn't know.",
    items: [],
    panel: "architecture" },
];

export default function OverviewScreen() {
  return (
    <div className="ov">
      <header className="ovhero">
        <p className="ovproblem ovproblemtop">When systems break, your best people know what to do. Most of what they know isn't written down.
          Manuals go stale, people move on, and AI assistants don't know your team's unwritten rules.</p>
      </header>
      <div className="ovwithpanel">
      <nav className="ovpanel" aria-label="Learn more">
        <h2>Learn more</h2>
        <ul>{SECTIONS.map((s) => <li key={s.title}><a href={`#/${s.panel}`}>{s.title}</a></li>)}</ul>
      </nav>
      <div className="ovmain">

      {SECTIONS.map((s) => (
        <section key={s.title} className="ovsec ovteaser">
          <div className="ovrowhead">
            <h2><a href={`#/${s.panel}`} title="Learn more">{s.title} →</a></h2>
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
