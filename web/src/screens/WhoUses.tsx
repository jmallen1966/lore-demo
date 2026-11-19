// Who uses it (#/who): the Overview's six roles as a row of tiles (icon, name, one line), always on screen, like the
// What you get page. Choosing one shows a sheet below with what that role uses, when, and what changes; On-call staff
// is chosen first. The roles are not a sequence, so they carry no numbers.
import { useState } from "react";
import { Award, BellRing, Bot, Building2, ClipboardCheck, GraduationCap } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Role = { id: string; icon: LucideIcon; name: string; line: string; uses: string; when: string; changes: string };

export const ROLES: Role[] = [
  { id: "oncall", icon: BellRing, name: "On-call staff", line: "Follow the playbook, and know what not to touch.",
    uses: "The playbook and the guardrails for the kind of incident in front of them.",
    when: "From the first alert to closing the ticket.",
    changes: "They start from how the team handled this before, not from memory or an old manual, with the never-dos and the approvals in front of them." },
  { id: "experts", icon: Award, name: "Experts", line: "Fill in what the records missed, and confirm each runbook.",
    uses: "The audit trail's questions, and the drafted guardrails and playbook.",
    when: "In an interview, once a virtual runbook has been drafted.",
    changes: "Their know-how is captured and kept, so the team still has it when they move on." },
  { id: "ai", icon: Bot, name: "AI assistants", line: "Get the right step at each moment, checked against the guardrails before acting.",
    uses: "The live briefing and the guardrail check.",
    when: "Throughout a live incident.",
    changes: "They work within the team's rules: a step a guardrail forbids, or one without the approval it needs, is blocked." },
  { id: "new", icon: GraduationCap, name: "New team members", line: "Learn how the team really works, not just the manual.",
    uses: "The playbooks and their audit trail.",
    when: "While onboarding, before their first on-call shift.",
    changes: "They learn the steps and the reasons behind them, including the rules no one wrote down." },
  { id: "leads", icon: ClipboardCheck, name: "Team leads", line: "See where practice differs from the manual, and what's never been written down.",
    uses: "The audit trail and its questions for the experts.",
    when: "When reviewing incidents and planning improvements.",
    changes: "They see the gaps and the differences in one place, and every guardrail is approved by a person before the team follows it." },
  { id: "orgs", icon: Building2, name: "New organizations", line: "Compare how they handle incidents with proven playbooks, and build on them.",
    uses: "The pattern library.",
    when: "When setting up or reviewing how they handle incidents.",
    changes: "They start from what already works elsewhere, not a blank page." },
];

export default function WhoUsesScreen() {
  const [pick, setPick] = useState(ROLES[0].id);
  const chosen = ROLES.find((r) => r.id === pick) || ROLES[0];
  const at = ((ROLES.indexOf(chosen) + 0.5) * 100) / ROLES.length;
  return (
    <WithLearnMore here="who" title="Who uses it" intro="Your experts teach it once. Everyone else, from new hires to AI assistants, uses it from then on.">
    <div className="hiw">
      <div className="dtiles dtiles6" role="tablist" aria-label="Who uses it">
        {ROLES.map((r) => {
          const Icon = r.icon;
          const on = r.id === chosen.id;
          return (
            <button key={r.id} role="tab" aria-selected={on} aria-controls="who-detail" className={"dtile" + (on ? " on" : "")}
              onClick={() => setPick(r.id)}>
              <span className="wlmakeicon"><Icon size={26} strokeWidth={1.75} aria-hidden="true" /></span>
              <strong>{r.name}</strong>
              <span className="dtilewhat">{r.line}</span>
            </button>
          );
        })}
      </div>
      <div id="who-detail" role="tabpanel" className="dlvex dlvsheet whosheet" style={{ ["--at" as string]: `${at}%` }}>
        <div><div className="dlvsub">What they use</div><p>{chosen.uses}</p></div>
        <div><div className="dlvsub">When</div><p>{chosen.when}</p></div>
        <div><div className="dlvsub">What changes</div><p>{chosen.changes}</p></div>
      </div>
    </div>
    </WithLearnMore>
  );
}
