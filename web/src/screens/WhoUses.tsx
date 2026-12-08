// Who uses it (#/who): the Overview's six roles as a row of tiles (icon, name, one line), always on screen, like the
// What you get page. Choosing one shows a sheet below with what that role uses, when, and what changes; On-call staff
// is chosen first. The roles are not a sequence, so they carry no numbers.
import { useState } from "react";
import { Award, BellRing, Bot, ClipboardCheck, GraduationCap, PlugZap } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { WithLearnMore } from "./Explain";

type Role = { id: string; icon: LucideIcon; name: string; line: string; uses: string; when: string; changes: string };

export const ROLES: Role[] = [
  { id: "oncall", icon: BellRing, name: "On-call staff", line: "Follow the runbook for the alert that fired, and know what not to touch.",
    uses: "The runbook for the signal that fired: its checks and actions in order, with the caveats, the rules and who approves, and how often each action worked.",
    when: "From the first alert to closing the ticket.",
    changes: "They start from how the team handled this before, not from memory or an old manual, with the never-dos and the approvals in front of them." },
  { id: "experts", icon: Award, name: "Experts", line: "Walk each replay with Lore: settle the names, place the steps, add what the records never held.",
    uses: "The Learn tab: each replay waiting for them, the names Lore grouped and placed, every step with Lore's suggestion, and a chat to correct or add to it.",
    when: "Each time an incident is replayed, step by step; less each time, as the estate settles.",
    changes: "Their know-how is captured as decisions and kept, so the team still has it when they move on." },
  { id: "ai", icon: Bot, name: "AI assistants", line: "Get the right step at each moment, checked against the rules before acting.",
    uses: "The live briefing and the guardrail check.",
    when: "Throughout a live incident.",
    changes: "They work within the team's rules: a step a rule forbids, or one without the approval it needs, is blocked, and an action is carried out without asking only once a person has moved it up the trust ladder." },
  { id: "new", icon: GraduationCap, name: "New team members", line: "Learn how the team really works, not just the manual.",
    uses: "The runbooks and the estate: the steps, the reasons behind them, and who owns and approves what.",
    when: "While onboarding, before their first on-call shift.",
    changes: "They learn the steps and the reasons behind them, including the rules no one wrote down." },
  { id: "leads", icon: ClipboardCheck, name: "Team leads", line: "See what each incident added, what is still unconfirmed, and where the records fall short.",
    uses: "Needs you on the Estate tab, what each incident taught and who confirmed it, each action's record, and the gaps in the sources.",
    when: "When reviewing incidents and planning improvements.",
    changes: "They see what is proven and what rests on one incident in one place, and nothing an incident adds is in force until a person confirms it." },
  { id: "admins", icon: PlugZap, name: "Administrators", line: "Bring each source in once: Lore learns how to read it, and a person approves.",
    uses: "The Onboarding tab, a step at a time: the research on how the source is framed, a sample pull, the adapter Lore drafts and the questions only they can answer, a test load, approval.",
    when: "When a source is added, and when a source changes shape.",
    changes: "A new source is a few agreed steps, not a project; what Lore learns about its shape is kept as a version, never a one-off fix." },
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
