import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote, useData } from "../components";
import type { Route } from "../main";
import { type Brief, FindGroup, type FoundGroup, Md, when } from "./Types";

// The Virtual runbook tab (#/runbook; #/types opens it too). The top is one flow: choose a group, a new one found by
// likeness or a saved one with any incidents that could join it, tick its incidents, and one button brings its
// virtual runbook up to date as a single run: the summaries, the brief, the guardrails, the playbook and the audit,
// joined, writing again only what changed. The bottom is a viewer for the group's builds, one part at a time.

type SavedGroup = { id: string; name: string; label: string; count: number; briefs: string[]; builds: string[] };
type Fresh = { up_to_date: boolean; why: string };
type Check = { cited: string[]; outside_group: string[] };
type BuildFull = { name: string; brief: Brief | null;
  gates: { id: string; gates: string; error: string | null; model: string } | null;
  procedure: { id: string; procedure: string; check: Check; model: string } | null;
  audit: { id: string; audit: string; model: string } | null; virtual_runbook: string };
type Job = { running: boolean; group: string | null; stage: string | null; error: string | null;
  result: { group: string; brief: string; brief_new: boolean; up_to_date: boolean; build: string; summarized: string[] } | null };
type Data = { groups: SavedGroup[]; job: Job; builds: { name: string }[]; build: BuildFull | null; fresh: Fresh | null };
type GroupDetail = { group: { id: string; label: string; folder: string; members: string[]; selected: string[] };
  suggestions: { number: string; similarity: number }[];
  incidents: Record<string, { opened_at: string; short_description: string; statement: string | null }> };
type Start = { group?: string; selected: string[]; rebuild?: boolean } | FoundGroup;

// The flow's steps, and which one a progress message belongs to.
const STEPS = ["Saving the group", "Summarizing incidents", "Writing the brief", "Drafting guardrails", "Writing the playbook", "Auditing"];
const stepOf = (stage: string | null) => !stage ? -1 : stage.startsWith("saving") ? 0 : stage.startsWith("summarizing") ? 1
  : /brief|merging/.test(stage) ? 2 : stage.includes("gates") ? 3 : stage.includes("procedure") && stage.startsWith("writing") ? 4
  : stage.startsWith("auditing") ? 5 : -1;

function Progress({ job }: { job: Job }) {
  const at = stepOf(job.stage);
  return (
    <div className="vrprogress">
      {STEPS.map((s, i) => <span key={s} className={i < at ? "done" : i === at ? "now" : ""}>{s}{i === at && job.stage?.includes(" of ") ? ` (${job.stage.split(": ")[1]})` : ""}</span>)}
    </div>
  );
}

// A saved group: its incidents ticked as they are, any ingested incidents that could join it (new, unticked), and
// the one button, which says what it will do.
function SavedGroupPanel({ gid, fresh, running, tick, onStart }: { gid: string; fresh: Fresh | null; running: boolean;
  tick: number; onStart: (s: Start) => void }) {
  const { data, error } = useData<GroupDetail>(`/api/runbook/${encodeURIComponent(gid)}/group`, [tick]);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  useEffect(() => { if (data) setTicked(new Set(data.group.selected)); }, [data]);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <p className="muted">Loading…</p>;
  const rows = [...data.group.members.map((n) => ({ n, sim: null as number | null, isNew: false })),
    ...data.suggestions.map((s) => ({ n: s.number, sim: s.similarity, isNew: true }))];
  const was = new Set(data.group.selected);
  const changed = ticked.size !== was.size || [...ticked].some((n) => !was.has(n));
  const flip = (n: string) => setTicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const picked = rows.map((r) => r.n).filter((n) => ticked.has(n));
  return (
    <>
      <table className="small grouptable">
        <thead>
          <tr className="tablebar"><th colSpan={6}>
            <div className="controls">
              <span>{ticked.size} incident{ticked.size === 1 ? "" : "s"} in the runbook{data.suggestions.length > 0 &&
                <> · {data.suggestions.length} more could join</>}</span>
              {!changed && fresh?.up_to_date ? <>
                <span className="vruptodate">Up to date</span>
                <span className="muted">{fresh.why}</span>
                <button className="btn small" disabled={running} onClick={() => onStart({ group: gid, selected: picked, rebuild: true })}>Rebuild anyway</button>
              </> : <>
                <button className="btn primary" disabled={running || !ticked.size} onClick={() => onStart({ group: gid, selected: picked })}>
                  {fresh && fresh.why === "no virtual runbook yet" ? "Build virtual runbook" : "Update virtual runbook"} ({ticked.size})</button>
                <span className="muted">{changed ? "the incidents have changed" : fresh?.why}</span>
              </>}
              {running && <span className="muted">a build is running</span>}
            </div>
          </th></tr>
          <tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th><th>How it started</th><th></th></tr>
        </thead>
        <tbody>{rows.map(({ n, sim, isNew }) => {
          const i = data.incidents[n];
          return (
            <tr key={n} className={isNew ? "vrnew" : ""}>
              <td><input type="checkbox" checked={ticked.has(n)} onChange={() => flip(n)} /></td>
              <td><a href={`#/lake?prefix=${encodeURIComponent(`incidents/${n}/`)}`}>{n}</a></td>
              <td>{i?.opened_at && when(i.opened_at)}</td><td>{i?.short_description}</td>
              <td className="stmt">{i?.statement}</td>
              <td>{isNew ? <span className="vrnewtag" title="Started like this group, and isn't in it yet">new · {sim?.toFixed(2)}</span> : null}</td>
            </tr>);
        })}</tbody>
      </table>
    </>
  );
}

const PARTS = [["incidents", "Incidents"], ["brief", "Brief"], ["guardrails", "Guardrails"], ["playbook", "Playbook"],
  ["audit", "Audit"], ["full", "Full runbook"]] as const;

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

function Viewer({ b }: { b: BuildFull }) {
  const [part, setPart] = useState<(typeof PARTS)[number][0]>("full");
  const named = b.procedure ? [...b.procedure.check.cited, ...b.procedure.check.outside_group] : [];
  return (
    <div className="vrviewer">
      <div className="vrparts" role="tablist">
        {PARTS.map(([id, label]) => <button key={id} role="tab" aria-selected={part === id} className={part === id ? "on" : ""}
          onClick={() => setPart(id)}>{label}</button>)}
      </div>
      <div className="brief">
        {part === "incidents" && b.brief && <IncidentSummaries numbers={b.brief.incidents} />}
        {part === "brief" && b.brief && <>
          <div className="muted">{b.brief.id} · {b.brief.incidents.length} incident{b.brief.incidents.length === 1 ? "" : "s"} · written {when(b.brief.made_at)} by {b.brief.model}</div>
          <Md text={b.brief.brief} /></>}
        {part === "guardrails" && b.gates && <>
          <div className="muted">{b.gates.id} · {b.gates.model}</div>
          {b.gates.error && <div className="warn">The guardrails are not readable YAML: {b.gates.error}</div>}
          <pre className="rawtext">{b.gates.gates}</pre></>}
        {part === "playbook" && b.procedure && <>
          <div className={named.length ? "warn" : "muted"}>{b.procedure.id} · {b.procedure.model} · {named.length
            ? <>names incidents, which it must not: {named.join(", ")}</> : <>names no incidents</>}</div>
          <Md text={b.procedure.procedure} /></>}
        {part === "audit" && b.audit && <><div className="muted">{b.audit.id} · {b.audit.model}</div><Md text={b.audit.audit} /></>}
        {part === "full" && <>
          {b.brief && b.brief.incidents.length === 1 && <div className="warn">Written from one incident. This is one
            incident's path, not a procedure seen across incidents.</div>}
          <Md text={b.virtual_runbook} /></>}
      </div>
    </div>
  );
}

export default function VirtualRunbookScreen({ route }: { route: Route }) {
  const [gid, setGid] = useState(route.params.get("group") || "");   // "" is finding a new group
  const [view, setView] = useState("");                               // the build shown; "" is the newest
  const [tick, setTick] = useState(0);
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const cur = useRef({ gid, view });
  const load = async () => {
    const { gid: id, view: v } = cur.current;
    try {
      const q = id ? `?group=${encodeURIComponent(id)}${v ? `&build=${encodeURIComponent(v)}` : ""}` : "";
      const d = await get<Data>(`/api/runbook${q}`);
      if (id === cur.current.gid && v === cur.current.view) setData(d);
    } catch (e) { setErr(e); }
  };
  useEffect(() => { cur.current = { gid, view }; load(); }, [gid, view, tick]);
  useEffect(() => { setView(""); }, [gid]);
  const running = !!data?.job.running;
  const wasRunning = useRef(false);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  useEffect(() => {   // when the flow ends: show the newest build and refresh the group
    if (wasRunning.current && !running) { setView(""); setTick((t) => t + 1); }
    wasRunning.current = running;
  }, [running]);

  const start = async (s: Start) => {
    setErr(null);
    try {
      const r = await post<{ started: boolean; running?: boolean; group?: string }>("/api/runbook/flow", s);
      if (r.group) { cur.current = { gid: r.group, view: "" }; setGid(r.group); }
      await load();
    } catch (e) { setErr(e); }
  };
  const job = data?.job;
  const mine = !!(job && (job.running || job.result || job.error) && job.group && job.group === gid);
  const saved = data?.groups.find((x) => x.id === gid);
  const b = data?.build;

  return (
    <>
      <h1>Virtual runbook</h1>
      <p className="lede compact">Choose a group of incidents that are really the same problem, tick its incidents, and build:
        Lore writes the summaries, the brief, the guardrails, the playbook and the audit in one go, and on an update,
        writes again only what changed.</p>
      <ErrorNote error={err} />

      <section className="vrstage">
        <div className="controls">
          <select className="groupsel" value={saved ? gid : ""} onChange={(e) => setGid(e.target.value)}>
            <option value="">Find a group of similar incidents…</option>
            {(data?.groups || []).map((x) => <option key={x.id} value={x.id}>
              {x.label} ({x.count}) · {x.builds.length ? `${x.builds.length} build${x.builds.length === 1 ? "" : "s"}` : "no runbook yet"}
            </option>)}
          </select>
          {saved && <span className="muted">Saved as <a href={`#/lake?prefix=${encodeURIComponent(`groups/${saved.name}/`)}`}>{saved.name}</a></span>}
        </div>
        {saved
          ? <SavedGroupPanel gid={gid} fresh={data?.fresh || null} running={running} tick={tick} onStart={start} />
          : <FindGroup running={running} onBuild={start} onOpen={(id) => setGid(id)} />}
        {mine && job && (job.running ? <Progress job={job} />
          : job.error ? <div className="warn">{job.error}</div>
          : job.result && <div className="vrdone">{job.result.up_to_date
            ? <>Already up to date: nothing was written.</>
            : <>Built {job.result.build}{job.result.brief_new ? ", with a new brief" : ", from the same brief"}
              {job.result.summarized.length > 0 && <>; {job.result.summarized.length} incident{job.result.summarized.length === 1 ? "" : "s"} summarized</>}.</>}</div>)}
      </section>

      {saved && data && data.builds.length > 0 && <section className="vrstage">
        <div className="controls">
          <h2 className="vrh">The virtual runbook</h2>
          <label className="inline">Build{" "}
            <select value={view || b?.name || ""} onChange={(e) => setView(e.target.value)}>
              {data.builds.map((x, i) => <option key={x.name} value={x.name}>{x.name}{i === 0 ? " (newest)" : ""}</option>)}
            </select>
          </label>
          {b && <a href={`#/lake?prefix=${encodeURIComponent(`groups/${saved.name}/virtual-runbooks/${b.name}/`)}`}>its folder</a>}
        </div>
        {b && <Viewer key={b.name} b={b} />}
      </section>}
    </>
  );
}
