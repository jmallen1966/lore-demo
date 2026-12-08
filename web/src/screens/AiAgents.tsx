// The AI Lore uses (#/ai): Lore's own AI, eight fixed jobs, shown as five cards in the order of the steps. Choosing one
// shows what it reads, what it writes, what checks it, and the kind of model. None of the jobs decides what Lore does next.
import { FileCode2, FileText, ListChecks, Network, Tags } from "lucide-react";
import { Cards, type Card } from "./Cards";
import { WithLearnMore } from "./Explain";


const JOBS: Card[] = [
  { id: "replay", icon: FileText, name: "Replaying incidents", line: "Writes each incident's replay from its records, step by step.",
    parts: [["Reads", "Each incident's records exactly as pulled from your team's tools: the ticket, the alert, the pages, the chat."],
            ["Writes", "The replay: what broke and how it was fixed, every step in order with the caveats and rules that held it, what is still open, and every name the incident used."],
            ["Checked by", "Code checks every name and id in the replay is in the records. An expert reads every step in the Learn walk."],
            ["Kind of model", "Strongest."]] },
  { id: "estate", icon: Network, name: "Building the estate", line: "Matches the sources' records into one thing each, and settles what they disagree on.",
    parts: [["Reads", "Each source's newest clean load, side by side, and every match a person has already decided."],
            ["Writes", "Which records are one thing, each with a reason and sure or not; where the sources disagree on who acts, which value shows and why; which signal measures each agreement."],
            ["Checked by", "Code checks every record lands in exactly one group and joins only standing groups, sends the problems back once, and flags what is still wrong. A person settles Needs you."],
            ["Kind of model", "Strongest."]] },
  { id: "adapter", icon: FileCode2, name: "Writing adapters", line: "Writes how to read each source, and a new version only when the source changes shape.",
    parts: [["Reads", "A sample pull of the source, the estate's schema, the research on how the source is framed, and the answers only a person can give."],
            ["Writes", "The adapter: the mapping from the source's shape to the estate, each rule with why; and the research and questions of an onboarding."],
            ["Checked by", "Code runs every draft on the sample and reports what it maps and what it can't account for; a person approves the version in use."],
            ["Kind of model", "Strongest for the adapter; balanced for the onboarding conversation."]] },
  { id: "things", icon: Tags, name: "Settling names", line: "Groups a replay's names into things, and places each on the estate.",
    parts: [["Reads", "The replay, its referenced names with what their ids gave on the estate, the estate, and what people decided in other incidents."],
            ["Writes", "Which names are one thing, sure or not; then for each thing, where it is on the estate, new, or none, with the chat about it."],
            ["Checked by", "Code holds names on one estate thing together and flags a grouping that breaks the rules. The expert confirms each thing, or moves a name."],
            ["Kind of model", "Strongest."]] },
  { id: "learn", icon: ListChecks, name: "Placing steps", line: "Suggests where each step of a replay goes on the estate, and what it teaches.",
    parts: [["Reads", "The replay, the estate, the things as settled, and every decision people have made so far."],
            ["Writes", "For each step: the estate thing it is on or a short list, what it teaches, or a fix to the step itself; and the chat with the expert about it."],
            ["Checked by", "The expert agrees, changes or moves on, step by step; every decision is kept at once."],
            ["Kind of model", "Strongest."]] },
];

export default function AiAgentsScreen() {
  return (
    <WithLearnMore here="ai" title="The AI Lore uses"
      intro="Eight fixed jobs, each with written instructions. Seven are a single model call; the onboarding research searches the web, each point cited. None decides what Lore does next.">
    <div className="hiw">
      <p className="ailead">Lore's own AI reads and writes. Your team's AI assistants are a different thing: see <a href="#/agents">The agents Lore serves</a>.</p>
      <Cards label="The AI Lore uses" cards={JOBS} />
      <p className="ainote">Code only gathers, checks and stores; it never writes the conclusions. When a check finds a reply wrong, the problems go
        back to the model once; what is still wrong is flagged for a person, never fixed.</p>
    </div>
    </WithLearnMore>
  );
}
