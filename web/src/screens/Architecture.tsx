// Architecture (#/architecture): how Lore is built, drawn bottom up and built one layer at a time with the user. Each
// box shows only its name; clicking it opens a callout with what it holds and examples. From the bottom: the
// sources Lore reads from; collection (the integration methods and the four steps); storage (the stores below, what
// they hold above); the Lore engine (what it does above, what it runs on below); communication (how people, agents and
// tools reach it); and, at the top, the users. Down the right side, observability across all of Lore's own layers.
import { BoxMap, type MapBox } from "./BoxMap";
import { WithLearnMore } from "./Explain";

// The diagram is drawn bottom up. Every band has a purple label box on the left and its boxes to the right of it.
const H = 50, W = 124, GAP = 10, LW = 122, LEFT = 12;
const START = LEFT + LW + 16;                         // where a band's boxes begin
const x = (i: number) => START + i * (W + GAP);        // the bottom row's columns
const RIGHT = x(8) - GAP;                              // where every band ends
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

// Layer 1: the sources, of the incidents and of the estate.
const SOURCES: MapBox[] = [
  { id: "itsm", label: "ITSM", text: "Tickets, problem and change records, and the CMDB: what exists, what depends on what, who owns it. Every incident in Lore starts from a ticket, and the estate starts from the CMDB.",
    eg: "E.g., ServiceNow, Jira Service Management." },
  { id: "people", label: "People and\nteams", text: "Who is on which team, who manages whom, who has left: the people and teams the estate's owners, approvers and rotas point at.",
    eg: "E.g., Workday, SAP SuccessFactors." },
  { id: "oncall", label: "On-call and\nincident response", text: "Pages, escalations and incident timelines: who was called, when, and how the response unfolded.",
    eg: "E.g., PagerDuty, incident.io, Opsgenie." },
  { id: "obs", label: "Observability", text: "The signals and their thresholds, the alerts and episodes they raise, and the metrics, events, logs and traces behind them: what went wrong, and when.",
    eg: "E.g., Splunk ITSI, Datadog, Dynatrace." },
  { id: "change", label: "Change and\ndeploy history", text: "Deployments, config changes and change requests: what changed in the hours before an incident.",
    eg: "E.g., GitHub, CI/CD pipelines, ServiceNow change records." },
  { id: "comms", label: "Communication\nchannels", text: "Chat and bridge calls, where most of the real decisions are made, and transcripts where teams keep them.",
    eg: "E.g., Slack, Microsoft Teams." },
  { id: "runbooks", label: "Runbooks", text: "The team's written procedures. Lore doesn't learn from them: it learns from what happened; a procedure a responder referred to is kept as they said it.",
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
const SW = (FULL - 3 * GAP - 3 * 28) / 4;
const sx = (i: number) => START + i * (SW + GAP + 28);
const STEPS: MapBox[] = [
  { id: "pull", label: "Pull", text: "Finds the tickets opened since a chosen date and brings in the new or updated ones. One already collected comes in again only if it has changed." },
  { id: "piece", label: "Piece together", text: "Starts from each ticket and follows its links to the matching alert, call-out and chat, so each incident arrives whole." },
  { id: "store", label: "Store as recorded", text: "Writes each record into the lake exactly as the tool recorded it: an incident's records into its folder, with a list of what was found and any link that couldn't be followed; a source's pull into its own folder, named by time." },
  { id: "map", label: "Map and check", text: "Runs each estate source's approved adapter on its pull, and checks the load: records in equal mapped plus skipped on purpose plus failed, every field accounted for, every reference resolves. A load that isn't clean never reaches the estate." },
].map((b, i) => ({ ...b, x: sx(i), y: Y_STEPS, w: SW, h: BH }));

// Layer 3: storage, two tiers like collection. Lower tier, the technology: the Machine Data Lake, then the graph
// database built from it. Upper tier, what they hold, each over its store: six boxes over the lake (raw MELT data is
// planned, so drawn dashed), and over the graph database the estate and the runbooks on it (planned, so dashed).
const BG = 28;                                         // the gap between the lake and the indexes
const SB = (FULL - 5 * GAP - BG - GAP) / 8;            // every storage box's width
const lx = (i: number) => START + i * (SB + GAP);
const LAKE_END = lx(5) + SB;
const ix = (i: number) => LAKE_END + BG + i * (SB + GAP);
const HOLDS: MapBox[] = [
  { id: "records", label: "Incident\nrecords", text: "One folder per incident, holding the ticket, alert, call-out and chat exactly as each tool recorded them, with a list of what was found and any link that couldn't be followed. Nothing here is ever changed." },
  { id: "melt", label: "Raw MELT\ndata", kind: "future", text: "Planned: the metrics, events, logs and traces from around each incident, kept raw, so Lore can see what the systems were doing as well as what the team recorded.",
    eg: "E.g., from Splunk, Datadog or an OpenTelemetry Collector." },
  { id: "replays", label: "Replays", text: "One replay per incident, made from its records: what broke and how it was fixed, every step in order with the caveats and rules that held it, what is still open, and every name it used. Beside it, the AI's work on it in the Learn walk." },
  { id: "builds", label: "Estate\nbuilds", text: "Each build of the estate from the sources' loads, named by time: the loads used, the AI's matches, what it settled, the trust table, and the estate as written to the graph." },
  { id: "adapters", label: "Adapters and\nonboarding", text: "Each source's adapter versions and its loads with their reports, and each onboarding of a source, every step and draft in it. A new version is kept beside the old; nothing is overwritten." },
  { id: "decisions", label: "Decisions", text: "Every decision a person made, one file each, with who and when: on the estate (same, not this, an alias, verified, an adapter approved) and in the Learn walk (names, things, steps). Every AI job reads them all." },
].map((b, i) => ({ ...b, x: lx(i), y: Y_STORE, w: SB, h: STOREBOX_H })) as MapBox[];
HOLDS.push(
  { id: "estate", label: "The estate", x: ix(0), y: Y_STORE, w: SB, h: STOREBOX_H,
    text: "Your services, signals, teams, people, roles, rules and agreements, with the links between them, each fact carrying its source; and what the incidents add: actions, their caveats and rules, and how each action fared." },
  { id: "runbookgraph", label: "Runbooks", x: ix(1), y: Y_STORE, w: SB, h: STOREBOX_H, kind: "future",
    text: "Planned: a thin thread per problem on the estate, the signal it answers and its steps in order, each a check or an action with its condition. Everything else is read off the estate it points at." },
);
const STORES: MapBox[] = [
  { id: "lake", label: "Machine Data Lake", x: lx(0), y: Y_STORE_TECH, w: LAKE_END - lx(0), h: STOREBOX_H, kind: "tech",
    text: "Lore's record of truth, in your own environment, kept by folder. Records are kept exactly as they came in; what Lore makes is named by the time it was made, and earlier versions are kept.",
    eg: "E.g., Amazon S3, Azure Blob Storage, a Splunk MDL." },
  { id: "graph", label: "Graph database", x: ix(0), y: Y_STORE_TECH, w: 2 * SB + GAP, h: STOREBOX_H, kind: "tech",
    text: "The estate as nodes and links, written by difference from each build: new things added, changed things updated, things gone from every source marked gone, never deleted, so what experts hang on a thing survives every update. Built from the lake, and can be rebuilt from it at any time.",
    eg: "E.g., FalkorDB, Neo4j, Amazon Neptune." },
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
    text: "People browse the lake, the estate and the replays; settle what the AI is unsure of; confirm every name and step of a replay in the Learn walk; verify things; approve adapters." },
  { id: "check", label: "Guardrail\ncheck", x: cx[1], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: an agent sends a step it proposes, and ordinary code, not AI, answers allowed or blocked against the rules a person confirmed, before the agent acts." },
  { id: "briefing", label: "Briefing and\nlook-up", x: cx[2], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: at each decision, an agent gets the runbook's current step with the caveats and rules that apply, and can look up the runbooks, the estate and the evidence behind them." },
  { id: "notify", label: "Notify", x: cx[3], y: Y_COMMS, w: CW, h: COMMS_H, kind: "future",
    text: "Planned: Lore tells the right people when something needs them, such as a thing waiting in Needs you, a replay waiting for an expert, or an adapter version to approve." },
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
    text: "On-call staff, experts, team leads and new team members, using the Lore web app in a browser, and administrators, who onboard the sources and set the AI usage limit. Experts walk each replay with Lore, name by name and step by step." },
  { id: "agents", label: "AI agents", x: cx[1], y: Y_USERS, w: 2 * CW + GAP, h: USERS_H,
    text: "Your team's AI assistants. At each decision they get a briefing, and each step they propose is checked against the rules before they act.",
    eg: "E.g., agents built on Claude or other models." },
  { id: "tools", label: "Your tools", x: cx[3], y: Y_USERS, w: CW, h: USERS_H,
    text: "Ticketing, chat and dashboards that receive Lore's events, or call its API.",
    eg: "E.g., ServiceNow, Slack, Microsoft Teams." },
].map((b) => ({ ...b, kind: "outside" as const }));

// Layer 4: the Lore engine, two tiers like the others: what it does above, what it runs on below.
const EW = (FULL - 3 * GAP) / 4;
const ex = (i: number) => START + i * (EW + GAP);
const ETW = (FULL - 2 * GAP) / 3;
const etx = (i: number) => START + i * (ETW + GAP);
const ENGINE: MapBox[] = [
  { id: "replay", label: "Replay", text: "Reads each incident's records from the lake, exactly as pulled, and writes one replay of it: the summary, every step in order, what is still open, every name it used. An AI job." },
  { id: "estate", label: "Build the estate", kind: "people", text: "Matches each source's records into one thing each, settles the contradictions the trust table can't, and writes the estate to the graph by difference. The AI judges, with a reason and how sure it is; what it is unsure of waits for a person." },
  { id: "learn", label: "Learn", kind: "people", text: "Walks each replay with an expert: the names into things and onto the estate, then every step. The AI proposes; the expert agrees, changes or moves on; every decision is kept at once, and every later walk reads it." },
  { id: "checks", label: "Checks", text: "Ordinary code, not AI. Checks every load against its adapter, every name in a replay against the records, and every AI reply against the rules its task states. Problems go back to the model once; what is still wrong is flagged, never fixed." },
].map((b, i) => ({ ...b, x: ex(i), y: Y_ENGINE, w: EW, h: BH })) as MapBox[];
ENGINE.push(...([
  { id: "jobs", label: "Jobs table",
    text: "Every model call is one of a fixed set of jobs in one table: its model, reply cap, effort and what it does. Code sets the order they run in; the AI never chooses its next step. A setting overrides any job's model." },
  { id: "gateway", label: "AI gateway",
    text: "Lore's own. Every model call goes through it: it checks the usage limit, counts the text read and written, sends a reply a check found wrong back once, and treats a refusal or a cut-off reply as an error, never a half answer." },
  { id: "route", label: "Model route",
    text: "How Lore reaches the AI models, chosen by a setting: the only way out to an AI service, sending only the records each job needs. Each kind of job uses the model chosen for it, and the models can change.",
    eg: "E.g., the Anthropic API (today), Amazon Bedrock, Azure AI Foundry, Google Vertex AI." },
] as MapBox[]).map((b, i) => ({ ...b, x: etx(i), y: Y_ENGINE_TECH, w: ETW, h: BH, kind: "tech" as const })));

// Down the right side, across every layer of Lore itself (not the users or the sources): observability.
const OBS_X = RIGHT + 14, OBS_W = 34;
const WIDTH = OBS_X + OBS_W + 12;
const OBSERVABILITY: MapBox = { id: "observability", label: "Observability: OpenTelemetry", x: OBS_X, y: Y_COMMS, w: OBS_W,
  h: Y_METHODS + BH - Y_COMMS, kind: "tech", vertical: true,
  text: "Every layer of Lore reports traces, metrics and logs through OpenTelemetry into one Collector in your environment, which sends them on. Only metadata leaves; prompt and reply text stays in the lake. Communication: API requests, response times, sign-in failures, guardrail checks allowed or blocked. Engine: each job and model call, with model, route, tokens, timing and errors. Storage: writes and sizes by zone. Collection: each pull, records found, links not followed, failures by source.",
  eg: "E.g., Splunk Observability Cloud, through the Splunk Distribution of the OpenTelemetry Collector, which Lore uses (its files stand in for Splunk until Lore is connected)." };

const LABELS: MapBox[] = [
  { id: "users", label: "Users", x: LEFT, y: Y_USERS + 6, w: LW, h: USERS_H - 12, kind: "label",
    text: "Who uses Lore: people, AI agents and other tools. Each reaches it through the communication layer below." },
  { id: "communication", label: "Communication", x: LEFT, y: Y_COMMS, w: LW, h: Y_ACCESS + ACCESS_H - Y_COMMS, kind: "label",
    text: "How people, AI agents and other tools reach the Lore engine, and how Lore tells them when something needs them. Every request passes through access control." },
  { id: "engine", label: "Lore engine", x: LEFT, y: Y_ENGINE, w: LW, h: ENGINE_H, kind: "label",
    text: "Lore's own software, running in your environment: what it does above, what it runs on below. It reads from the Machine Data Lake, does each step's work, and writes what it makes back to the lake." },
  { id: "sources", label: "Sources", x: LEFT, y: Y_SOURCES + 6, w: LW, h: H - 12, kind: "label",
    text: "Where incidents leave their records, and where the estate is already described. Lore only reads from them, and changes nothing." },
  { id: "storage", label: "Storage", x: LEFT, y: Y_STORE, w: LW, h: STORE_H, kind: "label",
    text: "Where Lore keeps everything, in your own environment. The Machine Data Lake is the record of truth: records are kept as they came in, and what Lore makes is named by the time it was made, with earlier versions kept. The estate graph is built from the lake and can be rebuilt from it at any time; it is what a query walks, and what the runbooks point at. Below, the stores; above, what they hold.",
    eg: "E.g., Amazon S3, Azure Blob Storage or a Splunk MDL for the lake; FalkorDB, Neo4j or Amazon Neptune for the graph." },
  { id: "collection", label: "Collection", x: LEFT, y: Y_STEPS, w: LW, h: Y_METHODS + BH - Y_STEPS, kind: "label",
    text: "How records get from your tools into the Machine Data Lake: the integration methods below, and the four collection steps above them. Read-only throughout: nothing goes back to the tools." },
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
  // and the graph
  { d: `M${(ix(0) + ix(1) + SB) / 2},${Y_ENGINE + ENGINE_H + 2} V${Y_STORE - 2}`, two: true },
  // the graph is built from the lake
  { d: `M${LAKE_END},${Y_STORE_TECH + STOREBOX_H / 2} H${ix(0) - 2}` },
  // every source up into the integration methods
  ...SOURCES.map((s) => ({ d: `M${s.x + s.w / 2},${Y_SOURCES} V${Y_METHODS + 58}` })),
  // the steps in order
  { d: `M${sx(0) + SW},${Y_STEPS + BH / 2} H${sx(1) - 2}` },
  { d: `M${sx(1) + SW},${Y_STEPS + BH / 2} H${sx(2) - 2}` },
  { d: `M${sx(2) + SW},${Y_STEPS + BH / 2} H${sx(3) - 2}` },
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
