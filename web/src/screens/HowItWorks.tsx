// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's six steps. One
// diagram with almost no words: each step drawn as a small picture of what it does, on one line read left to right,
// with the loop of new incidents running back underneath. Purple marks where people decide. Each step's explanation
// sits in a column directly beneath its picture.
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; text: string[]; passes: string };

const STEPS: Step[] = [
  { n: 1, name: "Gather", passes: "summaries",
    text: ["Lore collects the records an incident leaves in four places: monitoring, the ticket, on-call call-outs and chat.",
           "It follows the ticket's links to piece each incident together, then writes a summary and notes how it started."] },
  { n: 2, name: "Group", passes: "a group",
    text: ["Lore puts incidents that started the same way side by side.",
           "A person confirms which belong together."] },
  { n: 3, name: "Synthesize", passes: "a brief and a playbook",
    text: ["Lore reads every summary in the group and writes one brief of what they show together.",
           "From the brief it writes the playbook: what to check, how to find the cause, what to do."] },
  { n: 4, name: "Capture the unwritten", passes: "guardrails",
    text: ["From the same brief, Lore draws out the team's unwritten rules: what never to do, and what needs approval first.",
           "It drafts these before the playbook, so the playbook stays within them."] },
  { n: 5, name: "Validate", passes: "an approved virtual runbook",
    text: ["An audit checks the playbook and guardrails against the records and lists what's still unknown.",
           "A person reviews and approves each part."] },
  { n: 6, name: "Learn, again and again", passes: "back to the start",
    text: ["Each new incident joins its group, and steps 3 to 5 run again.",
           "The playbook sharpens, and over time the pattern library grows."] },
];

// The drawing: six columns of 200 on one line; each picture centred on its column at the line's height.
const CY = 92;
const cx = (i: number) => 100 + i * 200;

function Doc({ x, y, w, h, lines = 3 }: { x: number; y: number; w: number; h: number; lines?: number }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={3} className="wl-doc" />
      {Array.from({ length: lines }, (_, k) => <line key={k} x1={x + 7} x2={x + w - 7 - (k === lines - 1 ? 8 : 0)} y1={y + 11 + k * 9} y2={y + 11 + k * 9} className="wl-ink" />)}
    </g>
  );
}
function Person({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g className="wl-person">
      <circle cx={x} cy={y} r={6 * s} />
      <path d={`M${x - 11 * s},${y + 22 * s} Q${x},${y + 4 * s} ${x + 11 * s},${y + 22 * s}`} />
    </g>
  );
}

function Gather({ x }: { x: number }) {   // four sources become one incident
  const ys = [-45, -18, 9, 36];
  return (
    <g>
      {ys.map((dy) => <rect key={dy} x={x - 72} y={CY + dy - 7} width={16} height={14} rx={3} className="wl-src" />)}
      {ys.map((dy) => <path key={dy} d={`M${x - 56},${CY + dy} C${x - 30},${CY + dy} ${x - 26},${CY} ${x - 4},${CY}`} className="wl-thin" />)}
      <Doc x={x + 2} y={CY - 28} w={44} h={56} />
    </g>
  );
}
function Group({ x }: { x: number }) {    // incidents that started alike, gathered; a person confirms
  const inside = [[-14, -12], [8, -16], [-4, 4], [16, 6], [-16, 18]];
  const outside = [[-58, -30], [52, -34], [-54, 30], [56, 24]];
  return (
    <g>
      {outside.map(([dx, dy], k) => <circle key={k} cx={x + dx} cy={CY + dy} r={5} className="wl-dotfaint" />)}
      <circle cx={x} cy={CY} r={36} className="wl-ring" />
      {inside.map(([dx, dy], k) => <circle key={k} cx={x + dx} cy={CY + dy} r={5.5} className="wl-dot" />)}
      <Person x={x + 44} y={CY + 26} s={0.8} />
    </g>
  );
}
function Synthesize({ x }: { x: number }) {  // many summaries become one brief, then a playbook
  return (
    <g>
      {[0, 1, 2].map((k) => <rect key={k} x={x - 74 + k * 5} y={CY - 30 + k * 5} width={26} height={34} rx={2} className="wl-doc wl-back" />)}
      <path d={`M${x - 36},${CY} H${x - 22}`} className="wl-thin" markerEnd="url(#wl-arrow)" />
      <Doc x={x - 18} y={CY - 30} w={34} h={60} lines={4} />
      <path d={`M${x + 20},${CY} H${x + 30}`} className="wl-thin" markerEnd="url(#wl-arrow)" />
      <rect x={x + 34} y={CY - 30} width={40} height={60} rx={3} className="wl-doc" />
      {[0, 1, 2].map((k) => <g key={k}>
        <path d={`M${x + 40},${CY - 15 + k * 15} l4,4 l7,-8`} className="wl-check" />
        <line x1={x + 55} x2={x + 68} y1={CY - 13 + k * 15} y2={CY - 13 + k * 15} className="wl-ink" />
      </g>)}
    </g>
  );
}
function Capture({ x }: { x: number }) {  // what people said becomes guardrails
  return (
    <g>
      <path d={`M${x - 72},${CY - 30} h40 a6,6 0 0 1 6,6 v20 a6,6 0 0 1 -6,6 h-24 l-10,10 v-10 h-6 a6,6 0 0 1 -6,-6 v-20 a6,6 0 0 1 6,-6 z`} className="wl-doc" />
      {[0, 1, 2].map((k) => <circle key={k} cx={x - 62 + k * 10} cy={CY - 16} r={2.2} className="wl-fill" />)}
      <path d={`M${x - 18},${CY - 6} H${x - 4}`} className="wl-thin" markerEnd="url(#wl-arrow)" />
      <path d={`M${x + 28},${CY - 36} L${x + 58},${CY - 25} V${CY + 2} Q${x + 58},${CY + 30} ${x + 28},${CY + 40} Q${x - 2},${CY + 30} ${x - 2},${CY + 2} V${CY - 25} Z`} className="wl-shield" />
      <line x1={x + 12} x2={x + 44} y1={CY - 2} y2={CY - 2} className="wl-bar" />
      <line x1={x + 12} x2={x + 44} y1={CY + 12} y2={CY + 12} className="wl-bar" />
    </g>
  );
}
function Validate({ x }: { x: number }) {  // the audit checks against the records; a person approves
  return (
    <g>
      <Doc x={x - 66} y={CY - 32} w={44} h={60} lines={4} />
      <circle cx={x - 26} cy={CY + 10} r={15} className="wl-lens" />
      <line x1={x - 15} y1={CY + 21} x2={x - 4} y2={CY + 32} className="wl-handle" />
      <Person x={x + 36} y={CY - 18} s={1.15} />
      <path d={`M${x + 22},${CY + 22} l7,7 l13,-15`} className="wl-check wl-checkaccent" />
    </g>
  );
}
function Learn({ x }: { x: number }) {  // the cycle runs again; the pattern library grows
  return (
    <g>
      <path d={`M${x - 18},${CY - 32} A32,32 0 1 0 ${x + 12},${CY - 14}`} className="wl-cycle" markerEnd="url(#wl-arrow)" />
      <circle cx={x - 22} cy={CY} r={6} className="wl-fill" />
      {[18, 30, 44].map((h, k) => <rect key={k} x={x + 30 + k * 13} y={CY + 30 - h} width={9} height={h} rx={2} className="wl-bar2" />)}
    </g>
  );
}
const GLYPHS = [Gather, Group, Synthesize, Capture, Validate, Learn];

function Diagram() {
  return (
    <figure className="wlfig">
      <svg viewBox="0 0 1200 262" role="img" className="wlsvg"
        aria-label="The six steps, left to right: Gather, where four sources become one incident; Group, where incidents that started alike are gathered and a person confirms them; Synthesize, where the summaries become one brief and then a playbook; Capture the unwritten, where what people said becomes guardrails; Validate, where an audit checks everything and a person approves; and Learn, again and again, where each new incident runs the cycle again and the pattern library grows. New incidents loop back to the start.">
        <defs>
          <marker id="wl-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="wl-head" />
          </marker>
        </defs>
        {STEPS.slice(0, -1).map((_, i) => <path key={i} d={`M${cx(i) + 76},${CY} H${cx(i + 1) - 82}`} className="wl-flow" markerEnd="url(#wl-arrow)" />)}
        {GLYPHS.map((G, i) => <G key={i} x={cx(i)} />)}
        {STEPS.map((s, i) => (
          <g key={s.n}>
            <circle cx={cx(i)} cy={170} r={13} className="wl-num" />
            <text x={cx(i)} y={175} textAnchor="middle" className="wl-numtext">{s.n}</text>
            <text x={cx(i)} y={204} textAnchor="middle" className="wl-name">{s.name}</text>
          </g>
        ))}
        <path d={`M${cx(5)},218 V246 H${cx(0)} V222`} className="wl-loop" markerEnd="url(#wl-arrow)" />
        <text x={600} y={241} textAnchor="middle" className="wl-looptext">new incidents</text>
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
      <ol className="wlsteps">
        {STEPS.map((s) => (
          <li key={s.n}>
            <div className="wlhead"><span className="wlnum">{s.n}</span><strong>{s.name}</strong></div>
            {s.text.map((p, k) => <p key={k}>{p}</p>)}
            <div className="wlpasses">Passes on: {s.passes}</div>
          </li>
        ))}
      </ol>
    </div>
    </WithLearnMore>
  );
}
