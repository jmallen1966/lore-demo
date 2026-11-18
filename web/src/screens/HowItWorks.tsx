// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's five steps: a bold
// band of five numbered steps, then, beneath each step, what it produces (an icon and its name) and
// what Lore does in it.
import { FileCheck, FileText, Files, ListChecks, RefreshCw, ShieldCheck, TrendingUp, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState } from "react";
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; person?: boolean; makes: string; makesIcons: LucideIcon[]; does: string; passes: string };

export const STEPS: Step[] = [
  { n: 1, name: "Reconstruct", passes: "A summary of each incident, to Correlate.", makes: "A comprehensive summary of each incident", makesIcons: [FileText],
    does: "Starts from each ticket and follows its links across your tools to the matching alert, on-call call-out and chat, then writes one summary of what happened and how it started." },
  { n: 2, name: "Correlate", passes: "The consolidated brief, to Synthesize.", person: true, makes: "A consolidated brief of similar incidents", makesIcons: [Files],
    does: "Finds incidents that started the same way, using a similarity search. Once a person confirms the group, Lore writes one brief of what the incidents share and where they differ." },
  { n: 3, name: "Synthesize", passes: "The guardrails and the playbook, to Validate.", makes: "Guardrails and a playbook", makesIcons: [ShieldCheck, ListChecks],
    does: "From the brief, Lore first draws out the rules your team follows but never wrote down: what never to do, and what needs approval first. Then it writes the playbook within them: what to check, and what to do for each cause." },
  { n: 4, name: "Validate", passes: "The expert-validated virtual runbook, ready for your team to use.", person: true, makes: "An expert-validated virtual runbook", makesIcons: [FileCheck],
    does: "Checks every line of the guardrails and playbook against the records and lists the gaps as questions. An expert who handled the incidents answers them, adding the tribal knowledge the records never held, and confirms each part." },
  { n: 5, name: "Learn, again and again", passes: "Each new incident, back through Correlate, Synthesize and Validate.", makes: "Growing confidence in every playbook", makesIcons: [TrendingUp],
    does: "Runs each new incident through steps 2 to 4 again and counts the incidents behind every guardrail and playbook step, so you can see which parts are proven and confidence grows with the evidence. Proven playbooks also join the pattern library." },
];

// The five steps as cards, like the other section pages: each carries its number, name and what it produces (its
// icon and name), and small arrows between the cards keep the order visible. The steps where a person decides carry a
// person badge. Choosing a card shows that step on the sheet below. New incidents loop back from the last step.
export default function HowItWorksScreen() {
  const [pick, setPick] = useState(1);
  const s = STEPS.find((x) => x.n === pick) || STEPS[0];
  const at = ((s.n - 0.5) * 100) / STEPS.length;
  return (
    <WithLearnMore here="how" title="What Lore does"
      intro="Lore reconstructs your past incidents and writes up how your team really works, unwritten rules included.">
    <div className="hiw">
      <div className="dtiles dtiles5 wlcards" role="tablist" aria-label="The five steps, in order">
        {STEPS.map((x) => {
          const on = x.n === s.n;
          return (
            <button key={x.n} role="tab" aria-selected={on} aria-controls="step-detail" className={"dtile wlcard" + (on ? " on" : "")}
              onClick={() => setPick(x.n)}>
              {x.person && <span className="wlbadge" title="A person decides here"><UserRound size={14} strokeWidth={2.2} aria-hidden="true" /></span>}
              <span className="wlmakeicons">{x.makesIcons.map((I, k) => <span key={k} className="wlmakeicon"><I size={26} strokeWidth={1.75} aria-hidden="true" /></span>)}</span>
              <strong><span className="wlcardnum">{x.n}</span> {x.name}</strong>
              <span className="dtilewhat">{x.makes}</span>
            </button>
          );
        })}
      </div>
      <div className="wlloop wlloopcards" aria-hidden="true">
        <span className="wllooppill"><RefreshCw size={16} strokeWidth={2.2} /> Every new incident goes round again</span>
      </div>
      <div id="step-detail" role="tabpanel" className="dlvex dlvsheet wlsheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What Lore does</div><p>{s.does}</p></div>
        <div><div className="dlvsub">Passes to</div><p>{s.passes}</p></div>
      </div>
    </div>
    </WithLearnMore>
  );
}
