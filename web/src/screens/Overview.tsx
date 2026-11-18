// The landing page: what Lore is and what it delivers, for someone new to it, in plain words. Each section is a short
// teaser (a headline, the names of its items, a link) and the detail lives one click away: How it works, the Virtual
// runbook tab, AI and agents, and Architecture.

// The Learn more panel beside the header: quick links to every detail page, alongside the links in each section.
const QUICK: [string, string][] = [
  ["How it works", "how"],
  ["Architecture", "architecture"],
  ["AI and agents", "ai"],
  ["See a virtual runbook", "runbook"],
];

type Section = { title: string; headline?: string; items: string[]; links: [string, string][]; numbered?: boolean };

const SECTIONS: Section[] = [
  { title: "What Lore does", numbered: true,
    headline: "Lore gathers your incident records, groups them, and writes up how your team really works, including the unwritten rules.",
    items: ["Gather", "Group", "Synthesize", "Capture the unwritten", "Validate", "Learn, again and again"],
    links: [["How it works", "how"]] },
  { title: "What you get",
    headline: "A virtual runbook for each kind of incident.",
    items: ["Playbooks", "Guardrails", "Audit trail", "Pattern library"],
    links: [["See a virtual runbook", "runbook"]] },
  { title: "Who uses it",
    headline: "On-call staff, AI assistants, new team members, team leads and new organizations.",
    items: [],
    links: [["How it works", "how"], ["AI and agents", "ai"]] },
  { title: "How you'll know it's working",
    items: ["Faster recovery", "AI assistants proven on real incidents", "AI assistants you can trust", "More automation, safely", "Know-how captured"],
    links: [["How it works", "how"], ["AI and agents", "ai"]] },
  { title: "Why trust it",
    headline: "Every line is traceable, people approve every rule, and Lore says what it doesn't know.",
    items: [],
    links: [["Architecture", "architecture"]] },
];

export default function OverviewScreen() {
  return (
    <div className="ov">
      <header className="ovhero">
        <div>
          <h1>Lore</h1>
          <p className="ovtag">Your team's incident know-how, captured, checked and put to work.</p>
          <p className="ovproblem">When systems break, your best people know what to do. Most of what they know isn't written down.
            Manuals go stale, people move on, and AI assistants don't know your team's unwritten rules.</p>
        </div>
        <nav className="ovpanel" aria-label="Learn more">
          <h2>Learn more</h2>
          <ul>{QUICK.map(([t, id]) => <li key={id}><a href={`#/${id}`}>{t} →</a></li>)}</ul>
        </nav>
      </header>

      {SECTIONS.map((s) => (
        <section key={s.title} className="ovsec ovteaser">
          <h2>{s.title}</h2>
          <div>
            {s.headline && <p className="ovhead2">{s.headline}</p>}
            {s.items.length > 0 && (
              <ul className={"ovchips" + (s.numbered ? " numbered" : "")}>
                {s.items.map((i, n) => <li key={i}>{s.numbered && <span className="ovn">{n + 1}</span>}{i}</li>)}
              </ul>
            )}
            <div className="ovlinks">{s.links.map(([t, id]) => <a key={id} href={`#/${id}`}>{t} →</a>)}</div>
          </div>
        </section>
      ))}
    </div>
  );
}
