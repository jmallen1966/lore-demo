// How it works: the journey the information takes, for a lay reader. One diagram read left to right (four sources
// become one incident; many incidents become a group; a group gives one brief; a brief gives three parts; new
// incidents loop back), with the explanations as numbered captions underneath. Purple marks where people decide.
// Each stage links to the tab where it happens.
import { ExplainPath } from "./Explain";

type Caption = { n: number; title: string; tags: string; text: string; parts?: [string, string][]; after?: string; tab?: string };

const CAPTIONS: Caption[] = [
  { n: 1, title: "The sources", tags: "Gather", tab: "lake",
    text: "Every incident leaves records in four places. Monitoring raises the alert, the ticket is the official record, call-outs show who was called, and chat holds what people said and decided." },
  { n: 2, title: "One incident", tags: "Gather", tab: "ingest",
    text: "Lore starts from the ticket and follows its links to the matching alert, call-out and chat, so Lore has the whole story of each incident." },
  { n: 3, title: "A summary", tags: "Gather", tab: "ingest",
    text: "Lore writes a short summary of each incident, linked to its records. It also notes how the incident started, so it can be compared with others." },
  { n: 4, title: "A group", tags: "Group", tab: "types",
    text: "Lore puts incidents that started the same way side by side, and a person decides which belong in the group." },
  { n: 5, title: "The brief", tags: "Synthesize", tab: "types",
    text: "Lore reads every summary in the group and writes one brief: what these incidents show together." },
  { n: 6, title: "The virtual runbook", tags: "Synthesize · Capture the unwritten · Validate", tab: "runbook",
    text: "From the brief, Lore writes three parts, in order:",
    parts: [["Guardrails", "what never to do, and what needs approval first."],
            ["Playbook", "what to check, how to find the cause, what to do."],
            ["Audit", "checks both against the records and lists what to ask the people who were there."]],
    after: "Guardrails come first because the playbook must stay within them." },
  { n: 7, title: "New incidents", tags: "Learn again and again",
    text: "Each new incident joins its group, and the brief and virtual runbook are rewritten. The playbook sharpens, and over time the pattern library grows." },
];

// The diagram, drawn on one grid: the main line runs at y = 138.
const Y = 138;
function Node({ x, y, w, h, label, n, accent }: { x: number; y: number; w: number; h: number; label: string; n?: number; accent?: boolean }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} className={accent ? "dg-box dg-accentbox" : "dg-box"} />
      {n && <text x={x + 10} y={y + 17} className="dg-n">{n}</text>}
      <text x={x + w / 2} y={y + h / 2 + 5} textAnchor="middle" className="dg-label">{label}</text>
    </g>
  );
}
function Arrow({ d, label, lx, ly }: { d: string; label?: string[]; lx?: number; ly?: number }) {
  return (
    <g>
      <path d={d} className="dg-line" markerEnd="url(#dg-arrow)" />
      {label && label.map((l, i) => <text key={i} x={lx} y={(ly || 0) + i * 15} textAnchor="middle" className="dg-arrowlabel">{l}</text>)}
    </g>
  );
}
const Link = ({ tab, children }: { tab: string; children: React.ReactNode }) =>
  <a href={`#/${tab}`} className="dg-link">{children}</a>;

function Diagram() {
  const sources = ["Monitoring", "Ticket", "On-call call-outs", "Chat"];
  return (
    <figure className="hiwfig">
      <svg viewBox="0 0 1390 330" role="img" className="hiwsvg"
        aria-label="Four sources become one incident; each incident gets a summary; incidents that started alike form a group a person confirms; the group gives one brief; the brief gives three parts: guardrails, playbook and audit; new incidents loop back to the start.">
        <defs>
          <marker id="dg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="dg-head" />
          </marker>
        </defs>

        {/* 1. The sources, converging on one incident */}
        <Link tab="lake">
          <text x={85} y={26} textAnchor="middle" className="dg-title">The sources</text>
          {sources.map((s, i) => <Node key={s} x={10} y={40 + i * 52} w={150} h={40} label={s} />)}
        </Link>
        {sources.map((s, i) => <path key={s} d={`M160,${60 + i * 52} C210,${60 + i * 52} 220,${Y} 256,${Y}`} className="dg-line" markerEnd={i === 1 ? "url(#dg-arrow)" : undefined} />)}
        <text x={210} y={262} textAnchor="middle" className="dg-arrowlabel">follows the</text>
        <text x={210} y={277} textAnchor="middle" className="dg-arrowlabel">ticket's links</text>

        {/* 2. One incident, then 3. a summary of each */}
        <Link tab="ingest">
          <Node x={260} y={Y - 28} w={130} h={56} label="One incident" n={2} />
          <rect x={462} y={Y - 40} width={130} height={56} className="dg-box dg-back" />
          <rect x={456} y={Y - 34} width={130} height={56} className="dg-box dg-back" />
          <Node x={450} y={Y - 28} w={130} h={56} label="A summary" n={3} />
          <text x={521} y={Y + 48} textAnchor="middle" className="dg-arrowlabel">one for each incident</text>
        </Link>
        <Arrow d={`M390,${Y} L446,${Y}`} />

        {/* 4. A group, which a person confirms */}
        <Arrow d={`M592,${Y} L676,${Y}`} label={["compares how", "each one started"]} lx={634} ly={Y - 24} />
        <Link tab="types">
          <rect x={680} y={Y - 50} width={140} height={100} className="dg-box dg-accentbox" />
          <text x={692} y={Y - 33} className="dg-n">4</text>
          <text x={750} y={Y - 30} textAnchor="middle" className="dg-label">A group</text>
          {[0, 1, 2].map((i) => <rect key={i} x={702} y={Y - 14 + i * 18} width={96} height={12} className="dg-mini" />)}
          <text x={750} y={Y + 72} textAnchor="middle" className="dg-accent">a person confirms</text>
          <text x={750} y={Y + 87} textAnchor="middle" className="dg-accent">the group</text>

          {/* 5. The brief */}
          <path d={`M906,${Y - 30} h86 l18,18 v42 h-104 z M992,${Y - 30} v18 h18`} className="dg-box dg-doc" />
          <text x={918} y={Y - 13} className="dg-n">5</text>
          <text x={958} y={Y + 12} textAnchor="middle" className="dg-label">The brief</text>
        </Link>
        <Arrow d={`M820,${Y} L902,${Y}`} label={["reads every", "summary"]} lx={862} ly={Y - 24} />

        {/* 6. The virtual runbook: three parts */}
        <Arrow d={`M1010,${Y} L1086,${Y}`} label={["writes three", "parts, in order"]} lx={1048} ly={Y - 24} />
        <Link tab="runbook">
          <text x={1170} y={46} textAnchor="middle" className="dg-title">6 · The virtual runbook</text>
          <path d={`M1094,62 h-8 v172 h8`} className="dg-line" />
          <Node x={1100} y={62} w={170} h={44} label="Guardrails" accent />
          <Node x={1100} y={126} w={170} h={44} label="Playbook" />
          <Node x={1100} y={190} w={170} h={44} label="Audit" />
          <text x={1330} y={80} textAnchor="middle" className="dg-accent">a person approves</text>
          <text x={1330} y={95} textAnchor="middle" className="dg-accent">each guardrail</text>
        </Link>

        {/* 7. New incidents loop back to the start */}
        <path d={`M1185,234 V300 H85 V250`} className="dg-line dg-loop" markerEnd="url(#dg-arrow)" />
        <text x={640} y={294} textAnchor="middle" className="dg-arrowlabel">7 · new incidents</text>
      </svg>
    </figure>
  );
}

// Moved here from the Overview, which now shows only their names.
const USES: [string, string][] = [
  ["On-call staff", "Follow the playbook, and know what not to touch."],
  ["New team members", "Learn how the team really works, not just the manual."],
  ["Team leads", "See where practice differs from the manual, and what's never been written down."],
  ["New organizations", "Compare their practice with proven patterns, and build on them."],
];
const MEASURES: [string, string][] = [
  ["Faster recovery", "Repeat incidents fixed sooner, starting from a proven playbook."],
  ["Know-how captured", "More kinds of incident with an approved playbook, fewer rules living only in people's heads."],
];

export default function HowItWorksScreen() {
  return (
    <div className="hiw">
      <ExplainPath here="how" />
      <h1>How it works</h1>
      <p className="lede compact">How Lore turns the records past incidents leave behind into a virtual runbook your team can use.</p>
      <Diagram />
      <ol className="hiwcaps">
        {CAPTIONS.map((c) => (
          <li key={c.n}>
            <div className="hiwhead"><span className="hiwn">{c.n}</span><strong>{c.title}</strong></div>
            <div className="hiwtags">{c.tags}</div>
            <p>{c.text}</p>
            {c.parts && <ul>{c.parts.map(([t, d]) => <li key={t}><strong>{t}:</strong> {d}</li>)}</ul>}
            {c.after && <p>{c.after}</p>}
            {c.tab && <a href={`#/${c.tab}`} className="hiwsee">See it →</a>}
          </li>
        ))}
      </ol>
      <section className="arsec">
        <h2>Who uses it</h2>
        <dl className="aikeeps">{USES.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        <p className="ainote">For AI assistants, see <a href="#/ai">AI and agents</a>.</p>
      </section>
      <section className="arsec">
        <h2>How you'll know it's working</h2>
        <dl className="aikeeps">{MEASURES.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
      </section>
    </div>
  );
}
