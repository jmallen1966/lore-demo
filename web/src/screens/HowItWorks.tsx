// What Lore does (its page id stays "how"): the machinery, organized entirely around the Overview's five steps: a bold
// band of five numbered steps, then, beneath each step, what it produces (an icon and its name) and
// what Lore does in it.
import { BellRing, FileText, GitBranch, ListChecks, Network, RefreshCw, ShieldCheck, TrendingUp, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState } from "react";
import { WithLearnMore } from "./Explain";

type Step = { n: number; name: string; line: string; person?: boolean; makes: string; makesIcons: LucideIcon[]; does: string; passes: string };

export const STEPS: Step[] = [
  { n: 1, name: "Map your estate", line: "Your services, signals, teams and rules, from the tools that already hold them, as one picture a person can check.",
    person: true, makes: "One picture of your estate", makesIcons: [Network],
    passes: "The estate, every thing with where it came from, to Replay past incidents and Learn with your experts.",
    does: "Lore reads the systems that already describe your environment: the CMDB for what exists and what depends on what, the monitoring tool for the signals and their thresholds, the HR system for teams and people, the paging tool for who is called and when. For each source it drafts an adapter from a sample pull, which a person approves. It then matches the records across sources into one thing each, saying why and how sure it is; each kind of fact is taken from the source you trust for it, with the others kept beside it. Anything unsure waits for a person, and a person can mark any thing verified." },
  { n: 2, name: "Replay past incidents", line: "Every past incident pieced back together from its records, from first alert to resolution.",
    makes: "A replay of each incident", makesIcons: [FileText],
    passes: "The replay, and every name it uses, to Learn with your experts.",
    does: "Lore starts from each ticket in your service desk and follows its links across your tools: the monitoring episode that fired, the pages and who answered, the chat where the team worked the problem. It keeps each record exactly as pulled, then writes one replay: what broke, who felt it and how it was fixed; a timeline of every step in order, the alerts, checks, actions, calls and results, with the caveats and rules that held them; what the records leave open; and every name the incident used, with its ids, to check against the estate." },
  { n: 3, name: "Learn with your experts", line: "An expert and Lore walk each replay together: every name settled on the estate, every step placed, and what the records never held added.",
    person: true, makes: "Decisions on every name and step", makesIcons: [ListChecks],
    passes: "What the incident taught, confirmed by an expert, to Grow the estate.",
    does: "Lore reads the replay with an expert who handled incidents like it. First the names: Lore looks each one up on the estate by its ids, groups the rest into things, and proposes where each belongs, sure or not. Then the steps: for each one, where it goes on the estate, a signal, an action, a rule, or a fix to the step itself. The expert agrees, changes it, or moves on; a chat beside the document adds what the records never held. Every agreement is a decision kept the moment it is made, and every later walk reads them, so Lore asks less as the estate settles." },
  { n: 4, name: "Grow the estate", line: "What each incident taught, on the estate: the actions, their caveats, the rules and who approves, and how each action fared.",
    person: true, makes: "Actions, caveats and rules on the estate", makesIcons: [GitBranch, ShieldCheck],
    passes: "A living runbook per problem, read off the estate, to Run it next time.",
    does: "Lore puts what the walk settled onto the estate: a signal's checks, an action and when it helps, the caveats on it, the rules that must hold first and who approves, a missing dependency. Each change is marked suggested, with the incident as its evidence, and never overwrites what a person has verified, until a person confirms it. For every action tried, Lore records whether it worked and counts those outcomes on the action, so the estate shows what is proven and what rests on one incident." },
  { n: 5, name: "Run it next time", line: "When an alert fires, the runbook for that signal: the steps, the caveats and the rules, for anyone on call, person or AI.",
    makes: "A living runbook per problem", makesIcons: [BellRing, TrendingUp],
    passes: "Each new incident, back through Replay past incidents, Learn with your experts and Grow the estate.",
    does: "A runbook is one thin thread on the estate: the signal it answers and its steps in order, each a check or an action, with the condition for each branch. Everything else is read off the estate as it stands: the caveats, the rules and their approvers, the owners, who is hurt upstream, and how often each action worked. When an alert fires, Lore finds the signal and the runbooks that start there, and shows the one that fits. Afterwards the incident is replayed like any other and updates the runbook it followed, so every incident strengthens it." },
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
