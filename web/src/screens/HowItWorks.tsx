// What Lore does (its page id stays "how"): the journey the information takes, for a lay reader. One diagram read left to right (four sources
// become one incident; many incidents become a group; a group gives one brief; a brief gives three parts; new
// incidents loop back), with the explanations as numbered captions underneath. Purple marks where people decide.
import { WithLearnMore } from "./Explain";

type Caption = { n: number; title: string; tags: string; text: string; parts?: [string, string][]; after?: string };

const CAPTIONS: Caption[] = [
  { n: 1, title: "The sources", tags: "Gather",
    text: "Every incident leaves records in four places. Monitoring raises the alert, the ticket is the official record, call-outs show who was called, and chat holds what people said and decided." },
  { n: 2, title: "One incident", tags: "Gather",
    text: "Lore starts from the ticket and follows its links to the matching alert, call-out and chat, so Lore has the whole story of each incident." },
  { n: 3, title: "A summary", tags: "Gather",
    text: "Lore writes a short summary of each incident, linked to its records. It also notes how the incident started, so it can be compared with others." },
  { n: 4, title: "A group", tags: "Group",
    text: "Lore puts incidents that started the same way side by side, and a person decides which belong in the group." },
  { n: 5, title: "The brief", tags: "Synthesize",
    text: "Lore reads every summary in the group and writes one brief: what these incidents show together." },
  { n: 6, title: "The virtual runbook", tags: "Synthesize · Capture the unwritten · Validate",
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
function Node({ x, y, w, h, label, accent }: { x: number; y: number; w: number; h: number; label: string; accent?: boolean }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} className={accent ? "dg-box dg-accentbox" : "dg-box"} />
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
// One of the Overview's steps: its number and name, over a bracket spanning the stages it covers. A second step over
// the same stages takes the row above.
function Step({ x1, x2, n, label, row = 0 }: { x1: number; x2: number; n: number; label: string; row?: number }) {
  const y = 52 - row * 24;
  return (
    <g>
      {!row && <path d={`M${x1},${y + 8} V${y} H${x2} V${y + 8}`} className="dg-bracket" />}
      <circle cx={(x1 + x2) / 2 - label.length * 3.6 - 14} cy={y - 10} r={9} className="dg-stepdot" />
      <text x={(x1 + x2) / 2 - label.length * 3.6 - 14} y={y - 6} textAnchor="middle" className="dg-stepnum">{n}</text>
      <text x={(x1 + x2) / 2 - label.length * 3.6} y={y - 5} className="dg-steplabel">{label}</text>
    </g>
  );
}

function Diagram() {
  const sources = ["Monitoring", "Ticket", "On-call call-outs", "Chat"];
  return (
    <figure className="hiwfig">
      <svg viewBox="0 0 1530 400" role="img" className="hiwsvg"
        aria-label="Across the top, the Overview's six steps, the last of them over a person at the end: Gather, Group, Synthesize, Capture the unwritten, Validate, Learn again and again. Below them, four sources become one incident; each incident gets a summary; incidents that started alike form a group a person confirms; the group gives one brief; the brief gives three parts: guardrails, playbook and audit, which a person reviews and approves; new incidents loop back to the start.">
        <defs>
          <marker id="dg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="dg-head" />
          </marker>
        </defs>

        {/* The Overview's six steps across the top, each over the stages it covers */}
        <Step x1={10} x2={592} n={1} label="Gather" />
        <Step x1={680} x2={820} n={2} label="Group" />
        <Step x1={906} x2={1010} n={3} label="Synthesize" />
        <Step x1={1086} x2={1270} n={4} label="Capture the unwritten" />
        <Step x1={1390} x2={1510} n={5} label="Validate" />
        <g transform="translate(0, 70)">
        {/* 1. The sources, converging on one incident */}
        <g>
          <text x={85} y={26} textAnchor="middle" className="dg-title">The sources</text>
          {sources.map((s, i) => <Node key={s} x={10} y={40 + i * 52} w={150} h={40} label={s} />)}
        </g>
        {sources.map((s, i) => <path key={s} d={`M160,${60 + i * 52} C210,${60 + i * 52} 220,${Y} 256,${Y}`} className="dg-line" markerEnd={i === 1 ? "url(#dg-arrow)" : undefined} />)}
        <text x={210} y={262} textAnchor="middle" className="dg-arrowlabel">follows the</text>
        <text x={210} y={277} textAnchor="middle" className="dg-arrowlabel">ticket's links</text>

        {/* 2. One incident, then 3. a summary of each */}
        <g>
          <Node x={260} y={Y - 28} w={130} h={56} label="One incident" />
          <rect x={462} y={Y - 40} width={130} height={56} className="dg-box dg-back" />
          <rect x={456} y={Y - 34} width={130} height={56} className="dg-box dg-back" />
          <Node x={450} y={Y - 28} w={130} h={56} label="A summary" />
          <text x={521} y={Y + 48} textAnchor="middle" className="dg-arrowlabel">one for each incident</text>
        </g>
        <Arrow d={`M390,${Y} L446,${Y}`} />

        {/* 4. A group, which a person confirms */}
        <Arrow d={`M592,${Y} L676,${Y}`} label={["compares how", "each one started"]} lx={634} ly={Y - 24} />
        <g>
          <rect x={680} y={Y - 50} width={140} height={100} className="dg-box dg-accentbox" />
          <text x={750} y={Y - 30} textAnchor="middle" className="dg-label">A group</text>
          {[0, 1, 2].map((i) => <rect key={i} x={702} y={Y - 14 + i * 18} width={96} height={12} className="dg-mini" />)}
          <text x={750} y={Y + 72} textAnchor="middle" className="dg-accent">a person confirms</text>
          <text x={750} y={Y + 87} textAnchor="middle" className="dg-accent">the group</text>

          {/* 5. The brief */}
          <path d={`M906,${Y - 30} h86 l18,18 v42 h-104 z M992,${Y - 30} v18 h18`} className="dg-box dg-doc" />
          <text x={958} y={Y + 12} textAnchor="middle" className="dg-label">The brief</text>
        </g>
        <Arrow d={`M820,${Y} L902,${Y}`} label={["reads every", "summary"]} lx={862} ly={Y - 24} />

        {/* 6. The virtual runbook: three parts */}
        <Arrow d={`M1010,${Y} L1086,${Y}`} label={["writes three", "parts, in order"]} lx={1048} ly={Y - 24} />
        <g>
          <text x={1170} y={46} textAnchor="middle" className="dg-title">The virtual runbook</text>
          <path d={`M1094,62 h-8 v172 h8`} className="dg-line" />
          <Node x={1100} y={62} w={170} h={44} label="Guardrails" accent />
          <Node x={1100} y={126} w={170} h={44} label="Playbook" />
          <Node x={1100} y={190} w={170} h={44} label="Audit" />
          {/* 5. A person at the end validates the three parts */}
          {[84, 148, 212].map((y) => <path key={y} d={`M1270,${y} C1330,${y} 1350,${Y + 10} 1400,${Y + 10}`} className="dg-line" />)}
          <path d={`M1400,${Y + 10} H1418`} className="dg-line" markerEnd="url(#dg-arrow)" />
          <g className="dg-person">
            <circle cx={1450} cy={Y - 22} r={14} />
            <path d={`M1450,${Y - 8} V${Y + 34} M1426,${Y + 8} H1474 M1450,${Y + 34} L1432,${Y + 66} M1450,${Y + 34} L1468,${Y + 66}`} />
          </g>
          <text x={1450} y={Y + 92} textAnchor="middle" className="dg-accent">a person reviews</text>
          <text x={1450} y={Y + 107} textAnchor="middle" className="dg-accent">and approves each part</text>
        </g>

        {/* 7. New incidents loop back to the start */}
        <path d={`M1185,234 V300 H85 V250`} className="dg-line dg-loop" markerEnd="url(#dg-arrow)" />
        <text x={640} y={294} textAnchor="middle" className="dg-steplabel">6 · Learn, again and again: new incidents</text>
        </g>
      </svg>
    </figure>
  );
}

export default function HowItWorksScreen() {
  return (
    <WithLearnMore here="how" title="What Lore does"
      intro="Lore gathers your incident records and writes up how your team really works, unwritten rules included.">
    <div className="hiw">
      <Diagram />
      <ol className="hiwcaps">
        {CAPTIONS.map((c) => (
          <li key={c.n}>
            <div className="hiwhead"><strong>{c.title}</strong></div>
            <div className="hiwtags">{c.tags}</div>
            <p>{c.text}</p>
            {c.parts && <ul>{c.parts.map(([t, d]) => <li key={t}><strong>{t}:</strong> {d}</li>)}</ul>}
            {c.after && <p>{c.after}</p>}
          </li>
        ))}
      </ol>
    </div>
    </WithLearnMore>
  );
}
