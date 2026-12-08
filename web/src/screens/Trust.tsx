// Why trust it (#/trust): the Overview's four trust points as a row of tiles (icon, name, one line), always on screen,
// like the other section pages. Choosing one shows a sheet below with what it means, how Lore does it, and how to see
// it for yourself; Traceable is chosen first.
import { useState } from "react";
import { Database, Link, OctagonX, UserCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Point = { id: string; icon: LucideIcon; name: string; line: string; means: string; how: string; see: string };

export const POINTS: Point[] = [
  { id: "traceable", icon: Link, name: "Traceable", line: "Every step, rule and fact points back to the records and decisions behind it.",
    means: "You can follow any step, rule or fact back to the alerts, tickets, call-outs and chat behind it, and to the person who confirmed it.",
    how: "Every fact on the estate carries the source it came from, with the other sources' values kept beside it. Everything an incident teaches carries that incident as its evidence. Every decision is kept with who made it and when, and the AI reads them all.",
    see: "Open any thing on the Estate tab and see where each fact came from; open a replay and the records it was made from, in the Machine Data Lake." },
  { id: "people", icon: UserCheck, name: "People decide", line: "Nothing takes effect until a person confirms it.",
    means: "Lore proposes, and says how sure it is; people decide.",
    how: "Whatever the AI is unsure of waits in Needs you. An expert confirms every name and every step of a replay in the Learn walk. What an incident adds to the estate stays marked suggested until a person verifies it, and never overwrites what a person has verified.",
    see: "See what is waiting in Needs you, and on each replay how much is still to confirm." },
  { id: "guardrails", icon: OctagonX, name: "Guardrails that hold", line: "Ordinary software, not AI, stops forbidden steps.",
    means: "Whether a step is allowed never depends on what an AI assistant says.",
    how: "Ordinary software, not AI, checks each step an AI assistant proposes against the rules a person has confirmed.",
    see: "See each blocked step and the rule that stopped it." },
  { id: "data", icon: Database, name: "Your data stays yours", line: "Lore only reads your tools, and stores everything in your own environment.",
    means: "Lore never changes your team's tools, and your incident history is stored in your own environment.",
    how: "Lore's access to your tools is read-only. What it gathers and makes is stored in a data lake in your environment, and the AI service sees only the records each task needs.",
    see: "Browse the original records Lore has gathered, in the Machine Data Lake." },
];

export default function TrustScreen() {
  const [pick, setPick] = useState(POINTS[0].id);
  const chosen = POINTS.find((p) => p.id === pick) || POINTS[0];
  const at = ((POINTS.indexOf(chosen) + 0.5) * 100) / POINTS.length;
  return (
    <WithLearnMore here="trust" title="Why trust it"
      intro="Built from your own records, checked by your own experts, and proven again with every incident.">
    <div className="hiw">
      <div className="dtiles" role="tablist" aria-label="Why trust it">
        {POINTS.map((p) => {
          const Icon = p.icon;
          const on = p.id === chosen.id;
          return (
            <button key={p.id} role="tab" aria-selected={on} aria-controls="trust-detail" className={"dtile" + (on ? " on" : "")}
              onClick={() => setPick(p.id)}>
              <span className="wlmakeicon"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
              <strong>{p.name}</strong>
              <span className="dtilewhat">{p.line}</span>
            </button>
          );
        })}
      </div>
      <div id="trust-detail" role="tabpanel" className="dlvex dlvsheet whosheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What it means</div><p>{chosen.means}</p></div>
        <div><div className="dlvsub">How Lore does it</div><p>{chosen.how}</p></div>
        <div><div className="dlvsub">See for yourself</div><p>{chosen.see}</p></div>
      </div>
    </div>
    </WithLearnMore>
  );
}
