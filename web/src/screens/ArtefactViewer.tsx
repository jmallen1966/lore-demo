import { useEffect, useRef, useState } from "react";
import { get } from "../api";
import { ErrorNote, useData } from "../components";
import { type Brief, Md, Readable, when } from "./Md";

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


function IncidentSummaries({ numbers, onOpen }: { numbers: string[]; onOpen: (open: Record<string, string>) => void }) {
  const [open, setOpen] = useState<Record<string, string>>({});
  useEffect(() => onOpen(open), [open]);
  const [err, setErr] = useState<unknown>(null);
  const toggle = async (n: string) => {
    if (n in open) { const o = { ...open }; delete o[n]; setOpen(o); return; }
    try {
      // The record as JSON (what Copy takes); a summary from before the record, or a reply that was not JSON, as text.
      const r = await get<{ record?: object | null; text?: string; summary?: string }>(`/api/summarize/incident/${n}`);
      setOpen({ ...open, [n]: r.record ? JSON.stringify(r.record, null, 1) : r.text || r.summary || "" });
    }
    catch (e) { setErr(e); }
  };
  return (
    <div>
      <ErrorNote error={err} />
      {numbers.map((n) => (
        <div key={n} className="vrinc">
          <button className="btn small" onClick={() => toggle(n)}>{n in open ? "Hide" : "Read"}</button> <strong>{n}</strong>
          {n in open && <Readable text={open[n]} />}
        </div>
      ))}
    </div>
  );
}

// What the expert interview is talking about: which build and artefact, and in it the entry (an identifier), the text
// just saved, or a change proposed and not yet answered. `n` counts the turns, so each one brings it back into view.
export type Focus = { build?: string; part?: string; identifier?: string | null; mark?: string | null;
  change?: { now: string; proposed: string } | null; n: number };

// The text with the lines around `find` set apart; null when `find` is not in it.
function splice(text: string, find: string) {
  const i = find ? text.indexOf(find) : -1;
  if (i < 0) return null;
  const start = text.lastIndexOf("\n", i - 1) + 1;
  let end = text.indexOf("\n", i + find.length);
  if (end < 0) end = text.length;
  return { before: text.slice(0, start).replace(/\n$/, ""), lines: text.slice(start, end), after: text.slice(end).replace(/^\n/, "") };
}

// An artefact's text, with what the interview points at marked in place: a proposed change (the wording now struck
// through, the proposed wording under it), a change just saved, or the entry being talked about.
function Marked({ text, hit, raw }: { text: string; hit: Focus | null; raw?: boolean }) {
  const r = (t: string) => raw ? <pre className="rawtext">{t}</pre> : <Md text={t} />;
  const c = hit?.change;
  const s = hit ? splice(text, c?.now || hit.mark || hit.identifier || "") : null;
  if (!hit || !s) return r(text);
  return <>
    {s.before && r(s.before)}
    {c ? <div className="xpmark edit"><div className="xptag">Proposed change</div>
        <div className="was">{r(s.lines)}</div><div className="now">{r(s.lines.replace(c.now, c.proposed))}</div></div>
      : <div className={"xpmark " + (hit.mark ? "saved" : "focus")}>{hit.mark && <div className="xptag">Saved</div>}{r(s.lines)}</div>}
    {s.after && r(s.after)}
  </>;
}

// `focus`, when given, steers it from outside (the expert interview). `pinned` shows only the build it names, with no
// dropdown of builds: the expert sees the current draft, not Lore's bookkeeping.
export function ArtefactViewer({ gid, tick = 0, focus, pinned = false }: { gid: string; tick?: number; focus?: Focus;
  pinned?: boolean }) {
  const [view, setView] = useState("");          // the build shown; "" is the newest
  const [part, setPart] = useState<Part>(pinned ? "playbook" : "full");
  const box = useRef<HTMLDivElement>(null);
  const [summaries, setSummaries] = useState<Record<string, string>>({});   // the incident summaries open on screen
  const [copied, setCopied] = useState("");
  useEffect(() => setView(focus?.build || ""), [gid, tick, focus?.build]);
  useEffect(() => { if (focus?.part && PARTS.some(([id]) => id === focus.part)) setPart(focus.part as Part); }, [focus?.n]);
  const q = `/api/runbook?group=${encodeURIComponent(gid)}${view ? `&build=${encodeURIComponent(view)}` : ""}`;
  const { data, error } = useData<Data>(q, [tick]);
  const hit = focus && part === focus.part ? focus : null;     // the mark belongs to the artefact talked about
  useEffect(() => {                                              // bring the marked entry into view
    const c = box.current, el = c?.querySelector(".xpmark");
    if (c && el) c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 40;
  }, [focus?.n, part, data?.build?.name]);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <p className="muted">Loading…</p>;
  if (!data.builds.length || !data.build) return <p className="muted">No virtual runbook for this type yet.</p>;
  const b = data.build;
  const has: Record<Part, boolean> = { incidents: !!b.brief, brief: !!b.brief, guardrails: !!b.gates, playbook: !!b.procedure,
    audit: !!b.audit, full: !!b.virtual_runbook };
  const named = b.procedure ? [...b.procedure.check.cited, ...b.procedure.check.outside_group] : [];
  // The text of the document on screen, as written: what the Copy button puts on the clipboard.
  const shown: Record<Part, string> = {
    incidents: Object.keys(summaries).length ? Object.entries(summaries).map(([n, t]) => `# ${n}\n\n${t}`).join("\n\n")
      : (b.brief?.incidents || []).join("\n"),
    brief: b.brief?.brief || "", guardrails: b.gates?.gates || "", playbook: b.procedure?.procedure || "",
    audit: b.audit?.audit || "", full: b.virtual_runbook || "" };
  const copy = async () => {
    // The incident summaries as shown (records rendered as text); the rest as written.
    const text = part === "incidents" && Object.keys(summaries).length ? box.current?.innerText || shown[part] : shown[part];
    try { await navigator.clipboard.writeText(text); setCopied("Copied"); }
    catch { setCopied("Could not copy"); }
    setTimeout(() => setCopied(""), 1500);
  };
  return (
    <div className="vrviewer">
      <div className="controls">
        {!pinned && <select value={view || b.name} onChange={(e) => setView(e.target.value)} aria-label="Build">
          {data.builds.map((x, i) => <option key={x.name} value={x.name}>{x.name}{i === 0 ? " (newest)" : ""} · {LABEL[x.labels?.procedure || "draft"]}</option>)}
        </select>}
        <div className="vrparts" role="tablist">
          {PARTS.map(([id, label]) => <button key={id} role="tab" aria-selected={part === id} disabled={!has[id]}
            className={part === id ? "on" : ""} onClick={() => setPart(id)}>{label}</button>)}
        </div>
        <button className="btn small vrcopy" disabled={!shown[part]} onClick={copy}
          title="Copy the document shown to the clipboard">{copied || "Copy"}</button>
      </div>
      <div className={"brief" + (pinned ? " xpdoc" : "")} ref={box}>
        {part === "incidents" && b.brief && <IncidentSummaries numbers={b.brief.incidents} onOpen={setSummaries} />}
        {part === "brief" && b.brief && <>
          <div className="muted">{b.brief.id} · {b.brief.incidents.length} incident{b.brief.incidents.length === 1 ? "" : "s"} · written {when(b.brief.made_at)} by {b.brief.model}</div>
          <Marked text={b.brief.brief} hit={hit} /></>}
        {part === "guardrails" && b.gates && <>
          <div className="muted"><Badge state={b.labels?.gates} /> {b.gates.id} · {b.gates.model}</div>
          {b.gates.error && <div className="warn">The guardrails are not readable YAML: {b.gates.error}</div>}
          <Marked text={b.gates.gates} hit={hit} raw /></>}
        {part === "playbook" && b.procedure && <>
          <div className={named.length ? "warn" : "muted"}><Badge state={b.labels?.procedure} /> {b.procedure.id} · {b.procedure.model} · {named.length
            ? <>names incidents, which it must not: {named.join(", ")}</> : <>names no incidents</>}</div>
          <Marked text={b.procedure.procedure} hit={hit} /></>}
        {part === "audit" && b.audit && <><div className="muted">{b.audit.id} · {b.audit.model}</div><Marked text={b.audit.audit} hit={hit} /></>}
        {part === "full" && <>
          <div className="muted">Guardrails <Badge state={b.labels?.gates} /> · Playbook <Badge state={b.labels?.procedure} /></div>
          {b.brief && b.brief.incidents.length === 1 && <div className="warn">Written from one incident. This is one
            incident's path, not a procedure seen across incidents.</div>}
          <Md text={b.virtual_runbook} /></>}
      </div>
    </div>
  );
}
