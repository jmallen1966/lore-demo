// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's five steps: a bold
// band of five numbered steps, then, beneath each step, what it produces (an icon and its name) and
// what Lore does in it.
import { FileCheck, FileText, Files, ListChecks, RefreshCw, ShieldCheck, TrendingUp, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState } from "react";
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; line: string; person?: boolean; makes: string; makesIcons: LucideIcon[]; does: string; passes: string };

export const STEPS: Step[] = [
  { n: 1, name: "Replay past incidents", line: "The foundation: every past incident pieced back together, from first alert to resolution.",
    passes: "A summary of each incident, with how it started, to Connect the dots.", makes: "A comprehensive summary of each incident", makesIcons: [FileText],
    does: "Lore starts from each ticket in your service desk and follows its links across your tools: the monitoring alert that fired, the on-call call-outs, and the chat where the team worked the problem. It reads them together and writes one summary of the incident: what happened, what the team checked and did, and how it ended. It also notes how the incident started, the fingerprint the next step uses to find similar ones." },
  { n: 2, name: "Connect the dots", line: "Incidents that are really the same problem, brought together into one picture. A person confirms the match.",
    passes: "The group's consolidated brief, to Write down the unwritten.", person: true, makes: "A consolidated brief of similar incidents", makesIcons: [Files],
    does: "Lore runs a similarity search on how each incident started, to find the ones that are really the same kind of problem, even when the alert or the server differs. A person reviews the set, sets how close a match must be, and confirms which incidents belong. Lore then reads every summary in the group and writes one consolidated brief: what the incidents share, where they differed, and what each one showed." },
  { n: 3, name: "Write down the unwritten", line: "Guardrails and a playbook from what your team actually did: what works, what never to do, and what needs approval first.",
    passes: "The guardrails and the playbook, still awaiting approval, to Ask the experts.", makes: "Guardrails and a playbook", makesIcons: [ShieldCheck, ListChecks],
    does: "From the brief, Lore first draws out the rules your team follows but never wrote down: what never to do, and what needs approval first, from whom and when. Each one waits for a person to approve it. Then it writes the playbook within those guardrails: the checks to run, how to tell the causes apart, and what to do for each cause, with a count of how many incidents took each step." },
  { n: 4, name: "Ask the experts", line: "An expert who handled the incidents answers what the records couldn't, adds the tribal knowledge, and signs off every part.",
    passes: "The expert-validated virtual runbook, ready for your team and its AI assistants to use.", person: true, makes: "An expert-validated virtual runbook", makesIcons: [FileCheck],
    does: "Lore's audit checks every line of the guardrails and playbook against the records: where each came from, what the records don't support, and what's still unknown. It turns the gaps into questions, grouped by who can answer them. An expert who handled the incidents answers them in an interview, adding the tribal knowledge the records never held, and confirms or corrects each part." },
  { n: 5, name: "Grow with confidence", line: "Every new incident strengthens the playbook, so anyone on call, person or AI, can act on it without waiting for an expert.",
    passes: "Each new incident, back through Connect the dots, Write down the unwritten and Ask the experts.", makes: "Growing confidence in every playbook", makesIcons: [TrendingUp],
    does: "Each new incident is reconstructed and correlated into its group, and the brief, guardrails and playbook are written and validated again. Lore counts how many incidents back each step and guardrail, so you can see which parts are proven and which rest on a single incident, and confidence grows with the evidence. Proven playbooks also join the pattern library, ready for other teams and organizations." },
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
      intro="Learn from your past. Keep what your experts know.">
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
              <span className="dtilewhat">{x.line}</span>
            </button>
          );
        })}
      </div>
      <div className="wlloop wlloopcards" aria-hidden="true">
        <span className="wllooppill"><RefreshCw size={16} strokeWidth={2.2} /> Every new incident goes round again</span>
      </div>
      <p className="wlkey"><span className="wlbadge wlkeybadge"><UserRound size={13} strokeWidth={2.2} aria-hidden="true" /></span> A person decides at this step.</p>
      <div id="step-detail" role="tabpanel" className="dlvex dlvsheet wlsheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What it produces</div><p>{s.makes}.</p></div>
        <div><div className="dlvsub">What Lore does</div><p>{s.does}</p></div>
        <div><div className="dlvsub">Passes to</div><p>{s.passes}</p></div>
      </div>
    </div>
    </WithLearnMore>
  );
}
