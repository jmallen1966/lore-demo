// The landing page: what Lore is and what it delivers, for someone new to it, in plain words. Five sections, each a
// header (its title, which links to its detail page, and its headline) over one row of the same cards its detail page
// shows. The cards come from the detail pages' own lists, so they always match; on the Overview they are only shown,
// never clicked: the title is the one way in.
import type { LucideIcon } from "lucide-react";
import { LearnMore, learnTarget } from "./Explain";
import { STEPS } from "./HowItWorks";
import { ITEMS } from "./Deliverables";
import { ROLES } from "./WhoUses";
import { BETTER_HEADLINE, OUTCOMES } from "./Measures";
import { POINTS } from "./Trust";

type Card = { key: string; icons: LucideIcon[]; name: string; line: string; n?: number };

const SECTIONS: { title: string; headline: string; cards: Card[] }[] = [
  { title: "What Lore does",
    headline: "Learn from your past. Keep what your experts know.",
    cards: STEPS.map((s) => ({ key: s.name, icons: s.makesIcons, name: s.name, line: s.line, n: s.n })) },
  { title: "What you get", headline: "What to do, what never to do, and why, each traced to the incidents and the people behind it.",
    cards: ITEMS.map((i) => ({ key: i.id, icons: [i.icon], name: i.title, line: i.line })) },
  { title: "Who uses it", headline: "Your experts teach it once. Everyone else, from new hires to AI assistants, uses it from then on.",
    cards: ROLES.map((r) => ({ key: r.id, icons: [r.icon], name: r.name, line: r.line })) },
  { title: "What gets better",
    headline: BETTER_HEADLINE,
    cards: OUTCOMES.map((o) => ({ key: o.id, icons: [o.icon], name: o.name, line: o.line })) },
  { title: "Why trust it",
    headline: "Built from your own records, checked by your own experts, and proven again with every incident.",
    cards: POINTS.map((p) => ({ key: p.id, icons: [p.icon], name: p.name, line: p.line })) },
];

export default function OverviewScreen() {
  return (
    <div className="ov">
      <header className="ovhero">
        <h1 className="ovheadline">When your expert is off shift, their know-how shouldn't be.</h1>
        <p className="ovproblem ovproblemtop">Lore turns what your team learned the hard way into runbooks and guardrails anyone can follow, person or AI.</p>
      </header>
      <div className="ovwithpanel">
      <LearnMore here="overview" />
      <div className="ovmain">
        {SECTIONS.map((s) => (
          <section key={s.title} className="ovband2">
            <div className="ovbandhead">
              <h2><a href={`#/${learnTarget(s.title)}`}>{s.title} →</a></h2>
              <p>{s.headline}</p>
            </div>
            <ul className="ovrow" style={{ gridTemplateColumns: `repeat(${s.cards.length}, minmax(0, 1fr))` }}>
              {s.cards.map((c) => (
                <li key={c.key} className="dtile ovstatic">
                  <span className="wlmakeicons">{c.icons.map((I, k) => <span key={k} className="wlmakeicon"><I size={24} strokeWidth={1.75} aria-hidden="true" /></span>)}</span>
                  <strong>{c.n && <span className="wlcardnum">{c.n}</span>}{c.n ? " " : ""}{c.name}</strong>
                  <span className="dtilewhat">{c.line}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      </div>
    </div>
  );
}
