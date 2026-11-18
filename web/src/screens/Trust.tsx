// Why trust it (#/trust): the Overview's five trust points as a row of tiles (icon, name, one line), always on screen,
// like the other section pages. Choosing one shows a sheet below with what it means, how Lore does it, and how to see
// it for yourself; Traceable is chosen first.
import { useState } from "react";
import { Database, Link, MessageCircleQuestion, OctagonX, UserCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Point = { id: string; icon: LucideIcon; name: string; line: string; means: string; how: string; see: string };

export const POINTS: Point[] = [
  { id: "traceable", icon: Link, name: "Traceable", line: "Every step and guardrail points back to the incidents behind it.",
    means: "You can follow any step, rule or reason back to the alerts, tickets, call-outs and chat behind it.",
    how: "The audit trail names the incidents behind every step and guardrail, and the reason as recorded. An automatic check marks, in plain view, any cited incident that doesn't belong to that runbook.",
    see: "Look up any step in the audit trail, and open its original records in the Machine Data Lake." },
  { id: "people", icon: UserCheck, name: "People decide", line: "Nothing takes effect until a person approves it.",
    means: "Lore drafts; people decide.",
    how: "An expert who handled the incidents checks each runbook in an interview. A person approves every guardrail; until then, it is marked \"not yet approved\".",
    see: "See whether each guardrail has been approved." },
  { id: "gaps", icon: MessageCircleQuestion, name: "Honest about gaps", line: "Lore says what it doesn't know.",
    means: "Where the records are silent, the runbook says so.",
    how: "Every runbook lists what wasn't recorded, shows how many incidents took each step (such as \"3 of 4\"), and turns the gaps into questions for the experts.",
    see: "Read the \"Not recorded\" list and the counts in each runbook." },
  { id: "guardrails", icon: OctagonX, name: "Guardrails that hold", line: "Ordinary software, not AI, stops forbidden steps.",
    means: "Whether a step is allowed never depends on what an AI assistant says.",
    how: "Ordinary software, not AI, checks each step an AI assistant proposes against the approved guardrails.",
    see: "See each blocked step and the guardrail that stopped it." },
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
      intro="Every line is traceable, people approve every rule, and Lore says what it doesn't know.">
    <div className="hiw">
      <div className="dtiles dtiles5" role="tablist" aria-label="Why trust it">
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
