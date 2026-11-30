// Help text for the Machine Data Lake: what each kind of thing in it is for, in one or two plain sentences. Opening a
// kind's folder shows its text above the file list; opening one of its files shows the file's text above the file.
// Edit the wording here; the Lake page only shows it.
//   folder: the folder the text belongs to (and every folder inside it, unless a deeper one has its own).
//   files:  for a file kind, its name inside an incident's or a group's folder, or its full key at the top of the lake.

export type Kind = { label: string; note: string; folder?: string; files?: string[] };

export const KINDS: Kind[] = [
  { label: "Sources", folder: "sources/",
    note: "The tools' own records, as each system holds them. Lore reads from here and never changes them." },
  { label: "ServiceNow", folder: "sources/servicenow/", note: "Incident tickets: what was reported, the work notes and how each was closed." },
  { label: "Slack", folder: "sources/slack/", note: "The chat channels where responders worked each incident." },
  { label: "PagerDuty", folder: "sources/pagerduty/", note: "The pages: who was called, when, and who acknowledged." },
  { label: "ITSI", folder: "sources/itsi/", note: "The monitoring episodes: what fired, on which service, against which threshold." },

  { label: "Incidents", folder: "incidents/",
    note: "One folder per past incident: everything Lore knows about it, from the records as pulled to the replay made from them." },
  { label: "Extracts", folder: "incidents/*/extracts/",
    note: "Each step of the replay, kept so it can be checked: every source as structured records, the merge into one order, the acts, the guardrails, the forks and the table." },
  { label: "ticket.json", files: ["incidents/ticket.json"], note: "The ticket exactly as pulled. Lore never changes it." },
  { label: "Linked records", files: ["incidents/slack.json", "incidents/pagerduty.json", "incidents/itsi.json"],
    note: "A record linked from the ticket, followed and kept as pulled: the chat, the pages or the monitoring episode." },
  { label: "replay.json", files: ["incidents/replay.json"],
    note: "The incident for the machine: its acts in order, each with the wording of every source that recorded it, with its guardrails and forks." },
  { label: "summary.md", files: ["incidents/summary.md"],
    note: "The same incident for people: what happened, the guardrails, the forks and every act, to read, question and correct." },
  { label: "similarity.json", files: ["incidents/similarity.json"],
    note: "A short statement of the incident (symptom, systems, signals, cause, fix) and its vector, used to find incidents like it." },
  { label: "manifest.json", files: ["incidents/manifest.json"], note: "What was pulled for the incident, when, and what has been done with it." },

  { label: "Groups", folder: "groups/",
    note: "Like incidents brought together as one kind of incident. Each group holds group.json (its incidents, the likeness that found them, the base incident and who chose it) and its runbook, made from the base: runbook.json for the machine, runbook.md for people." },
  { label: "group.json", files: ["groups/group.json"], note: "The incidents in the group, the likeness that found them, the base incident and who chose it." },
  { label: "runbook.json", files: ["groups/runbook.json"],
    note: "The base incident made generic, for the machine: steps in order by role, with its forks and guardrails. Other incidents are compared against it." },
  { label: "runbook.md", files: ["groups/runbook.md"], note: "The same runbook, for people to read and correct." },

  { label: "Ingest", folder: "ingest/", note: "The last pull: which tickets it covered, and from what date." },
  { label: "experts.json", files: ["experts.json"], note: "The people who can sign in, and their titles." },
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
