import { useEffect, useState } from "react";
import { get } from "../api";
import { ErrorNote, useData } from "../components";
import { type Brief, Md, when } from "./Md";

// The artefacts of one type's builds, one at a time: a dropdown of its builds (newest first) and a button for each
// artefact (the incident summaries, the brief, the guardrails, the playbook, the audit, the full runbook). Shared by
// the grouping tab and the build page, so they look and work the same. A button whose artefact the build lacks is
// greyed out. The guardrails and the playbook show their label: Draft, In review or Approved.

type Check = { cited: string[]; outside_group: string[] };
type BuildFull = { name: string; brief: Brief | null;
  gates: { id: string; gates: string; error: string | null; model: string } | null;
  procedure: { id: string; procedure: string; check: Check; model: string } | null;
  audit: { id: string; audit: string; model: string } | null; virtual_runbook: string; labels?: Labels };
type Labels = { gates: string; procedure: string };
type Data = { builds: { name: string; labels?: Labels }[]; build: BuildFull | null };

// The life cycle's labels (DESIGN.md, "The artefact life cycle"): the guardrails and the playbook are each Draft, In
// review or Approved.
const LABEL: Record<string, string> = { draft: "Draft", in_review: "In review", approved: "Approved" };
const Badge = ({ state }: { state?: string }) => <span className={"vrlabel " + (state || "draft")}>{LABEL[state || "draft"]}</span>;

const PARTS = [["incidents", "Incident summaries"], ["brief", "Brief"], ["guardrails", "Guardrails"],
  ["playbook", "Playbook"], ["audit", "Audit"], ["full", "Full runbook"]] as const;
type Part = (typeof PARTS)[number][0];

function IncidentSummaries({ numbers }: { numbers: string[] }) {
  const [open, setOpen] = useState<Record<string, string>>({});
  const [err, setErr] = useState<unknown>(null);
  const toggle = async (n: string) => {
    if (n in open) { const o = { ...open }; delete o[n]; setOpen(o); return; }
    try { const r = await get<{ summary: string }>(`/api/summarize/incident/${n}`); setOpen({ ...open, [n]: r.summary }); }
    catch (e) { setErr(e); }
  };
  return (
    <div>
      <ErrorNote error={err} />
      {numbers.map((n) => (
        <div key={n} className="vrinc">
          <button className="btn small" onClick={() => toggle(n)}>{n in open ? "Hide" : "Read"}</button> <strong>{n}</strong>
          {n in open && <Md text={open[n]} />}
        </div>
      ))}
    </div>
  );
}

// `show`, when given, steers it from outside (the expert interview): which build, and which artefact.
export function ArtefactViewer({ gid, tick = 0, show }: { gid: string; tick?: number;
  show?: { build?: string; part?: string; n: number } }) {
  const [view, setView] = useState("");          // the build shown; "" is the newest
  const [part, setPart] = useState<Part>("full");
  useEffect(() => setView(show?.build || ""), [gid, tick, show?.build]);
  useEffect(() => { if (show?.part && PARTS.some(([id]) => id === show.part)) setPart(show.part as Part); }, [show?.n]);
  const q = `/api/runbook?group=${encodeURIComponent(gid)}${view ? `&build=${encodeURIComponent(view)}` : ""}`;
  const { data, error } = useData<Data>(q, [tick]);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <p className="muted">Loading…</p>;
  if (!data.builds.length || !data.build) return <p className="muted">No virtual runbook for this type yet.</p>;
  const b = data.build;
  const has: Record<Part, boolean> = { incidents: !!b.brief, brief: !!b.brief, guardrails: !!b.gates, playbook: !!b.procedure,
    audit: !!b.audit, full: !!b.virtual_runbook };
  const named = b.procedure ? [...b.procedure.check.cited, ...b.procedure.check.outside_group] : [];
  return (
    <div className="vrviewer">
      <div className="controls">
        <select value={view || b.name} onChange={(e) => setView(e.target.value)} aria-label="Build">
          {data.builds.map((x, i) => <option key={x.name} value={x.name}>{x.name}{i === 0 ? " (newest)" : ""} · {LABEL[x.labels?.procedure || "draft"]}</option>)}
        </select>
        <div className="vrparts" role="tablist">
          {PARTS.map(([id, label]) => <button key={id} role="tab" aria-selected={part === id} disabled={!has[id]}
            className={part === id ? "on" : ""} onClick={() => setPart(id)}>{label}</button>)}
        </div>
      </div>
      <div className="brief">
        {part === "incidents" && b.brief && <IncidentSummaries numbers={b.brief.incidents} />}
        {part === "brief" && b.brief && <>
          <div className="muted">{b.brief.id} · {b.brief.incidents.length} incident{b.brief.incidents.length === 1 ? "" : "s"} · written {when(b.brief.made_at)} by {b.brief.model}</div>
          <Md text={b.brief.brief} /></>}
        {part === "guardrails" && b.gates && <>
          <div className="muted"><Badge state={b.labels?.gates} /> {b.gates.id} · {b.gates.model}</div>
          {b.gates.error && <div className="warn">The guardrails are not readable YAML: {b.gates.error}</div>}
          <pre className="rawtext">{b.gates.gates}</pre></>}
        {part === "playbook" && b.procedure && <>
          <div className={named.length ? "warn" : "muted"}><Badge state={b.labels?.procedure} /> {b.procedure.id} · {b.procedure.model} · {named.length
            ? <>names incidents, which it must not: {named.join(", ")}</> : <>names no incidents</>}</div>
          <Md text={b.procedure.procedure} /></>}
        {part === "audit" && b.audit && <><div className="muted">{b.audit.id} · {b.audit.model}</div><Md text={b.audit.audit} /></>}
        {part === "full" && <>
          <div className="muted">Guardrails <Badge state={b.labels?.gates} /> · Playbook <Badge state={b.labels?.procedure} /></div>
          {b.brief && b.brief.incidents.length === 1 && <div className="warn">Written from one incident. This is one
            incident's path, not a procedure seen across incidents.</div>}
          <Md text={b.virtual_runbook} /></>}
      </div>
    </div>
  );
}
