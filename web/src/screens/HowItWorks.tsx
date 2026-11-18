// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's six steps: a bold
// band of six numbered steps with one icon each, then each step's explanation in the column directly beneath it.
import { Group, Inbox, NotebookPen, RefreshCw, ShieldCheck, UserCheck, UserRound } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; text: string[]; passes: string };

const STEPS: Step[] = [
  { n: 1, name: "Gather", passes: "summaries",
    text: ["Lore collects the records an incident leaves in four places: monitoring, the ticket, on-call call-outs and chat.",
           "It follows the ticket's links to piece each incident together, then writes a summary and notes how it started."] },
  { n: 2, name: "Group", passes: "a group",
    text: ["Lore puts incidents that started the same way side by side.",
           "A person confirms which belong together."] },
  { n: 3, name: "Synthesize", passes: "a brief and a playbook",
    text: ["Lore reads every summary in the group and writes one brief of what they show together.",
           "From the brief it writes the playbook: what to check, how to find the cause, what to do."] },
  { n: 4, name: "Capture the unwritten", passes: "guardrails",
    text: ["From the same brief, Lore draws out the team's unwritten rules: what never to do, and what needs approval first.",
           "It drafts these before the playbook, so the playbook stays within them."] },
  { n: 5, name: "Validate", passes: "an approved virtual runbook",
    text: ["An audit checks the playbook and guardrails against the records and lists what's still unknown.",
           "A person reviews and approves each part."] },
  { n: 6, name: "Learn, again and again", passes: "back to the start",
    text: ["Each new incident joins its group, and steps 3 to 5 run again.",
           "The playbook sharpens, and over time the pattern library grows."] },
];

// The band: six bold numbered steps, each with one clear icon, flowing left to right as chevrons; the steps where a
// person decides carry a small person badge. New incidents loop back from the last step to the first.
const ICONS = [Inbox, Group, NotebookPen, ShieldCheck, UserCheck, RefreshCw];
const PERSON = new Set([2, 5]);

function Band() {
  return (
    <figure className="wlfig" aria-label="The six steps, in order: Gather, Group, Synthesize, Capture the unwritten, Validate, and Learn, again and again; a person decides at Group and Validate; new incidents loop back to the start.">
      <ol className="wlband">
        {STEPS.map((s, i) => {
          const Icon = ICONS[i];
          return (
            <li key={s.n} className="wlchev">
              <Icon className="wlicon" size={34} strokeWidth={1.75} aria-hidden="true" />
              <span className="wlchevnum">{s.n}</span>
              <span className="wlchevname">{s.name}</span>
              {PERSON.has(s.n) && <span className="wlbadge" title="A person decides here"><UserRound size={14} strokeWidth={2.2} aria-hidden="true" /></span>}
            </li>
          );
        })}
      </ol>
      <div className="wlloop" aria-hidden="true"><span>new incidents</span></div>
    </figure>
  );
}

export default function HowItWorksScreen() {
  return (
    <WithLearnMore here="how" title="What Lore does"
      intro="Lore gathers your incident records and writes up how your team really works, unwritten rules included.">
    <div className="hiw">
      <Band />
      <ol className="wlsteps">
        {STEPS.map((s) => (
          <li key={s.n}>
            <div className="wlhead"><span className="wlnum">{s.n}</span><strong>{s.name}</strong></div>
            {s.text.map((p, k) => <p key={k}>{p}</p>)}
            <div className="wlpasses">Passes on: {s.passes}</div>
          </li>
        ))}
      </ol>
    </div>
    </WithLearnMore>
  );
}
