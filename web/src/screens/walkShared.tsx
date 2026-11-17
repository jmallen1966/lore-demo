// Shared by the walk and the virtual runbook views.
export type Ev = { id: string; at: string; source: string; who: string; text: string; incident?: string };

export const VERDICT: Record<string, string> = { followed: "Followed", followed_with_condition: "Followed, with an added condition",
  followed_late: "Followed late", checked_not_needed: "Checked, not needed", not_applicable: "Not applicable",
  skipped: "Skipped", done_differently: "Done differently", partially_followed: "Partially followed",
  done_unneeded: "Done, though not needed", undetermined: "Undetermined" };
const ROLE: Record<string, string> = { incident_commander: "Incident commander", sre_on_call: "SRE on call", sre: "SRE",
  senior_sre: "Senior SRE", dba_on_call: "DBA on call", approver: "Approver", communications_support: "Communications / support",
  automation: "Automation", other: "Other" };
export const role = (r: string) => ROLE[r] || r;

export function Quote({ e }: { e: Ev }) {
  return <div className="quoteline"><span className="muted">{e.incident ? `${e.incident} · ` : ""}{e.who || e.source}, {e.at}, {e.source} · {e.id}</span> “{e.text}”</div>;
}
