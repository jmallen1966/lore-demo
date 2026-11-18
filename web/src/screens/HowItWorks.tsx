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

// The band: five bold numbered steps flowing left to right as chevrons; the steps where a person decides carry a small
// person badge. Choosing a chevron shows that step on the sheet below, as on the other section pages; the chevrons stay
// a band, not tiles, because the steps are a sequence. New incidents loop back from the last step to the first.
function Band({ pick, onPick }: { pick: number; onPick: (n: number) => void }) {
  return (
    <figure className="wlfig" aria-label="The five steps, in order: Reconstruct, Correlate, Synthesize, Validate, and Learn, again and again; a person decides at Correlate and Validate; new incidents loop back to the start.">
      <ol className="wlband" role="tablist" aria-label="The five steps">
        {STEPS.map((s) => (
          <li key={s.n} className={"wlchev" + (s.n === pick ? " on" : "")} role="tab" aria-selected={s.n === pick} aria-controls="step-detail"
            tabIndex={0} onClick={() => onPick(s.n)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(s.n); } }}>
            <span className="wlchevnum">{s.n}</span>
            <span className="wlchevname">{s.name}</span>
            {s.person && <span className="wlbadge" title="A person decides here"><UserRound size={14} strokeWidth={2.2} aria-hidden="true" /></span>}
          </li>
        ))}
      </ol>
      <div className="wlloop" aria-hidden="true">
        <span className="wllooppill"><RefreshCw size={16} strokeWidth={2.2} /> Every new incident goes round again</span>
      </div>
    </figure>
  );
}

function Makes({ s }: { s: Step }) {
  return (
    <div className="wlmakes">
      <div className="wlmakeicons">{s.makesIcons.map((I, k) => <span key={k} className="wlmakeicon"><I size={26} strokeWidth={1.75} aria-hidden="true" /></span>)}</div>
      <strong>{s.makes}</strong>
    </div>
  );
}

export default function HowItWorksScreen() {
  const [pick, setPick] = useState(1);
  const s = STEPS.find((x) => x.n === pick) || STEPS[0];
  const at = ((s.n - 0.5) * 100) / STEPS.length;
  return (
    <WithLearnMore here="how" title="What Lore does"
      intro="Lore reconstructs your past incidents and writes up how your team really works, unwritten rules included.">
    <div className="hiw">
      <Band pick={pick} onPick={setPick} />
      <div id="step-detail" role="tabpanel" className="dlvex dlvsheet wlsheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What it produces</div><Makes s={s} /></div>
        <div><div className="dlvsub">What Lore does</div><p>{s.does}</p></div>
        <div><div className="dlvsub">Passes to</div><p>{s.passes}</p></div>
      </div>
      {/* On a phone the band is hidden, so every step is listed in full. */}
      <ol className="wlsteps">
        {STEPS.map((x) => (
          <li key={x.n}>
            <div className="wlhead"><span className="wlnum">{x.n}</span><strong>{x.name}</strong></div>
            <Makes s={x} />
            <p>{x.does}</p>
            <p className="wlpass">Passes to: {x.passes}</p>
          </li>
        ))}
      </ol>
    </div>
    </WithLearnMore>
  );
}
