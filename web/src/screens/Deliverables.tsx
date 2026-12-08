// What you get: the four deliverables as a row of tiles, each with its icon, name and what it is. Choosing a tile
// shows what it is on a sheet below; Playbooks is chosen first.
import { useState } from "react";
import { FileSearch, Library, ListChecks, ShieldCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Item = { id: string; icon: LucideIcon; title: string; line: string; what: string };
export const ITEMS: Item[] = [
  { id: "playbooks", icon: ListChecks, title: "Playbooks", line: "The steps to follow for each kind of incident.",
    what: "The steps a responder follows for one kind of incident: what to check, how to find the cause, and what to do for each cause." },
  { id: "guardrails", icon: ShieldCheck, title: "Guardrails", line: "What never to do, and what needs approval first.",
    what: "What never to do, and what needs approval first, each with who approves. Each one waits for a person to approve it." },
  { id: "audit", icon: FileSearch, title: "Audit trail", line: "Where every line came from, and what's still unknown.",
    what: "Where every line came from, what the records don't show, and the questions for the experts who handled the incidents." },
  { id: "patterns", icon: Library, title: "Pattern library", line: "Proven playbooks other teams can start from.",
    what: "Proven playbooks, generalized so other teams and organizations can start from what works, not a blank page." },
];

export default function DeliverablesScreen() {
  const [pick, setPick] = useState("playbooks");
  const chosen = ITEMS.find((i) => i.id === pick) || ITEMS[0];
  return (
    <WithLearnMore here="get" title="What you get" intro="What to do, what never to do, and why, plus proven patterns any team can start from.">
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
      <p className="ainote">Playbooks, guardrails and the audit trail together make the virtual runbook.</p>
    </div>
    </WithLearnMore>
  );
}
