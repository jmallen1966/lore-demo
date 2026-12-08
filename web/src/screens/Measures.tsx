// What gets better (#/better): the Overview's six outcomes as a row of tiles (icon, name, one line), always on screen,
// like What you get and Who uses it. Each outcome is a different kind of gain. Choosing one shows a sheet below with
// what changes, how you'll see it, and where the numbers come from; Faster recovery is chosen first. Lore counts; it
// doesn't score confidence.
import { useState } from "react";
import { BookOpen, Bot, ListChecks, ShieldCheck, Timer, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Outcome = { id: string; icon: LucideIcon; name: string; line: string; changes: string; see: string; from: string };

export const OUTCOMES: Outcome[] = [
  { id: "recovery", icon: Timer, name: "Faster recovery", line: "Repeat incidents are fixed sooner, from steps that worked before.",
    changes: "Repeat incidents are resolved sooner, because your team starts from the steps that worked last time instead of working them out again, including the checks that found the cause last time.",
    see: "The time from ticket opened to resolved, for each problem, before and after it has a runbook its experts confirmed, tracked over time.",
    from: "The ticket times Lore already collects." },
  { id: "mistakes", icon: ShieldCheck, name: "Fewer costly mistakes", line: "Actions known to make things worse are ruled out up front.",
    changes: "The actions your team knows can make things worse, such as switching to the backup system at the wrong moment or restarting a system that is already overloaded, are written down as rules for everyone, with the reasons. When an AI assistant proposes one, it is blocked before it happens.",
    see: "Fewer incidents where a forbidden action was taken anyway, and a count of the steps the guardrail check blocked.",
    from: "The rules on each action, and each time one was broken, recorded incident by incident." },
  { id: "consistent", icon: ListChecks, name: "One way of responding", line: "Each kind of incident is handled the same proven way.",
    changes: "Each kind of incident is handled the same proven way, so you can count on how it will go and roughly how long it will take.",
    see: "More incidents of each problem following the runbook's usual steps, and fewer that drag on far longer than usual.",
    from: "Lore's tally of how often each action was tried and worked, and the ticket times." },
  { id: "knowhow", icon: BookOpen, name: "Know-how that stays", line: "Your experts' rules and reasons are written down and kept.",
    changes: "The rules and reasons that lived only in your experts' heads are captured, checked and kept, so the team keeps them when people move on.",
    see: "More signals with a runbook, more actions with their caveats and rules written down and confirmed, and fewer names and steps waiting for an expert.",
    from: "The estate, and the decisions experts made walking each replay." },
  { id: "people", icon: Users, name: "Less reliance on a few people", line: "More people can handle each kind of incident, newcomers included.",
    changes: "Newcomers learn how the team really works, and why, from the runbooks and the estate before their first call-out. So each kind of incident stops resting on the same few people.",
    see: "More different people resolving each kind of incident, not the same few every time.",
    from: "Who resolved each ticket, in the ticket records." },
  { id: "ai", icon: Bot, name: "AI assistants ready for real work", line: "AI assistants are tested on past incidents before they're trusted.",
    changes: "AI assistants are tested on past incidents before they touch a live one. They are trusted with more of the work only as they show they act as your team would, and always within the guardrails.",
    see: "How often an assistant picks the step your team picked on past incidents, and how far up the trust ladder each action has climbed: suggest, approve, tell, or auto.",
    from: "Past incidents played back step by step, and your team's sign-off on each step." },
];

export const BETTER_HEADLINE = "Faster fixes, fewer costly mistakes, and no more waiting for the one person who knows.";

export default function MeasuresScreen() {
  const [pick, setPick] = useState(OUTCOMES[0].id);
  const chosen = OUTCOMES.find((m) => m.id === pick) || OUTCOMES[0];
  const at = ((OUTCOMES.indexOf(chosen) + 0.5) * 100) / OUTCOMES.length;
  return (
    <WithLearnMore here="better" title="What gets better" intro={BETTER_HEADLINE}>
    <div className="hiw">
      <div className="dtiles dtiles6" role="tablist" aria-label="What gets better">
        {OUTCOMES.map((m) => {
          const Icon = m.icon;
          const on = m.id === chosen.id;
          return (
            <button key={m.id} role="tab" aria-selected={on} aria-controls="better-detail" className={"dtile" + (on ? " on" : "")}
              onClick={() => setPick(m.id)}>
              <span className="wlmakeicon"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
              <strong>{m.name}</strong>
              <span className="dtilewhat">{m.line}</span>
            </button>
          );
        })}
      </div>
      <div id="better-detail" role="tabpanel" className="dlvex dlvsheet whosheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What changes</div><p>{chosen.changes}</p></div>
        <div><div className="dlvsub">How you'll see it</div><p>{chosen.see}</p></div>
        <div><div className="dlvsub">Where the numbers come from</div><p>{chosen.from}</p></div>
      </div>
    </div>
    </WithLearnMore>
  );
}
