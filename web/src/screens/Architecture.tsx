// Architecture (#/architecture): how Lore is built, drawn bottom up and built one layer at a time with the user. Each
// box shows only its name; clicking it opens a callout with what it holds and examples. From the bottom: the incident
// sources Lore reads from; collection (the integration methods and the three steps); storage (the stores below, what
// they hold above); the Lore engine (what it does above, what it runs on below); communication (how people, agents and
// tools reach it); and, at the top, the users. Down the right side, observability across all of Lore's own layers.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

// The diagram is drawn bottom up. Every band has a purple label box on the left and its boxes to the right of it.
const H = 50, W = 124, GAP = 10, LW = 122, LEFT = 12;
const START = LEFT + LW + 16;                         // where a band's boxes begin
const x = (i: number) => START + i * (W + GAP);        // the bottom row's columns
const RIGHT = x(7) - GAP;                              // where every band ends
const FULL = RIGHT - START;

// Rows, top to bottom (the page will grow upward as layers are added).
const BH = 46, TIER = 8, LAYER = 28;                   // box height, the gap between a layer's tiers, between layers
const Y_USERS = 12, USERS_H = BH;                      // layer 6: the users
const Y_COMMS = Y_USERS + USERS_H + LAYER, COMMS_H = BH; // layer 5, upper tier: what communication does
const Y_COMMS_TECH = Y_COMMS + COMMS_H + TIER;         // layer 5, lower tier: the technology
const Y_ACCESS = Y_COMMS_TECH + COMMS_H + TIER, ACCESS_H = 24; // layer 5, under it all: access control
const Y_ENGINE = Y_ACCESS + ACCESS_H + LAYER;          // layer 4, upper tier: what the engine does
const Y_ENGINE_TECH = Y_ENGINE + BH + TIER;            // layer 4, lower tier: what it runs on
const ENGINE_H = Y_ENGINE_TECH + BH - Y_ENGINE;
const Y_STORE = Y_ENGINE + ENGINE_H + LAYER, STOREBOX_H = BH; // layer 3, upper tier: what storage holds
const Y_STORE_TECH = Y_STORE + STOREBOX_H + TIER;      // layer 3, lower tier: the stores
const STORE_H = Y_STORE_TECH + STOREBOX_H - Y_STORE;
const Y_STEPS = Y_STORE + STORE_H + LAYER + 8;         // layer 2, upper tier: the three collection steps
const Y_METHODS = Y_STEPS + BH + TIER;                 // layer 2, lower tier: the integration methods
const Y_SOURCES = Y_METHODS + BH + LAYER;              // layer 1: the incident sources
const HEIGHT = Y_SOURCES + H + 12;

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
].map((b, i) => ({ ...b, x: START + i * (MW + GAP), y: Y_METHODS, w: MW, h: BH, kind: "tech" as const }));

// Layer 2, upper tier: what collection does with what comes in.
const SW = (FULL - 2 * GAP - 2 * 28) / 3;
const sx = (i: number) => START + i * (SW + GAP + 28);
const STEPS: MapBox[] = [
  { id: "pull", label: "Pull", text: "Finds the tickets opened since a chosen date and brings in the new or updated ones. One already collected comes in again only if it has changed." },
  { id: "piece", label: "Piece together", text: "Starts from each ticket and follows its links to the matching alert, call-out and chat, so each incident arrives whole." },
  { id: "store", label: "Store as recorded", text: "Writes each record into the incident's folder exactly as the tool recorded it, stamped with when the data was created, with a list of what was found and any link that couldn't be followed." },
].map((b, i) => ({ ...b, x: sx(i), y: Y_STEPS, w: SW, h: BH }));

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

// Layer 5: communication, two tiers like collection and storage. Three technologies below, in groups, with what each
// does above it; the MCP server carries two. Under them all, a thin access control bar every request passes through.
// Only the REST API exists today; the rest are planned, so drawn dashed.
const CG = 28;                                         // the gap between groups
const CW = (FULL - 2 * CG - GAP) / 4;
const cx = [START, START + CW + CG];
cx.push(cx[1] + CW + GAP, cx[1] + 2 * CW + GAP + CG);
const COMMS: MapBox[] = [
  { id: "review", label: "Review and\napprove", x: cx[0], y: Y_COMMS, w: CW, h: COMMS_H,
    text: "People browse the lake and the runbooks, choose which incidents belong together, and approve guardrails." },
  { id: "check", label: "Guardrail\ncheck", x: cx[1], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: an agent sends a step it proposes, and ordinary code, not AI, answers allowed or blocked against the approved guardrails, before the agent acts." },
  { id: "briefing", label: "Briefing and\nlook-up", x: cx[2], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: at each decision, an agent gets the current step and the guardrails that apply, and can look up the playbooks and the audit trail." },
  { id: "notify", label: "Notify", x: cx[3], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: Lore tells the right people when something needs them, such as a runbook ready for review, a guardrail waiting for approval, or an expert interview due." },
  { id: "rest", label: "REST API", x: cx[0], y: Y_COMMS_TECH, w: CW, h: COMMS_H, kind: "tech",
    text: "The engine's web API. The Lore web app is built on it, and other tools can call it too.",
    eg: "E.g., HTTPS and JSON." },
  { id: "mcpserver", label: "MCP server", x: cx[1], y: Y_COMMS_TECH, w: 2 * CW + GAP, h: COMMS_H, kind: "tech", planned: true,
    text: "Planned: a Model Context Protocol server, so any AI agent that speaks MCP can reach Lore through a small set of tools.",
    eg: "E.g., agents built on Claude or other models, or in agent frameworks." },
  { id: "events", label: "Events and\nnotifications", x: cx[3], y: Y_COMMS_TECH, w: CW, h: COMMS_H, kind: "tech", planned: true,
    text: "Planned: Lore sends events to tools and messages to people, so work that needs someone reaches them where they already are.",
    eg: "E.g., Slack, Microsoft Teams, email, webhooks." },
  { id: "access", label: "Access control: sign-in and roles", x: START, y: Y_ACCESS, w: FULL, h: ACCESS_H, kind: "tech", planned: true,
    text: "Planned: every request, from people, agents or tools, signs in through your identity provider and is checked against its role, which decides who can see, approve or change what.",
    eg: "E.g., single sign-on through Microsoft Entra ID or Okta." },
];

// Layer 6, at the top: the users, outside Lore like the sources at the bottom. Each sits over the way in it uses.
const USERS: MapBox[] = [
  { id: "people", label: "People", x: cx[0], y: Y_USERS, w: CW, h: USERS_H,
    text: "On-call staff, experts, team leads and new team members, using the Lore web app in a browser, and administrators, who set up the sources, roles and AI usage limit. Experts confirm each runbook in an interview." },
  { id: "agents", label: "AI agents", x: cx[1], y: Y_USERS, w: 2 * CW + GAP, h: USERS_H,
    text: "Your team's AI assistants. At each decision they get a briefing, and each step they propose is checked against the guardrails before they act.",
    eg: "E.g., agents built on Claude or other models." },
  { id: "tools", label: "Your tools", x: cx[3], y: Y_USERS, w: CW, h: USERS_H,
    text: "Ticketing, chat and dashboards that receive Lore's events, or call its API.",
    eg: "E.g., ServiceNow, Slack, Microsoft Teams." },
].map((b) => ({ ...b, kind: "outside" as const }));

// Layer 4: the Lore engine, two tiers like the others: what it does above, what it runs on below. The AI framework is
// planned, so drawn dashed.
const EW = (FULL - 3 * GAP) / 4;
const ex = (i: number) => START + i * (EW + GAP);
const ETW = (FULL - 2 * GAP) / 3;
const etx = (i: number) => START + i * (ETW + GAP);
const ENGINE: MapBox[] = [
  { id: "reconstruct", label: "Reconstruct", text: "Reads each incident's records from the lake and writes one summary of it: what happened, in order, and what the team did. An AI job." },
  { id: "correlate", label: "Correlate", kind: "people", text: "Finds incidents like a chosen one by searching the vector index. A person decides which belong together; Lore then writes the group and a combined brief of it, an AI job." },
  { id: "synthesize", label: "Synthesize", text: "From a brief, writes the gates, then the procedure, then the audit, each an AI job, and joins them into one virtual runbook in a new folder named by time." },
  { id: "checks", label: "Checks", text: "Ordinary code, not AI. Checks that guardrails are well-formed and that each runbook cites only incidents in its group. What it finds is shown, never fixed." },
].map((b, i) => ({ ...b, x: ex(i), y: Y_ENGINE, w: EW, h: BH })) as MapBox[];
ENGINE.push(...([
  { id: "framework", label: "AI framework", planned: true,
    text: "Planned: runs each AI job as a graph of steps, in a fixed order, with every step traced. A step can later become an agent with tools.",
    eg: "E.g., LangGraph, which Lore will use." },
  { id: "gateway", label: "AI gateway",
    text: "Lore's own. Every model call goes through it: it checks the usage limit, reuses a saved reply when the inputs and instructions haven't changed, counts the text read and written, and writes a run record for each job." },
  { id: "route", label: "Model route",
    text: "How Lore reaches the AI models, chosen by a setting: the only way out to an AI service, sending only the records each job needs. Each kind of job uses the model chosen for it, and the models can change.",
    eg: "E.g., the Anthropic API (today), Amazon Bedrock, Azure AI Foundry, Google Vertex AI." },
] as MapBox[]).map((b, i) => ({ ...b, x: etx(i), y: Y_ENGINE_TECH, w: ETW, h: BH, kind: "tech" as const })));

// Down the right side, across every layer of Lore itself (not the users or the sources): observability.
const OBS_X = RIGHT + 14, OBS_W = 34;
const WIDTH = OBS_X + OBS_W + 12;
const OBSERVABILITY: MapBox = { id: "observability", label: "Observability: OpenTelemetry", x: OBS_X, y: Y_COMMS, w: OBS_W,
  h: Y_METHODS + BH - Y_COMMS, kind: "tech", planned: true, vertical: true,
  text: "Planned: every layer of Lore reports traces, metrics and logs through OpenTelemetry into one Collector in your environment, which sends them on. Only metadata leaves; prompt and reply text stays in the lake. Communication: API requests, response times, sign-in failures, guardrail checks allowed or blocked. Engine: each job and model call, with model, route, tokens, timing, saved replies reused and errors. Storage: writes, sizes, index rebuilds. Collection: each pull, records found, links not followed, failures by source.",
  eg: "E.g., Splunk Observability Cloud, through the Splunk Distribution of the OpenTelemetry Collector." };

const LABELS: MapBox[] = [
  { id: "users", label: "Users", x: LEFT, y: Y_USERS + 6, w: LW, h: USERS_H - 12, kind: "label",
    text: "Who uses Lore: people, AI agents and other tools. Each reaches it through the communication layer below." },
  { id: "communication", label: "Communication", x: LEFT, y: Y_COMMS, w: LW, h: Y_ACCESS + ACCESS_H - Y_COMMS, kind: "label",
    text: "How people, AI agents and other tools reach the Lore engine, and how Lore tells them when something needs them. Every request passes through access control." },
  { id: "engine", label: "Lore engine", x: LEFT, y: Y_ENGINE, w: LW, h: ENGINE_H, kind: "label",
    text: "Lore's own software, running in your environment: what it does above, what it runs on below. It reads from the Machine Data Lake, does each step's work, and writes what it makes back to the lake." },
  { id: "sources", label: "Incident\nsources", x: LEFT, y: Y_SOURCES + 6, w: LW, h: H - 12, kind: "label",
    text: "Where incidents leave their records. Lore only reads from them, and changes nothing." },
  { id: "storage", label: "Storage", x: LEFT, y: Y_STORE, w: LW, h: STORE_H, kind: "label",
    text: "Where Lore keeps everything, in your own environment. The Machine Data Lake is the record of truth: records are kept as they came in, and what Lore makes is named by the time it was made, with earlier versions kept. The indexes are built from the lake and can be rebuilt from it at any time; they let the engine search instead of reading every record. Below, the stores; above, what they hold. Graph and vector can share one database or each have their own.",
    eg: "E.g., Amazon S3, Azure Blob Storage or a Splunk MDL for the lake; a graph store with a vector index, or a graph database alongside a vector database." },
  { id: "collection", label: "Collection", x: LEFT, y: Y_STEPS, w: LW, h: Y_METHODS + BH - Y_STEPS, kind: "label",
    text: "How records get from your tools into the Machine Data Lake: the integration methods below, and the three collection steps above them. Read-only throughout: nothing goes back to the tools." },
];

const BOXES = [...LABELS, ...USERS, ...COMMS, ...ENGINE, OBSERVABILITY, ...HOLDS, ...STORES, ...STEPS, ...METHODS, ...SOURCES];


// The key: technology is drawn dark; what it does is drawn light, above it.
const LEGEND = [
  { kind: "tech", label: "Technology" },
  { kind: "does", label: "What it does" },
  { kind: "future", label: "Planned" },
  { kind: "people", label: "A person decides" },
];

const ARROWS = [
  // each user reaches Lore through what sits below it
  ...USERS.map((b) => ({ d: `M${b.x + b.w / 2},${Y_USERS + USERS_H + 2} V${Y_COMMS - 2}`, two: true })),
  // each way in or out talks to the engine
  ...COMMS.filter((b) => b.y === Y_COMMS_TECH && b.id !== "access").map((b) => ({ d: `M${b.x + b.w / 2},${Y_COMMS_TECH + COMMS_H + 2} V${Y_ENGINE - 2}`, two: true })),
  // the engine reads from and writes to the lake
  { d: `M${(lx(0) + LAKE_END) / 2},${Y_ENGINE + ENGINE_H + 2} V${Y_STORE - 2}`, two: true },
  // and the indexes
  { d: `M${(ix(0) + ix(1) + SB) / 2},${Y_ENGINE + ENGINE_H + 2} V${Y_STORE - 2}`, two: true },
  // the indexes are built from the lake
  { d: `M${LAKE_END},${Y_STORE_TECH + STOREBOX_H / 2} H${ix(0) - 2}` },
  // every source up into the integration methods
  ...SOURCES.map((s) => ({ d: `M${s.x + s.w / 2},${Y_SOURCES} V${Y_METHODS + 58}` })),
  // the steps in order
  { d: `M${sx(0) + SW},${Y_STEPS + BH / 2} H${sx(1) - 2}` },
  { d: `M${sx(1) + SW},${Y_STEPS + BH / 2} H${sx(2) - 2}` },
  // stored records go up into the Machine Data Lake
  { d: `M${sx(2) + SW / 2},${Y_STEPS} V${Y_STORE + STORE_H + 18} H${lx(0) + SB / 2} V${Y_STORE + STORE_H + 2}` },
];

export default function ArchitectureScreen() {
  return (
    <WithLearnMore here="architecture" title="Architecture"
      intro="What Lore is built from, where your data lives, and how the pieces work together.">
    <div className="hiw">
      <BoxMap title="Lore's architecture" width={WIDTH} height={HEIGHT} boxes={BOXES} arrows={ARROWS}
        legend={LEGEND} />
    </div>
    </WithLearnMore>
  );
}
