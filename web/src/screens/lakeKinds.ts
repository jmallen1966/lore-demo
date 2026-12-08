// Help text for the Machine Data Lake: what each kind of thing in it is for, in one or two plain sentences. Opening a
// kind's folder shows its text above the file list; opening one of its files shows the file's text above the file.
// Edit the wording here; the Lake page only shows it.
//   folder: the folder the text belongs to (and every folder inside it, unless a deeper one has its own).
//   files:  the files the text also belongs to: a name inside an incident's folder, or a full key at the top of the
//           lake. A source's text is also its record's text in an incident's inputs/.

export type Kind = { label: string; note: string; folder?: string; files?: string[] };

export const KINDS: Kind[] = [
  { label: "Sources", folder: "sources/",
    note: "Where Lore learns from: the records your team already keeps, exactly as each system holds them. For the incidents, ITSI noticing the problem, ServiceNow opening the ticket, PagerDuty calling the on-call engineer and the team working it in Slack. For the estate, the CMDB for what exists and depends on what, ITSI for the signals, Workday for teams and people, PagerDuty for who is paged; a source added on the Onboarding tab lands under onboarded/. Lore only reads them; it never changes them." },
  { label: "ServiceNow", folder: "sources/servicenow/", note: "The incident tickets, the record of account. Each holds what was reported, on which service, its priority and the team it was assigned to. It also holds the work notes the responders left as they went, every change to its state, priority and assignee, and how it was closed: the close code, the close notes and any problem record raised to fix the cause for good. Lore starts from each ticket and follows its links to the monitoring, the pages and the chat." },
  { label: "Slack", folder: "sources/slack/", files: ["incidents/inputs/slack.json"], note: "The incident channels, one opened for each incident, where the responders worked it together. PagerDuty and the other tools post into them as they go. Here the team said what they checked, what they ruled out, what they held back from and why. Most of what the team knows, and never writes in a ticket, is said here." },
  { label: "PagerDuty", folder: "sources/pagerduty/", files: ["incidents/inputs/pagerduty.json"], note: "The pages. Each incident is raised on a service and routed by its escalation policy to the engineer on call. Its log records who was notified, who acknowledged and when, who was brought in, every change of priority, the status updates sent out, and when it was resolved. It shows who owns each kind of problem, and how fast the right people were on it." },
  { label: "ITSI", folder: "sources/itsi/", files: ["incidents/inputs/itsi.json"], note: "The monitoring. Splunk ITSI watches each service through its KPIs (error rate, connections, latency) and raises an event whenever one crosses its threshold. Related events are grouped into one episode, the whole alert storm as a single problem, which opens the ticket. It shows what broke first, what followed, and when it cleared." },

  { label: "Incidents", folder: "incidents/",
    note: "One folder per past incident, everything Lore knows about it in one place. inputs/ holds the ticket and every record linked to it, from whichever tools the team used, exactly as pulled. replay/ holds what Lore pieced together from them: the replay, and the AI's work on it in the Learn walk." },
  { label: "Inputs", folder: "incidents/*/inputs/",
    note: "What was pulled for this incident, exactly as each tool holds it: the ticket and every record linked to it, one file per source, and pull.json, the record of the pull. Lore never changes them; everything in replay/ is made from them." },
  { label: "ticket.json", files: ["incidents/inputs/ticket.json"], note: "The incident's ticket, copied in exactly as it was pulled from the ticketing system, with its work notes, its history of changes and how it was closed. It is where the incident's other records were found from. Lore never changes it; if the ticket changes at the source, the next pull brings in the new copy and the incident is replayed again." },
  { label: "pull.json", files: ["incidents/inputs/pull.json"], note: "The record of the pull: each link followed from the ticket, what it was found by, whether the record could be read, and when. It shows what the replay rests on, and what was missing." },
  { label: "Replay", folder: "incidents/*/replay/",
    note: "What Lore made from the inputs: replay.md, the replay for people and for the Learn walk, and under learn/ the AI's work on it: the names grouped into things, where each thing goes on the estate, and its suggestion for each step, each named by the time it was made. A confirmed replay is kept beside the original as a new version." },
  { label: "replay.md", files: ["incidents/replay/replay.md"],
    note: "The replay: the incident pieced back together from its records, in four parts. What broke, who felt it, how it was fixed and how long it took. The timeline, every step in order, each an alert, a check, an action, a caveat, a rule, a call or a result, with what belongs to a step under it, so each thread reads to its end. What the records leave open. And every name the incident used, with its ids, to check against the estate. Everything Lore learns about this incident starts from here." },

  { label: "Estate", folder: "estate/",
    note: "The estate as Lore built it from the sources, build by build. Each build folder holds the loads it read, which records the AI judged to be one thing and why, what it settled where the sources disagreed, the trust table it applied, and the estate as written to the graph. decisions/ holds what people decided on the estate, one file each, with who and when; trust/ the trust table's versions." },
  { label: "Adapters", folder: "adapters/",
    note: "How Lore reads each source: the adapter versions the AI wrote, each a mapping from the source's shape to the estate with why for each rule, and the decision that approved one. Every version is kept; a source changing shape gets a new one beside the old." },
  { label: "Learn", folder: "learn/",
    note: "Every decision an expert made walking a replay, one file each, with the incident and step as its evidence and who decided and when: the names confirmed, the things grouped, where each was placed, each step agreed or changed. A decision is about the estate and what people know, not about one incident, so they live here and every AI job reads them all." },
  { label: "Onboarding", folder: "onboarding/",
    note: "The sources added on the Onboarding tab, and each onboarding step by step: the research on how the source is framed, the sample, every adapter draft and the answers that shaped it, the test load, the approval." },
  { label: "Ingest", folder: "ingest/", note: "The record of the last pull from the sources: when it ran, the date it pulled from, and which incidents it brought in." },
  { label: "experts.json", files: ["experts.json"], note: "The people who can sign in to Lore, and their titles: the experts who walk the replays, answer what the records couldn't, and confirm what Lore learned." },
];

const inside = (key: string) => key.replace(/^(incidents)\/[^/]+\//, "$1/");   // incidents/INC1/x -> incidents/x
const star = (path: string) => path.replace(/^(incidents)\/[^/]+\//, "$1/*/");  // incidents/INC1/x/ -> incidents/*/x/

// The help for a folder: the deepest kind whose folder it is, or lies in.
export function folderHelp(prefix: string): Kind | undefined {
  if (!prefix) return undefined;
  return KINDS.filter((k) => k.folder && (prefix.startsWith(k.folder) || star(prefix).startsWith(k.folder)))
    .sort((a, b) => b.folder!.length - a.folder!.length)[0];
}

// The help for a file, where it has its own.
export function fileHelp(key: string): Kind | undefined {
  return KINDS.find((k) => k.files?.includes(inside(key)));
}
