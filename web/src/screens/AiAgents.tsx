// The AI Lore uses (#/ai): Lore's own AI, seven fixed jobs, shown as four cards in the order of the steps. Choosing one
// shows what it reads, what it writes, what checks it, and the kind of model. None of the jobs is an agent.
import { FileSearch, FileText, FolderOpen, ShieldCheck } from "lucide-react";
import { Cards, type Card } from "./Cards";
import { WithLearnMore } from "./Explain";


const JOBS: Card[] = [
  { id: "reading", icon: FileText, name: "Reading incidents", line: "Summarizes each incident, and notes how it started.",
    parts: [["Reads", "Each incident's records, read from your team's tools: alert, ticket, call-outs, chat."],
            ["Writes", "A summary of the incident, and a short note of how it started, used to find similar incidents."],
            ["Checked by", "Each point in the summary cites the record it came from, and a person sees the summaries when confirming a group."],
            ["Kind of model", "Balanced for the summary, fast for the note."]] },
  { id: "briefing", icon: FolderOpen, name: "Briefing each group", line: "Names each group, and writes one brief of it.",
    parts: [["Reads", "The summaries of the incidents in the group."],
            ["Writes", "A short name for the group, and one consolidated brief of what its incidents share and where they differ."],
            ["Checked by", "A person confirms the group before the brief is written."],
            ["Kind of model", "Fast for the name, strongest for the brief."]] },
  { id: "drafting", icon: ShieldCheck, name: "Drafting guardrails and playbook", line: "Draws out the guardrails, then writes the playbook within them.",
    parts: [["Reads", "The brief, then the guardrails it drafted."],
            ["Writes", "The guardrails (what never to do, and what needs approval first), then the playbook."],
            ["Checked by", "Code checks each guardrail is complete and correctly set out, and shows any incident the playbook names from outside its group, never fixing it; the audit checks both; each guardrail stays a candidate until a person approves it."],
            ["Kind of model", "Strongest."]] },
  { id: "auditing", icon: FileSearch, name: "Auditing", line: "Checks the guardrails and playbook against the brief, and changes nothing.",
    parts: [["Reads", "The brief, the guardrails and the playbook."],
            ["Writes", "The audit trail: where each line came from, what doesn't match the brief, and questions for the expert."],
            ["Checked by", "An expert validates the virtual runbook in an interview."],
            ["Kind of model", "Strongest."]] },
];

export default function AiAgentsScreen() {
  return (
    <WithLearnMore here="ai" title="The AI Lore uses"
      intro="Seven fixed jobs, each a single model call with written instructions. None is an agent: none decides what to do next.">
    <div className="hiw">
      <p className="ailead">Lore's own AI reads and writes. Your team's AI assistants are a different thing: see <a href="#/agents">The agents Lore serves</a>.</p>
      <Cards label="The AI Lore uses" cards={JOBS} />
      <p className="ainote">Code only gathers, checks and stores; it never writes the conclusions. A job runs again only when its inputs change,
        so running it again with nothing new costs nothing.</p>
    </div>
    </WithLearnMore>
  );
}
