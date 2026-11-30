// Help text for the Machine Data Lake: what each kind of thing in it is for, in one or two plain sentences. Opening a
// kind's folder shows its text above the file list; opening one of its files shows the file's text above the file.
// Edit the wording here; the Lake page only shows it.
//   folder: the folder the text belongs to (and every folder inside it, unless a deeper one has its own).
//   files:  for a file kind, its name inside an incident's or a group's folder, or its full key at the top of the lake.

export type Kind = { label: string; note: string; folder?: string; files?: string[] };

export const KINDS: Kind[] = [
  { label: "Sources", folder: "sources/",
    note: "Where Lore learns from: the records your team already keeps, exactly as each system holds them. Together they tell each incident from every side. Today that's ITSI noticing the problem, ServiceNow opening the ticket, PagerDuty calling the on-call engineer and the team working it in Slack; more tools can be added. Lore only reads them; it never changes them." },
  { label: "ServiceNow", folder: "sources/servicenow/", note: "The incident tickets, the record of account. Each holds what was reported, on which service, its priority and the team it was assigned to. It also holds the work notes the responders left as they went, every change to its state, priority and assignee, and how it was closed: the close code, the close notes and any problem record raised to fix the cause for good. Lore starts from each ticket and follows its links to the monitoring, the pages and the chat." },
  { label: "Slack", folder: "sources/slack/", note: "The incident channels, one opened for each incident, where the responders worked it together. PagerDuty and the other tools post into them as they go. Here the team said what they checked, what they ruled out, what they held back from and why. Most of what the team knows, and never writes in a ticket, is said here." },
  { label: "PagerDuty", folder: "sources/pagerduty/", note: "The pages. Each incident is raised on a service and routed by its escalation policy to the engineer on call. Its log records who was notified, who acknowledged and when, who was brought in, every change of priority, the status updates sent out, and when it was resolved. It shows who owns each kind of problem, and how fast the right people were on it." },
  { label: "ITSI", folder: "sources/itsi/", note: "The monitoring. Splunk ITSI watches each service through its KPIs (error rate, connections, latency) and raises an event whenever one crosses its threshold. Related events are grouped into one episode, the whole alert storm as a single problem, which opens the ticket. It shows what broke first, what followed, and when it cleared." },

  { label: "Incidents", folder: "incidents/",
    note: "One folder per past incident, everything Lore knows about it in one place. The ticket and every record linked to it, from whichever tools the team used, are copied in exactly as pulled. Beside them is the replay Lore pieced together from them, every source in one order from first alert to resolution, checked so nothing said or done is lost. It comes in two forms: replay.json for the machine and summary.md for people. A short statement of the incident is used to find others like it." },
  { label: "Extracts", folder: "incidents/*/extracts/",
    note: "The working steps of the replay, each kept so it can be checked: every source read into the same structured records, one file per source; all of them merged into one order; the records grouped into acts, the things the team did, checked, decided or waited on; the guardrails the team kept to; the forks where they chose one path over another; and the table of acts. Each step is checked against the one before, so nothing is lost or added on the way." },
  { label: "ticket.json", files: ["incidents/ticket.json"], note: "The incident's ticket, copied in exactly as it was pulled from the ticketing system, with its work notes, its history of changes and how it was closed. It is where the incident's other records were found from. Lore never changes it; if the ticket changes at the source, the next pull brings in the new copy and the incident is replayed again." },
  { label: "Linked records", files: ["incidents/slack.json", "incidents/pagerduty.json", "incidents/itsi.json"],
    note: "A record from another tool the team used on this incident, found by following the links from the ticket and copied in exactly as pulled. Today that means the chat channel, the page or the monitoring episode; as more tools are connected, their records sit here too. If a link can't be followed, the incident is replayed without that record and the gap is shown." },
  { label: "replay.json", files: ["incidents/replay.json"],
    note: "The replay for the machine: the incident pieced back together from every source, in one order from first alert to resolution. Each act, a thing the team did, checked, decided or waited on, carries the exact wording of every source that recorded it, so nothing rests on Lore's say-so. With it are the guardrails the team kept to and the forks where they chose one path over another. Everything Lore learns about this incident is built from here." },
  { label: "summary.md", files: ["incidents/summary.md"],
    note: "The same replay, written for people: a short account of what happened and how it was resolved, then the guardrails, the forks and a table of every act with the sources behind it. It is made to be read, questioned and corrected by the experts who were there, and every line traces back to replay.json." },
  { label: "similarity.json", files: ["incidents/similarity.json"],
    note: "A short statement of the incident, the symptom, the systems, the signals, the cause and the fix, written from the replay, and its vector. It is how Lore finds incidents that are really the same problem, however differently each was worded at the time." },
  { label: "manifest.json", files: ["incidents/manifest.json"], note: "The incident's record of what was pulled: the ticket, each linked record, which link it was found by, whether it could be read, and when. It is how Lore knows what this incident's replay rests on and what was missing." },

  { label: "Groups", folder: "groups/",
    note: "Incidents that are really the same problem, brought together as one kind of incident. Each group has a base incident, chosen by an expert from Lore's shortlist of the most complete, typical and recent, and a runbook made from it. The rest of the group is then checked against that runbook, so the runbook learns from every incident without starting from scratch each time." },
  { label: "group.json", files: ["groups/group.json"], note: "The group itself: the incidents in it, the likeness that brought them together, the base incident, and the expert who chose it and when." },
  { label: "runbook.json", files: ["groups/runbook.json"],
    note: "The runbook for the machine, made from the base incident: its acts turned into plain steps in order, each taken by a role rather than a named person, with no clock times and the chatter left out. Every fork and guardrail stays with its step, and every step traces back to the acts it came from. The group's other incidents are compared against it." },
  { label: "runbook.md", files: ["groups/runbook.md"], note: "The same runbook, written for people: how this kind of incident starts, the steps in order and who takes each, then the forks and the guardrails. It is made for the experts to read, question and correct." },

  { label: "Ingest", folder: "ingest/", note: "The last pull from the ticketing system: when it ran, the date it pulled from, and which tickets it brought in. Each ticket pulled becomes an incident folder, with its linked records and its replay." },
  { label: "experts.json", files: ["experts.json"], note: "The people who can sign in to Lore, and their titles: the experts who choose a group's base, answer what the records couldn't, and sign off what Lore learned." },
];

const inside = (key: string) => key.replace(/^(incidents|groups)\/[^/]+\//, "$1/");   // incidents/INC1/x -> incidents/x
const star = (path: string) => path.replace(/^(incidents|groups)\/[^/]+\//, "$1/*/");  // incidents/INC1/x/ -> incidents/*/x/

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
