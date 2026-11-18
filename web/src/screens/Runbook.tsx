import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote } from "../components";
import type { Route } from "../main";
import { Md } from "./Types";

// The virtual runbook (DESIGN.md, "The virtual runbook"): pick a saved group and one of its briefs, build the three
// parts (gates, procedure, audit) into a new folder, each written new or taken from an earlier build built from the
// same inputs, and read the consolidated runbook.

type GroupRow = { id: string; name: string; label: string; count: number; briefs: string[]; builds: string[] };
type Check = { cited: string[]; outside_group: string[] };
type PartInfo = { id?: string; brief?: string; gates?: string; procedure?: string; model?: string; made_at?: string;
  check?: Check; error?: string | null };
type BuildSummary = { name: string; brief: string | null; gates: PartInfo; procedure: PartInfo; audit: PartInfo };
type BuildFull = { name: string; brief: { id: string; incidents: string[] } | null;
  gates: { id: string; gates: string; error: string | null } | null;
  procedure: { id: string; check: Check } | null; audit: { id: string } | null; virtual_runbook: string };
type Job = { running: boolean; group: string | null; stage: string | null; error: string | null;
  result: { name: string } | null };
type Data = { groups: GroupRow[]; job: Job; builds: BuildSummary[]; build: BuildFull | null };

// The builds a part can be taken from: those whose part was built from what is chosen above it, one per part.
function sources(builds: BuildSummary[], part: "gates" | "procedure" | "audit", fits: (p: PartInfo) => boolean) {
  const seen = new Set<string>();
  return builds.filter((b) => {
    const p = b[part];
    if (!p.id || !fits(p) || seen.has(p.id)) return false;
    seen.add(p.id);
    return true;
  });
}

export default function RunbookScreen({ route }: { route: Route }) {
  const [gid, setGid] = useState(route.params.get("group") || "");
  const [view, setView] = useState("");            // the build shown; "" is the newest
  const [brief, setBrief] = useState("");          // "" is the newest
  const [take, setTake] = useState({ gates: "", procedure: "", audit: "" });   // "" writes the part new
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
  useEffect(() => { cur.current = { gid, view }; load(); }, [gid, view]);
  useEffect(() => { setView(""); setBrief(""); setTake({ gates: "", procedure: "", audit: "" }); }, [gid]);
  useEffect(() => {
    if (!data?.job.running) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.job.running]);

  const g = data?.groups.find((x) => x.id === gid);
  const builds = data?.builds || [];
  const b = data?.build;
  const job = data?.job;
  const mine = !!(job && job.group === gid);
  const chosenBrief = brief || g?.briefs[0] || "";
  const gatesFrom = sources(builds, "gates", (p) => p.brief === chosenBrief);
  const gatesId = take.gates ? builds.find((x) => x.name === take.gates)?.gates.id : undefined;
  const procFrom = gatesId ? sources(builds, "procedure", (p) => p.gates === gatesId) : [];
  const procId = take.procedure ? builds.find((x) => x.name === take.procedure)?.procedure.id : undefined;
  const auditFrom = procId ? sources(builds, "audit", (p) => p.procedure === procId) : [];
  const pick = (part: "gates" | "procedure" | "audit", v: string) => setTake((t) =>
    part === "gates" ? { gates: v, procedure: "", audit: "" } : part === "procedure" ? { ...t, procedure: v, audit: "" }
      : { ...t, audit: v });
  const build = async () => {
    setErr(null);
    try {
      await post(`/api/runbook/${encodeURIComponent(gid)}/build`, { brief: chosenBrief || null, gates: take.gates || null,
        procedure: take.procedure || null, audit: take.audit || null });
      setView("");
      await load();
    } catch (e) { setErr(e); }
  };
  const partSelect = (part: "gates" | "procedure" | "audit", from: BuildSummary[]) => (
    <label className="inline">{part[0].toUpperCase() + part.slice(1)}{" "}
      <select value={take[part]} disabled={!from.length} onChange={(e) => pick(part, e.target.value)}>
        <option value="">write new</option>
        {from.map((x) => <option key={x.name} value={x.name}>take {x[part].id}</option>)}
      </select>
    </label>);

  return (
    <>
      <h1>Virtual runbook</h1>
      <p className="lede compact">The team's procedure as practised for one saved group of incidents, built from one of the
        group's briefs in three parts, each written by a model: the gates (what responders may not do, or only with
        approval), the procedure a responder follows, and an audit of both against the records with the questions for the
        people who did the work. Each build is kept in its own folder.</p>
      <ErrorNote error={err} />

      {!data ? <p className="muted">Loading…</p> : data.groups.length === 0
        ? <p className="muted">No saved groups yet. Summarize a group first, on the <a href="#/types">Summarize</a> page.</p> : <>
        <div className="controls">
          <select className="groupsel" value={gid} onChange={(e) => setGid(e.target.value)}>
            <option value="">Choose a saved group…</option>
            {data.groups.map((x) => <option key={x.id} value={x.id}>
              {x.label} ({x.count}){!x.briefs.length ? " · no brief yet"
                : ` · ${x.builds.length} build${x.builds.length === 1 ? "" : "s"}`}
            </option>)}
          </select>
          {g && <span className="muted">Saved as <a href={`#/lake?prefix=${encodeURIComponent(`groups/${g.name}/`)}`}>{g.name}</a></span>}
        </div>
        {g && !g.briefs.length && <p className="muted">This group has no brief yet. Summarize it on the <a href="#/types">Summarize</a> page.</p>}
        {g && g.briefs.length > 0 && <>
          <div className="controls">
            <label className="inline">Brief{" "}
              <select value={chosenBrief} onChange={(e) => { setBrief(e.target.value); pick("gates", ""); }}>
                {g.briefs.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
            {partSelect("gates", gatesFrom)}
            {partSelect("procedure", procFrom)}
            {partSelect("audit", auditFrom)}
            <button className="btn primary" disabled={!!job?.running} onClick={build}
              title="Build a new virtual runbook: each part written new or taken from the build chosen">Build</button>
          </div>
          <div className="controls">
            {mine && job?.running && <span className="notice inline">{job.stage ? job.stage[0].toUpperCase() + job.stage.slice(1) : "Starting"}… this takes a few minutes</span>}
            {!mine && job?.running && <span className="muted">another group's runbook is being built</span>}
            {mine && job?.error && <span className="warn">{job.error}</span>}
          </div>
          {!builds.length && !job?.running && <p className="muted">No virtual runbook yet for this group.</p>}
          {builds.length > 0 && <div className="controls">
            <label className="inline">Showing{" "}
              <select value={view || b?.name || ""} onChange={(e) => setView(e.target.value)}>
                {builds.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}
              </select>
            </label>
            {b && <a href={`#/lake?prefix=${encodeURIComponent(`groups/${g.name}/virtual-runbooks/${b.name}/`)}`}>its folder</a>}
          </div>}
          {b && <div className="brief">
            {b.brief && b.brief.incidents.length === 1 && <div className="warn">Written from one incident. This is one
              incident's path, not a procedure seen across incidents.</div>}
            {b.procedure && (() => { const named = [...b.procedure.check.cited, ...b.procedure.check.outside_group];
              return <div className={named.length ? "warn" : "muted"}>
                {named.length ? <>The procedure names incidents, which it must not: {named.join(", ")}.</> : <>The procedure names no incidents.</>}
              </div>; })()}
            {b.gates?.error && <div className="warn">The gates are not readable YAML: {b.gates.error}</div>}
            {b.gates && <details><summary className="muted">The gates, as extracted ({b.gates.id})</summary>
              <pre className="rawtext">{b.gates.gates}</pre></details>}
            <Md text={b.virtual_runbook} />
          </div>}
        </>}
      </>}
    </>
  );
}
