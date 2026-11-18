// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's five steps: a bold
// band of five numbered steps, then, beneath each step, what it produces (an icon and its name) and
// what Lore does in it.
import { FileCheck, FileText, Files, ListChecks, RefreshCw, ShieldCheck, TrendingUp, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; person?: boolean; makes: string; makesIcons: LucideIcon[]; does: string };

export const STEPS: Step[] = [
  { n: 1, name: "Reconstruct", makes: "A comprehensive summary of each incident", makesIcons: [FileText],
    does: "Starts from each ticket and follows its links across your tools to the matching alert, on-call call-out and chat, then writes one summary of what happened and how it started." },
  { n: 2, name: "Correlate", person: true, makes: "A consolidated brief of similar incidents", makesIcons: [Files],
    does: "Finds incidents that started the same way, using a similarity search. Once a person confirms the group, Lore writes one brief of what the incidents share and where they differ." },
  { n: 3, name: "Synthesize", makes: "Guardrails and a playbook", makesIcons: [ShieldCheck, ListChecks],
    does: "From the brief, Lore first draws out the rules your team follows but never wrote down: what never to do, and what needs approval first. Then it writes the playbook within them: what to check, and what to do for each cause." },
  { n: 4, name: "Validate", person: true, makes: "An expert-validated virtual runbook", makesIcons: [FileCheck],
    does: "Checks every line of the guardrails and playbook against the records and lists the gaps as questions. An expert who handled the incidents answers them, adding the tribal knowledge the records never held, and confirms each part." },
  { n: 5, name: "Learn, again and again", makes: "Growing confidence in every playbook", makesIcons: [TrendingUp],
    does: "Runs each new incident through steps 2 to 4 again and counts the incidents behind every guardrail and playbook step, so you can see which parts are proven and confidence grows with the evidence. Proven playbooks also join the pattern library." },
];

// The band: five bold numbered steps flowing left to right as chevrons, without icons (the deliverables below carry them); the steps where a
// person decides carry a small person badge. New incidents loop back from the last step to the first.
function Band() {
  return (
    <figure className="wlfig" aria-label="The five steps, in order: Reconstruct, Correlate, Synthesize, Validate, and Learn, again and again; a person decides at Correlate and Validate; new incidents loop back to the start.">
      <ol className="wlband">
        {STEPS.map((s) => {
          return (
            <li key={s.n} className="wlchev">
              <span className="wlchevnum">{s.n}</span>
              <span className="wlchevname">{s.name}</span>
              {s.person && <span className="wlbadge" title="A person decides here"><UserRound size={14} strokeWidth={2.2} aria-hidden="true" /></span>}
            </li>
          );
        })}
      </ol>
      <div className="wlloop" aria-hidden="true">
        <span className="wllooppill"><RefreshCw size={16} strokeWidth={2.2} /> Every new incident goes round again</span>
      </div>
    </figure>
  );
}

export default function HowItWorksScreen() {
  return (
    <WithLearnMore here="how" title="What Lore does"
      intro="Lore reconstructs your past incidents and writes up how your team really works, unwritten rules included.">
    <div className="hiw">
      <Band />
      <ol className="wlsteps">
        {STEPS.map((s) => (
          <li key={s.n}>
            <div className="wlhead"><span className="wlnum">{s.n}</span><strong>{s.name}</strong></div>
            <div className="wlmakes">
              <div className="wlmakeicons">{s.makesIcons.map((I, k) => <span key={k} className="wlmakeicon"><I size={26} strokeWidth={1.75} aria-hidden="true" /></span>)}</div>
              <strong>{s.makes}</strong>
            </div>
            <p>{s.does}</p>
          </li>
        ))}
      </ol>
    </div>
    </WithLearnMore>
  );
}
