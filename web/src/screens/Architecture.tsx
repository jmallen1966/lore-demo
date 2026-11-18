// Architecture: what Lore is built from and how the pieces work together, for technical decision-makers (still
// readable by a non-engineer). One hub diagram: the Machine Data Lake at the centre, Lore's boundary drawn around its
// own parts, the team's tools, people and AI assistants outside it, the AI service on the line. Arrows name what
// moves; dashed is still to come; purple is where people decide. Then the design principles.
import { WithLearnMore } from "./Explain";

type Block = { name: string; text: string; eg?: string; future?: boolean; tab?: string };

const BLOCKS: Block[] = [
  { name: "Your team's tools", text: "Hold the records incidents leave behind.", eg: "e.g., ServiceNow tickets, Splunk ITSI alerts, PagerDuty call-outs, Slack chat" },
  { name: "Connectors", text: "Bring in each incident whole: its ticket, plus the alerts, call-outs and chat it links to.", tab: "ingest" },
  { name: "Machine Data Lake", text: "Keeps everything Lore brings in and makes, in one place.", eg: "e.g., S3 with Apache Iceberg, or Splunk", tab: "lake" },
  { name: "Similarity index", text: "Finds incidents that started the same way. It can be rebuilt from the lake at any time.", eg: "e.g., FalkorDB", tab: "types" },
  { name: "AI models", text: "Summarize incidents, name groups, and write briefs and virtual runbooks.", eg: "An AI service; a model chosen for each job, none required", tab: "runbook" },
  { name: "The app", text: "Shows what Lore wrote, for people to confirm and approve.", tab: "runbook" },
  { name: "Guardrail check", text: "Checks each step an AI assistant proposes against the guardrails, before it acts.", future: true },
  { name: "Live briefing", text: "Gives an assistant the right steps and guardrails mid-incident.", future: true },
  { name: "Pattern library", text: "Keeps proven playbooks, reusable by other teams and organizations.", future: true },
];

const PRINCIPLES: [string, string][] = [
  ["Read-only to your tools", "Lore reads from your systems and never changes them."],
  ["One source of truth for Lore", "Everything Lore brings in and makes is kept in the lake, and anything else, like the similarity index, is rebuilt from it. Every output traces back to its records, and earlier versions are kept, never overwritten."],
  ["Your data stays yours", "The lake sits in your own environment, and the AI service sees only the records each job needs."],
  ["People in charge", "Nothing Lore proposes is in force until a person approves it."],
  ["Guardrails enforced by code, not AI", "The AI drafts guardrails, a person approves them, and the guardrail check, ordinary software, enforces them, so no prompt or argument can talk it out of saying no."],
  ["The right model for each job", "Smaller, faster models for simple work, the strongest for the hard writing, each choice open to change."],
  ["Works with what you have", "The products named are examples, not requirements. Lore fits the tools your team already uses."],
];

function Box({ x, y, w, h, name, eg, kind, tab }: { x: number; y: number; w: number; h: number; name: string; eg?: string;
  kind?: "future" | "accent" | "lake"; tab?: string }) {
  const cls = "dg-box" + (kind === "future" ? " dg-future" : kind === "accent" ? " dg-accentbox" : kind === "lake" ? " dg-lake" : "");
  const body = (
    <g>
      <rect x={x} y={y} width={w} height={h} className={cls} />
      <text x={x + w / 2} y={y + (eg ? h / 2 - 2 : h / 2 + 5)} textAnchor="middle" className="dg-label">{name}</text>
      {eg && <text x={x + w / 2} y={y + h / 2 + 15} textAnchor="middle" className="dg-eg">{eg}</text>}
    </g>
  );
  return tab ? <a href={`#/${tab}`} className="dg-link">{body}</a> : body;
}
const Line = ({ d, cls = "" }: { d: string; cls?: string }) => <path d={d} className={`dg-line ${cls}`} markerEnd="url(#ar-arrow)" />;
const Label = ({ x, y, t, anchor = "middle", cls = "dg-arrowlabel" }: { x: number; y: number; t: string; anchor?: "start" | "middle" | "end"; cls?: string }) =>
  <text x={x} y={y} textAnchor={anchor} className={cls}>{t}</text>;

function Diagram() {
  return (
    <figure className="hiwfig">
      <svg viewBox="0 0 1300 640" role="img" className="hiwsvg arsvg"
        aria-label="Lore's architecture: the Machine Data Lake at the centre. Connectors bring whole incidents in from the team's tools, read-only. The similarity index is built from the lake's fingerprints and feeds the app. The AI models, an outside AI service, read records and write summaries, briefs and virtual runbooks back. People confirm and approve in the app. Still to come: a pattern library and live briefing drawing on approved virtual runbooks, and a guardrail check, fed with approved guardrails, that each step an AI assistant proposes must pass.">
        <defs>
          <marker id="ar-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" className="dg-head" />
          </marker>
        </defs>

        {/* Outside, above: the team's tools; data only ever comes in from them */}
        <Box x={410} y={18} w={500} h={62} name="Your team's tools" eg="e.g., ServiceNow · Splunk ITSI · PagerDuty · Slack" />

        {/* Lore's boundary */}
        <rect x={130} y={110} width={1020} height={420} className="ar-boundary" />
        <Label x={148} y={134} t="Lore" anchor="start" cls="ar-boundarylabel" />

        <Line d="M660,80 V128" />
        <Box x={560} y={130} w={200} h={46} name="Connectors" tab="ingest" />
        <Line d="M660,176 V226" />
        <Label x={670} y={206} t="whole incidents" anchor="start" />

        {/* The hub */}
        <Box x={420} y={230} w={540} h={90} name="Machine Data Lake" eg="e.g., S3 with Apache Iceberg, or Splunk" kind="lake" tab="lake" />

        {/* Left: the similarity index, built from the lake, feeding the app */}
        <Box x={160} y={240} w={170} h={70} name="Similarity index" eg="e.g., FalkorDB" tab="types" />
        <Line d="M420,275 H334" />
        <Label x={377} y={266} t="fingerprints" />
        <Line d="M245,310 V398" />
        <Label x={237} y={350} t="incidents that" anchor="end" />
        <Label x={237} y={365} t="started alike" anchor="end" />

        {/* Right, on the boundary: the AI service */}
        <Box x={1070} y={240} w={160} h={70} name="AI models" eg="an AI service" tab="runbook" />
        <Line d="M960,262 H1066" />
        <Label x={1013} y={254} t="records" />
        <Line d="M1070,290 H964" />
        <Label x={1013} y={308} t="summaries, briefs," />
        <Label x={1013} y={322} t="virtual runbooks" />

        {/* Bottom band: the app, where people decide, and the parts still to come */}
        <Box x={200} y={400} w={300} h={50} name="The app" kind="accent" tab="runbook" />
        <Line d="M440,320 V398" />
        <Label x={432} y={360} t="drafts for review" anchor="end" />
        <Line d="M470,400 V324" />
        <Label x={478} y={360} t="decisions" anchor="start" />

        <path d="M690,320 V365 M610,365 H770" className="dg-line" />
        <Line d="M610,365 V398" />
        <Line d="M770,365 V398" />
        <Label x={698} y={344} t="approved virtual runbooks" anchor="start" />
        <Box x={540} y={400} w={140} h={50} name="Pattern library" kind="future" />
        <Box x={700} y={400} w={140} h={50} name="Live briefing" kind="future" />

        <Line d="M940,320 V398" />
        <Label x={948} y={362} t="approved guardrails" anchor="start" />
        <Box x={880} y={400} w={180} h={50} name="Guardrail check" kind="future" />

        {/* Outside, below: people and AI assistants */}
        <Box x={250} y={560} w={200} h={46} name="People" kind="accent" />
        <path d="M350,450 V556" className="dg-line ar-accentline" markerEnd="url(#ar-arrow)" markerStart="url(#ar-arrow)" />
        <Label x={360} y={510} t="confirm and approve" anchor="start" cls="dg-accent" />

        <Box x={740} y={560} w={330} h={46} name="AI assistants" />
        <path d="M770,450 V556" className="dg-line dg-loop" markerEnd="url(#ar-arrow)" />
        <Label x={762} y={500} t="steps and guardrails," anchor="end" />
        <Label x={762} y={514} t="mid-incident" anchor="end" />
        <path d="M980,556 V454" className="dg-line dg-loop" markerEnd="url(#ar-arrow)" />
        <Label x={988} y={508} t="each proposed step" anchor="start" />
      </svg>
      <figcaption className="arkey"><span className="arkeydash" /> still to come <span className="arkeypurple" /> where people decide</figcaption>
    </figure>
  );
}

export default function ArchitectureScreen() {
  return (
    <WithLearnMore here="architecture" title="Why trust it"
      intro="Every line is traceable, people approve every rule, and Lore says what it doesn't know.">
    <div className="hiw">
      <p className="ailead">What Lore is built from, where your data lives, and how the pieces work together.</p>
      <Diagram />
      <dl className="arblocks">
        {BLOCKS.map((b) => (
          <div key={b.name} className={b.future ? "future" : ""}>
            <dt>{b.tab ? <a href={`#/${b.tab}`}>{b.name}</a> : b.name}{b.future && <span className="artag">still to come</span>}</dt>
            <dd>{b.text}{b.eg && <span className="areg">{b.eg}</span>}</dd>
          </div>
        ))}
      </dl>
      <section className="arsec">
        <h2>Design principles</h2>
        <div className="arprinciples">
          {PRINCIPLES.map(([t, d]) => <div key={t}><strong>{t}</strong><p>{d}</p></div>)}
        </div>
      </section>
    </div>
    </WithLearnMore>
  );
}
