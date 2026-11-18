// Architecture (#/architecture): how Lore is built, drawn bottom up and built one layer at a time with the user. Each
// box shows only its name; clicking it opens a callout with what it holds and examples. From the bottom: the incident
// sources Lore reads from; collection (the integration methods and the three steps); storage (the stores below, what
// they hold above); and the Lore engine.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

// The diagram is drawn bottom up. Every band has a purple label box on the left and its boxes to the right of it.
const H = 64, W = 124, GAP = 10, LW = 104, LEFT = 12;
const START = LEFT + LW + 16;                         // where a band's boxes begin
const x = (i: number) => START + i * (W + GAP);        // the bottom row's columns
const RIGHT = x(7) - GAP;                              // where every band ends
const FULL = RIGHT - START;

// Rows, top to bottom (the page will grow upward as layers are added).
const Y_ENGINE = 24, ENGINE_H = 80;                    // layer 4: the Lore engine band
const Y_ENGINEBOX = Y_ENGINE + 12, ENGINEBOX_H = 56;
const Y_STORE = Y_ENGINE + ENGINE_H + 40, STOREBOX_H = 52; // layer 3, upper tier: what storage holds
const Y_STORE_TECH = Y_STORE + STOREBOX_H + 12;        // layer 3, lower tier: the stores
const STORE_H = Y_STORE_TECH + STOREBOX_H - Y_STORE;
const Y_STEPS = Y_STORE + STORE_H + 44;                  // layer 2, upper tier: the three collection steps
const Y_METHODS = Y_STEPS + 56 + 12;                   // layer 2, lower tier: the integration methods
const Y_SOURCES = Y_METHODS + 56 + 44;                 // layer 1: the incident sources
const HEIGHT = Y_SOURCES + H + 24;

// Layer 1: the incident sources.
const SOURCES: MapBox[] = [
  { id: "itsm", label: "ITSM", text: "Tickets, problem and change records, and the CMDB: the record of which systems depend on which. Every incident in Lore starts from a ticket.",
    eg: "E.g., ServiceNow, Jira Service Management." },
  { id: "oncall", label: "On-call and\nincident response", text: "Pages, escalations and incident timelines: who was called, when, and how the response unfolded.",
    eg: "E.g., PagerDuty, incident.io, Opsgenie." },
  { id: "obs", label: "Observability", text: "Alerts and episodes, and the metrics, events, logs and traces behind them: what went wrong, and when.",
    eg: "E.g., Splunk ITSI, Datadog, Dynatrace." },
  { id: "change", label: "Change and\ndeploy history", text: "Deployments, config changes and change requests: what changed in the hours before an incident.",
    eg: "E.g., GitHub, CI/CD pipelines, ServiceNow change records." },
  { id: "comms", label: "Communication\nchannels", text: "Chat and bridge calls, where most of the real decisions are made, and transcripts where teams keep them.",
    eg: "E.g., Slack, Microsoft Teams." },
  { id: "runbooks", label: "Runbooks", text: "The team's written procedures. Lore doesn't learn from them: it learns from what happened, and reads them only to compare, marking where practice differs.",
    eg: "E.g., Confluence, SharePoint." },
  { id: "postmortems", label: "Post-mortems", text: "Reviews, root causes and lessons: the why behind what was done, and what the team would do differently.",
    eg: "E.g., Confluence, incident.io." },
].map((b, i) => ({ ...b, x: x(i), y: Y_SOURCES, w: W, h: H, kind: "outside" as const }));

// Layer 2, lower tier: how data gets in, five integration methods across the band.
const MW = (FULL - 4 * GAP) / 5;
const METHODS: MapBox[] = [
  { id: "rest", label: "REST APIs", text: "Lore calls each tool's API to read tickets, incidents, alerts and messages, on a schedule or on demand. Read-only credentials.",
    eg: "E.g., ServiceNow Table API, PagerDuty REST API, Slack Web API, Splunk REST API." },
  { id: "hooks", label: "Webhooks and\nevent streams", text: "Tools push an event when something changes, such as a ticket updated or an incident resolved, so Lore knows what to fetch.",
    eg: "E.g., ServiceNow outbound events, PagerDuty webhooks, Slack Events API." },
  { id: "mcp", label: "MCP servers", text: "Where a tool offers a Model Context Protocol server, Lore reads through its read-only tools, one standard way into many systems.",
    eg: "E.g., MCP servers for ticketing, chat and documentation tools." },
  { id: "forward", label: "Log and data\nforwarding", text: "Telemetry already flowing through a pipeline is forwarded on, so the metrics, events, logs and traces arrive without new agents on your systems.",
    eg: "E.g., Splunk HTTP Event Collector, Kafka, OpenTelemetry Collector." },
  { id: "bulk", label: "Bulk export", text: "History and documents that change rarely, such as past incidents, runbooks and post-mortems, are exported in bulk, often as files dropped into object storage.",
    eg: "E.g., scheduled exports, files in S3, documentation space exports." },
].map((b, i) => ({ ...b, x: START + i * (MW + GAP), y: Y_METHODS, w: MW, h: 56, kind: "tech" as const }));

// Layer 2, upper tier: what collection does with what comes in.
const SW = (FULL - 2 * GAP - 2 * 28) / 3;
const sx = (i: number) => START + i * (SW + GAP + 28);
const STEPS: MapBox[] = [
  { id: "pull", label: "Pull", text: "Finds the tickets opened since a chosen date and brings in the new or updated ones. One already collected comes in again only if it has changed." },
  { id: "piece", label: "Piece together", text: "Starts from each ticket and follows its links to the matching alert, call-out and chat, so each incident arrives whole." },
  { id: "store", label: "Store as recorded", text: "Writes each record into the incident's folder exactly as the tool recorded it, stamped with when the data was created, with a list of what was found and any link that couldn't be followed." },
].map((b, i) => ({ ...b, x: sx(i), y: Y_STEPS, w: SW, h: 56 }));

// Layer 3: storage, two tiers like collection. Lower tier, the technology: the Machine Data Lake, then the vector and
// graph databases built from it. Upper tier, what they hold, each over its store: six boxes over the lake (raw MELT
// data is planned, so drawn dashed), similar-incident search over the vector database, and incident links over the
// graph database (planned use, so dashed).
const BG = 28;                                         // the gap between the lake and the indexes
const SB = (FULL - 5 * GAP - BG - GAP) / 8;            // every storage box's width
const lx = (i: number) => START + i * (SB + GAP);
const LAKE_END = lx(5) + SB;
const ix = (i: number) => LAKE_END + BG + i * (SB + GAP);
const HOLDS: MapBox[] = [
  { id: "records", label: "Incident\nrecords", text: "One folder per incident, holding the ticket, alert, call-out and chat exactly as each tool recorded them, with a list of what was found and any link that couldn't be followed. Nothing here is ever changed." },
  { id: "melt", label: "Raw MELT\ndata", kind: "future", text: "Planned: the metrics, events, logs and traces from around each incident, kept raw, so Lore can see what the systems were doing as well as what the team recorded.",
    eg: "E.g., from Splunk, Datadog or an OpenTelemetry Collector." },
  { id: "summaries", label: "Incident\nsummaries", text: "One summary per incident, made from its records: what happened, in order, and what the team did." },
  { id: "groups", label: "Groups and\nbriefs", text: "Each group of similar incidents a person chose, with which incidents were picked and when, and the brief made from them, named by the time it was made." },
  { id: "runbooks", label: "Virtual\nrunbooks", text: "One folder per build, named by the time it was made: the procedure, gates and audit, the brief they were built from, and the joined runbook. Earlier builds are kept." },
  { id: "runs", label: "Run\nrecords", text: "A record of each AI job: a stamp of its inputs and instructions, the model that answered, and how much text it read and wrote. A saved reply is reused when nothing has changed, so work isn't repeated." },
].map((b, i) => ({ ...b, x: lx(i), y: Y_STORE, w: SB, h: STOREBOX_H })) as MapBox[];
HOLDS.push(
  { id: "similar", label: "Similar\nincidents", x: ix(0), y: Y_STORE, w: SB, h: STOREBOX_H,
    text: "Finds incidents like a chosen one by what they are about, not by matching words. Correlate uses it to suggest which incidents belong together." },
  { id: "links", label: "Incident\nlinks", x: ix(1), y: Y_STORE, w: SB, h: STOREBOX_H, kind: "future",
    text: "Planned: following the links between incidents, groups, systems and changes to answer questions across incidents, such as which systems and changes keep turning up together." },
);
const STORES: MapBox[] = [
  { id: "lake", label: "Machine Data Lake", x: lx(0), y: Y_STORE_TECH, w: LAKE_END - lx(0), h: STOREBOX_H, kind: "tech",
    text: "Lore's record of truth, in your own environment, kept by folder. Records are kept exactly as they came in; what Lore makes is named by the time it was made, and earlier versions are kept.",
    eg: "E.g., Amazon S3, Azure Blob Storage, a Splunk MDL." },
  { id: "vector", label: "Vector\ndatabase", x: ix(0), y: Y_STORE_TECH, w: SB, h: STOREBOX_H, kind: "tech",
    text: "Each incident and each group stored as a vector: a list of numbers that captures what it is about, made inside your environment. Built from the lake, and can be rebuilt from it at any time.",
    eg: "E.g., pgvector, OpenSearch, or the vector index in a graph database." },
  { id: "graph", label: "Graph\ndatabase", x: ix(1), y: Y_STORE_TECH, w: SB, h: STOREBOX_H, kind: "tech",
    text: "Incidents, the groups they belong to, and the links between similar ones, as nodes and links. Built from the lake, and can be rebuilt from it at any time.",
    eg: "E.g., Neo4j, Amazon Neptune, FalkorDB." },
];

// Layer 5: the Lore engine, five boxes across the band.
const EW = (FULL - 24 - 4 * GAP) / 5;
const ex = (i: number) => START + 12 + i * (EW + GAP);
const WIDTH = RIGHT + 12;
const ENGINE: MapBox[] = [
  { id: "reconstruct", label: "Reconstruct", text: "Reads each incident's records from the lake and writes one summary of it: what happened, in order, and what the team did. An AI job." },
  { id: "correlate", label: "Correlate", kind: "people", text: "Finds incidents like a chosen one by searching the vector index. A person decides which belong together; Lore then writes the group and a combined brief of it, an AI job." },
  { id: "synthesize", label: "Synthesize", text: "From a brief, writes the gates, then the procedure, then the audit, each an AI job, and joins them into one virtual runbook in a new folder named by time." },
  { id: "checks", label: "Checks", text: "Ordinary code, not AI. Checks that guardrails are well-formed and that each runbook cites only incidents in its group. What it finds is shown, never fixed." },
  { id: "gateway", label: "AI gateway", text: "Every AI job goes through here. It stamps the job's inputs and instructions, reuses a saved reply when neither has changed, counts the text read and written against a set limit, and writes a run record for each job. The only part of Lore that calls the AI service outside your environment, sending only the records each job needs." },
].map((b, i) => ({ ...b, x: ex(i), y: Y_ENGINEBOX, w: EW, h: ENGINEBOX_H })) as MapBox[];
const LABELS: MapBox[] = [
  { id: "engine", label: "Lore engine", x: LEFT, y: Y_ENGINE, w: LW, h: ENGINE_H, kind: "label",
    text: "Lore's own software, running in your environment. It reads from the Machine Data Lake, does each step's work, and writes what it makes back to the lake." },
  { id: "sources", label: "Incident\nsources", x: LEFT, y: Y_SOURCES + 6, w: LW, h: H - 12, kind: "label",
    text: "Where incidents leave their records. Lore only reads from them, and changes nothing." },
  { id: "storage", label: "Storage", x: LEFT, y: Y_STORE, w: LW, h: STORE_H, kind: "label",
    text: "Where Lore keeps everything, in your own environment. The Machine Data Lake is the record of truth: records are kept as they came in, and what Lore makes is named by the time it was made, with earlier versions kept. The indexes are built from the lake and can be rebuilt from it at any time; they let the engine search instead of reading every record. Below, the stores; above, what they hold. Graph and vector can share one database or each have their own.",
    eg: "E.g., Amazon S3, Azure Blob Storage or a Splunk MDL for the lake; a graph store with a vector index, or a graph database alongside a vector database." },
  { id: "collection", label: "Collection", x: LEFT, y: Y_STEPS, w: LW, h: Y_METHODS + 56 - Y_STEPS, kind: "label",
    text: "How records get from your tools into the Machine Data Lake: the integration methods below, and the three collection steps above them. Read-only throughout: nothing goes back to the tools." },
];

const BOXES = [...LABELS, ...ENGINE, ...HOLDS, ...STORES, ...STEPS, ...METHODS, ...SOURCES];

const BANDS = [{ x: START, y: Y_ENGINE, w: FULL, h: ENGINE_H, plain: true }];

// The key: technology is drawn dark; what it does is drawn light, above it.
const LEGEND = [
  { kind: "tech", label: "Technology" },
  { kind: "does", label: "What it does" },
  { kind: "future", label: "Planned" },
  { kind: "people", label: "A person decides" },
];

const ARROWS = [
  // the engine reads from and writes to the lake
  { d: `M${(lx(0) + LAKE_END) / 2},${Y_ENGINE + ENGINE_H + 2} V${Y_STORE - 2}`, two: true },
  // and the indexes
  { d: `M${(ix(0) + ix(1) + SB) / 2},${Y_ENGINE + ENGINE_H + 2} V${Y_STORE - 2}`, two: true },
  // the indexes are built from the lake
  { d: `M${LAKE_END},${Y_STORE_TECH + STOREBOX_H / 2} H${ix(0) - 2}` },
  // every source up into the integration methods
  ...SOURCES.map((s) => ({ d: `M${s.x + s.w / 2},${Y_SOURCES} V${Y_METHODS + 58}` })),
  // the steps in order
  { d: `M${sx(0) + SW},${Y_STEPS + 28} H${sx(1) - 2}` },
  { d: `M${sx(1) + SW},${Y_STEPS + 28} H${sx(2) - 2}` },
  // stored records go up into the Machine Data Lake
  { d: `M${sx(2) + SW / 2},${Y_STEPS} V${Y_STORE + STORE_H + 22} H${lx(0) + SB / 2} V${Y_STORE + STORE_H + 2}` },
];

export default function ArchitectureScreen() {
  return (
    <WithLearnMore here="architecture" title="Architecture"
      intro="What Lore is built from, where your data lives, and how the pieces work together.">
    <div className="hiw">
      <BoxMap title="Lore's architecture" width={WIDTH} height={HEIGHT} boxes={BOXES} arrows={ARROWS}
        bands={BANDS} legend={LEGEND} />
    </div>
    </WithLearnMore>
  );
}
