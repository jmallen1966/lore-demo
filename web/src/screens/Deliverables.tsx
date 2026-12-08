// What you get: the four deliverables as a row of tiles, each with its icon, name and what it is. Choosing a tile
// shows what it is on a sheet below; Runbooks is chosen first.
import { useState } from "react";
import { Link, ListChecks, Network, ShieldCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Item = { id: string; icon: LucideIcon; title: string; line: string; what: string };
export const ITEMS: Item[] = [
  { id: "runbooks", icon: ListChecks, title: "Runbooks", line: "A living runbook per problem: the checks and actions in order, strengthened by every incident.",
    what: "One runbook per problem, starting at the signal that fires: what to check, how to tell the causes apart, and what to do for each, with how often each action worked. Every incident of that problem updates it; an expert's work is never overwritten." },
  { id: "guardrails", icon: ShieldCheck, title: "Guardrails", line: "What needs approval first, from whom, and what never to do.",
    what: "The rules on each action: what must hold or who must approve before it goes ahead, and when it won't help or would make things worse, as your team said it. Each one waits for a person to confirm it." },
  { id: "estate", icon: Network, title: "The estate", line: "Your services, signals, teams and who is paged, as one picture.",
    what: "One picture of your environment from the tools that already hold it: what exists and what depends on what, the signals and their thresholds, the teams and people, who is paged and when. Each fact carries where it came from, and what your incidents taught sits on it." },
  { id: "evidence", icon: Link, title: "Evidence", line: "Every step, rule and fact points back to the records and decisions behind it.",
    what: "Behind every step the incidents that taught it, behind every fact the source it came from, behind every change the person who confirmed it and when. Nothing rests on Lore's say-so." },
];

export default function DeliverablesScreen() {
  const [pick, setPick] = useState("runbooks");
  const chosen = ITEMS.find((i) => i.id === pick) || ITEMS[0];
  return (
    <WithLearnMore here="get" title="What you get" intro="What to do, what never to do, and why, each traced to the incidents and the people behind it.">
    <div className="hiw">
      <div className="dtiles" role="tablist" aria-label="Deliverables">
        {ITEMS.map((i) => {
          const Icon = i.icon;
          const on = i.id === chosen.id;
          return (
            <button key={i.id} role="tab" aria-selected={on} aria-controls="dlv-example" className={"dtile" + (on ? " on" : "")}
              onClick={() => setPick(i.id)}>
              <span className="wlmakeicon"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
              <strong>{i.title}</strong>
              <span className="dtilewhat">{i.line}</span>
            </button>
          );
        })}
      </div>
      <div id="dlv-example" role="tabpanel" className="dlvex dlvsheet" style={{ ["--at" as string]: `${(ITEMS.indexOf(chosen) + 0.5) * 25}%` }}>
        <p className="dlvwhat">{chosen.what}</p>
      </div>
      <p className="ainote">A runbook holds only its order and conditions; the caveats, rules, owners and outcomes are read off the estate, so every runbook that touches an action shares one truth about it.</p>
    </div>
    </WithLearnMore>
  );
}
