// Architecture (#/architecture): how Lore is built, as one picture of clickable boxes. Each box shows only its name;
// clicking it opens a callout with what it does and, where it helps, examples. Lore's boundary is drawn around its own
// parts; the team's tools, people and agents sit outside it, and the AI service on its edge.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

const BOXES: MapBox[] = [
  { id: "tools", label: "Your team's tools", x: 350, y: 18, w: 300, h: 56, kind: "outside",
    text: "Where incidents leave their records: monitoring, tickets, on-call call-outs and chat.",
    eg: "E.g., Splunk ITSI, ServiceNow, PagerDuty, Slack." },
  { id: "connectors", label: "Connectors", x: 400, y: 140, w: 200, h: 50,
    text: "Start from each ticket and follow its links to the incident's other records. They only read; nothing is written back." },
  { id: "lake", label: "Machine Data Lake", x: 330, y: 232, w: 340, h: 80, kind: "lake",
    text: "Where Lore keeps what it gathers and makes: records, incident summaries, briefs and virtual runbooks. Each runbook build is a folder of its own and is never overwritten.",
    eg: "E.g., S3 with Apache Iceberg, or Splunk." },
  { id: "index", label: "Similarity index", x: 96, y: 242, w: 180, h: 60,
    text: "Finds incidents that started the same way. It's built from the lake, so it can be rebuilt from it.",
    eg: "E.g., FalkorDB." },
  { id: "ai", label: "AI service", x: 730, y: 242, w: 180, h: 60, kind: "outside",
    text: "An outside service that does Lore's fixed jobs: summaries, group names, briefs, guardrails, playbooks and audits. Each job is one call with written instructions, and it sees only the records that job needs." },
  { id: "app", label: "Lore app", x: 150, y: 372, w: 220, h: 56,
    text: "Where people pick and confirm groups, read Lore's summaries, briefs and runbooks, and approve guardrails." },
  { id: "agentsvc", label: "Agent services", x: 560, y: 372, w: 220, h: 56, kind: "future",
    text: "Give your team's AI assistants a live briefing, a guardrail check and a pattern library. They hand out only approved guardrails and validated playbooks." },
  { id: "people", label: "People", x: 150, y: 492, w: 220, h: 50, kind: "people",
    text: "Pick and confirm groups, and approve guardrails. An expert validates each runbook in an interview." },
  { id: "assistants", label: "Your AI assistants", x: 560, y: 492, w: 220, h: 50, kind: "outside",
    text: "Your team's own AI agents. Through the agent services they get live briefings, ask the guardrail check before acting, and draw on validated playbooks." },
];

const ARROWS = [
  { d: "M500,74 V138" },                           // tools to connectors: in only
  { d: "M500,190 V230" },                          // connectors to the lake
  { d: "M330,272 H280", two: true },               // lake and index
  { d: "M670,262 H726" },                          // lake to the AI service: the records each job needs
  { d: "M730,290 H674" },                          // the AI service back to the lake: what it wrote
  { d: "M410,312 L300,370", two: true },           // lake and app
  { d: "M190,302 V370" },                          // index to app: incidents that started alike
  { d: "M600,312 L650,370", dashed: true },        // lake to agent services: what people approved
  { d: "M260,428 V490", two: true },               // app and people
  { d: "M670,428 V490", two: true, dashed: true }, // agent services and the assistants
];

export default function ArchitectureScreen() {
  return (
    <WithLearnMore here="architecture" title="Architecture"
      intro="What Lore is built from, where your data lives, and how the pieces work together.">
    <div className="hiw">
      <BoxMap title="Lore's architecture" width={1000} height={560} boxes={BOXES} arrows={ARROWS}
        boundary={{ x: 60, y: 110, w: 760, h: 344, label: "Lore" }} />
    </div>
    </WithLearnMore>
  );
}
