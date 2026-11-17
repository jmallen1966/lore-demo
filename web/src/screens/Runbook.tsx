import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote } from "../components";
import type { Route } from "../main";
import { Md } from "./Types";

// The virtual runbook (DESIGN.md, "The virtual runbook"): pick a saved group, build its runbook from its brief
// (written, then audited against the brief), read it with its header and the citation check.

type GroupRow = { id: string; name: string; label: string; count: number; selected: string[];
  brief: { version: number; made_at: string; incidents: string[] } | null;
  runbook: { version: number; made_at: string; brief_version: number } | null };
type Check = { cited: string[]; outside_group: string[]; not_cited: string[] };
type Runbook = { group: string; name: string; label: string; incidents: string[]; brief_version: number; runbook: string;
  check: Check; model: string; models?: { write: string; audit: string }; made_at: string; version: number };
type Job = { running: boolean; group: string | null; stage: string | null; error: string | null;
  result: { version: number; reused: boolean; check: Check } | null };
type Data = { groups: GroupRow[]; job: Job; model: string; runbook: Runbook | null };

const when = (iso: string) => iso.slice(0, 16).replace("T", " ");

export default function RunbookScreen({ route }: { route: Route }) {
  const [gid, setGid] = useState(route.params.get("group") || "");
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const cur = useRef(gid);
  const load = async () => {
    const id = cur.current;
    try {
      const d = await get<Data>(`/api/runbook${id ? `?group=${encodeURIComponent(id)}` : ""}`);
      if (id === cur.current) setData(d);
    } catch (e) { setErr(e); }
  };
  useEffect(() => { cur.current = gid; load(); }, [gid]);
  useEffect(() => {
    if (!data?.job.running) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.job.running]);

  const g = data?.groups.find((x) => x.id === gid);
  const rb = data?.runbook;
  const job = data?.job;
  const mine = !!(job && job.group === gid);
  const build = async () => {
    setErr(null);
    try { await post(`/api/runbook/${encodeURIComponent(gid)}/build`); await load(); } catch (e) { setErr(e); }
  };

  return (
    <>
      <h1>Virtual runbook</h1>
      <p className="lede compact">The team's procedure as practised for one saved group of incidents, written by a model from
        the group's brief: every step and branch with the incidents that did it, declined it or never mentioned it, and
        nothing the brief does not show. It is the base for comparing with the written runbook and for the people who
        did the work to review.</p>
      <ErrorNote error={err} />

      {!data ? <p className="muted">Loading…</p> : data.groups.length === 0
        ? <p className="muted">No saved groups yet. Summarize a group first, on the <a href="#/types">Summarize</a> page.</p> : <>
        <div className="controls">
          <select className="groupsel" value={gid} onChange={(e) => setGid(e.target.value)}>
            <option value="">Choose a saved group…</option>
            {data.groups.map((x) => <option key={x.id} value={x.id}>
              {x.label} ({x.count}){!x.brief ? " · no brief yet" : x.runbook ? ` · runbook v${x.runbook.version}` : " · no runbook yet"}
            </option>)}
          </select>
        </div>
        {g && <>
          <div className="controls">
            <span className="muted">Saved as <a href={`#/lake?prefix=${encodeURIComponent(`groups/${g.name}/`)}`}>{g.name}</a></span>
            <button className="btn primary" disabled={!g.brief || !!job?.running} onClick={build}
              title={g.brief ? "Write the virtual runbook from the group's brief" : "Summarize the group first"}>
              {g.runbook ? "Build again" : "Build the virtual runbook"}</button>
            {mine && job?.running && <span className="notice inline">{job.stage ? job.stage[0].toUpperCase() + job.stage.slice(1) : "Starting"}… this takes a few minutes</span>}
            {!mine && job?.running && <span className="muted">another group's runbook is being written</span>}
            {mine && !job?.running && job?.result?.reused && <span className="muted">Nothing changed since the last build; showing it.</span>}
            {mine && job?.error && <span className="warn">{job.error}</span>}
          </div>
          {!g.brief && <p className="muted">This group has no brief yet. Summarize it on the <a href="#/types">Summarize</a> page.</p>}
          {g.brief && !rb && !job?.running && <p className="muted">No runbook yet for this group.</p>}
          {rb && <div className="brief">
            <h3>{rb.label}</h3>
            <div className="muted">
              Built from the brief (version {rb.brief_version}) of {rb.incidents.length} incident{rb.incidents.length === 1 ? "" : "s"}
              {" "}({rb.incidents.join(", ")}) · written {when(rb.made_at)} by {rb.models && rb.models.audit !== rb.models.write
                ? <>{rb.models.write}, audited by {rb.models.audit}</> : rb.model} · version {rb.version}
              {g.brief && g.brief.version !== rb.brief_version && <span className="warn"> · the brief is now version {g.brief.version}; build again</span>}
            </div>
            {rb.incidents.length === 1 && <div className="warn">Written from one incident. This is one incident's path, not a
              procedure seen across incidents.</div>}
            <div className={rb.check.outside_group.length ? "warn" : "muted"}>
              {rb.check.outside_group.length
                ? <>Cites incidents outside the group: {rb.check.outside_group.join(", ")}.</>
                : <>Every incident it cites is in the group.</>}
              {rb.check.not_cited.length > 0 && <> Not cited anywhere: {rb.check.not_cited.join(", ")}.</>}
            </div>
            <Md text={rb.runbook} />
          </div>}
        </>}
      </>}
    </>
  );
}
