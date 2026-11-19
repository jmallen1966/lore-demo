// What you get: the deliverables, each described and shown with a short excerpt taken live from the latest virtual
// runbook build in the lake, so the page always shows what Lore really produces. Code only picks the excerpts out
// (the first triage step and branch, the first guardrails, a few audit lines); it never rewrites them.
import { useEffect, useState } from "react";
import { FileSearch, Library, ListChecks, ShieldCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { get } from "../api";
import { WithLearnMore } from "./Explain";
import { Md } from "./Types";

type Constraint = { id: string; kind: string; action: string; wording: string; approver?: string; approval_state?: string };
type Build = { name: string; brief: { label?: string; incidents: string[] } | null;
  gates: { parsed: { constraints?: Constraint[] } | null } | null;
  procedure: { procedure: string } | null; audit: { audit: string } | null };
type GroupRow = { id: string; label: string; builds: string[] };

// The lines of one "## heading" section, up to the next "## ".
function section(text: string, heading: string): string[] {
  const lines = text.split("\n");
  const i = lines.findIndex((l) => l.startsWith("## " + heading));
  if (i < 0) return [];
  const j = lines.findIndex((l, k) => k > i && l.startsWith("## "));
  return lines.slice(i + 1, j < 0 ? undefined : j);
}
// From a section: the lines from the first line matching `start` up to (not including) the next line matching `stop`.
function block(lines: string[], start: RegExp, stop: RegExp): string {
  const i = lines.findIndex((l) => start.test(l));
  if (i < 0) return "";
  const j = lines.findIndex((l, k) => k > i && stop.test(l));
  return lines.slice(i, j < 0 ? undefined : j).join("\n").trim();
}

function excerpts(b: Build) {
  const proc = b.procedure?.procedure || "";
  const audit = b.audit?.audit || "";
  const triage = block(section(proc, "Triage"), /^1\. /, /^2\. /);
  const act = section(proc, "Act");
  const branch = block(act, /^### /, /^(2\. |### |Confirmed by:)/);
  const why = section(audit, "Appendix A").find((l) => l.startsWith("- ") && !/Why: (in the gate list|on the step|not recorded)/.test(l));
  const question = section(audit, "Appendix C").find((l) => l.startsWith("- "));
  // A mismatch about the runbook itself, not its header line (which only names versions).
  const mismatch = section(audit, "Appendix E").find((l) => l.startsWith("- ") && !/^- \**Header/i.test(l));
  const cs = b.gates?.parsed?.constraints || [];
  return { triage, branch, why, question, mismatch,
    never: cs.find((c) => c.kind === "never"), approval: cs.find((c) => c.kind === "approval") };
}

function Guardrail({ c }: { c: Constraint }) {
  return (
    <div className="dgrail">
      <div><strong>{c.kind === "never" ? "Never" : "Only with approval"}</strong> · {c.action}</div>
      <div>{c.wording}</div>
      {c.approver && <div className="muted">Approver: {c.approver}</div>}
      {c.approval_state && c.approval_state !== "approved" && <div className="dstate">Awaiting a person's approval</div>}
    </div>
  );
}

// The four deliverables as a row of tiles, each with its icon, name and what it is, always on screen. Choosing a tile
// shows its example, the real thing, on a sheet below; Playbooks is chosen first.
type Item = { id: string; icon: LucideIcon; title: string; line: string; what: string; empty: string };
export const ITEMS: Item[] = [
  { id: "playbooks", icon: ListChecks, title: "Playbooks", line: "The steps to follow for each kind of incident.", empty: "Build a virtual runbook to see one here.",
    what: "The steps a responder follows for one kind of incident: what to check, how to find the cause, and what to do for each cause." },
  { id: "guardrails", icon: ShieldCheck, title: "Guardrails", line: "What never to do, and what needs approval first.", empty: "Build a virtual runbook to see one here.",
    what: "What never to do, and what needs approval first, each with who approves. Each one waits for a person to approve it." },
  { id: "audit", icon: FileSearch, title: "Audit trail", line: "Where every line came from, and what's still unknown.", empty: "Build a virtual runbook to see one here.",
    what: "Where every line came from, what the records don't show, and the questions for the experts who handled the incidents." },
  { id: "patterns", icon: Library, title: "Pattern library", line: "Proven playbooks other teams can start from.", empty: "Grows with every expert-validated virtual runbook.",
    what: "Proven playbooks, generalized so other teams and organizations can start from what works, not a blank page." },
];

function Example({ id, ex }: { id: string; ex: ReturnType<typeof excerpts> | null }) {
  if (!ex) return null;
  if (id === "playbooks" && (ex.triage || ex.branch)) return <>
    {ex.triage && <><div className="dlvsub">A triage step</div><div className="dlvmd"><Md text={ex.triage} /></div></>}
    {ex.branch && <><div className="dlvsub">A branch, for one cause</div><div className="dlvmd"><Md text={ex.branch} /></div></>}
  </>;
  if (id === "guardrails" && (ex.never || ex.approval)) return (
    <div className="dgrails">{ex.never && <Guardrail c={ex.never} />}{ex.approval && <Guardrail c={ex.approval} />}</div>);
  if (id === "audit" && (ex.why || ex.question || ex.mismatch)) return <div className="dlvmd">
    {ex.why && <><div className="dlvsub">Where a step came from</div><Md text={ex.why} /></>}
    {ex.question && <><div className="dlvsub">A question for the experts</div><Md text={ex.question} /></>}
    {ex.mismatch && <><div className="dlvsub">Something the audit caught</div><Md text={ex.mismatch} /></>}
  </div>;
  return null;
}

export default function DeliverablesScreen() {
  const [b, setB] = useState<Build | null>(null);
  const [pick, setPick] = useState("playbooks");
  useEffect(() => {
    (async () => {
      try {
        const d = await get<{ groups: GroupRow[] }>("/api/runbook");
        const g = d.groups.find((x) => x.builds.length);
        if (!g) return;
        const full = await get<{ build: Build | null }>(`/api/runbook?group=${encodeURIComponent(g.id)}`);
        if (full.build) setB(full.build);
      } catch { /* no build to show */ }
    })();
  }, []);
  const ex = b ? excerpts(b) : null;
  const chosen = ITEMS.find((i) => i.id === pick) || ITEMS[0];
  const shown = Example({ id: chosen.id, ex });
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
        {shown || <p className="dlvempty">{chosen.empty}</p>}
      </div>
      <p className="ainote">Playbooks, guardrails and the audit trail together make the virtual runbook.</p>
    </div>
    </WithLearnMore>
  );
}
