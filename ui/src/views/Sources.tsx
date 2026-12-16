// The inventory: the lake file's inventory datasets, by source, with what Lore has done with each: the template and
// what it produces, the mapping's state, the loads and the newest load's outcome, and whether a pull is newer than
// the last load. Loading is the person's own click and happens nowhere else: tick the rows, Load selected, one call
// with every ticked dataset and its pull. A row with an approved mapping loads; a row without one is mapped first by
// Lore's mapping job (the template copied and checked by code, the mapping model called for what code cannot decide,
// the preview made), and the tick is remembered so that approving the mapping on the preview also loads it. A row
// opens to its last ten pulls, each with the load that took it, the load's whole record a click away.
import { Fragment, useState } from "react";
import { MappingJob, ViewRef } from "../api";
import { Map, STAGE } from "./Preview";
import { Run, RunData } from "./Run";

type Pull = { name: string; load: RunData | null };
type Dataset = { name: string; template: boolean; template_targets: string[]; mapping: string; mapping_version: string; problems: number;
  open_questions: number; loads: number; last_load: RunData | null; pulls: Pull[] };
type Source = { name: string; datasets: Dataset[] };
type IncidentsDataset = { source: string; dataset: string };
export type SourcesData = { sources: Source[]; incidents: IncidentsDataset[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Row = { source: string; d: Dataset };

const STATE: Record<string, string> = { draft: "draft", tested: "awaiting approval", active: "active", superseded: "superseded" };

/** The load a person asked for by ticking a dataset without an approved mapping, kept in this browser session until
 *  the mapping is approved, so the approval runs it. The value is the pull ticked, "" for the newest. */
const REQUESTED = (source: string, dataset: string) => `lore.load-requested:${source}/${dataset}`;
export function loadRequested(source: string, dataset: string): string | null {
  try { return sessionStorage.getItem(REQUESTED(source, dataset)); } catch { return null; }
}
function requestLoad(source: string, dataset: string, pull: string) {
  try { sessionStorage.setItem(REQUESTED(source, dataset), pull); } catch { /* blocked storage: the person ticks again */ }
}
export function loadDone(source: string, dataset: string) {
  try { sessionStorage.removeItem(REQUESTED(source, dataset)); } catch { /* nothing to forget */ }
}

/** "2026-12-08 19:26" from a 20261208T192600Z stamp. */
function when(stamp: string): string {
  return stamp.length >= 13 ? `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6, 8)} ${stamp.slice(9, 11)}:${stamp.slice(11, 13)}` : stamp;
}

/** The one mapping cell: Map where there is none, which starts the mapping job; otherwise the state, which opens the
 *  mapping, or the preview when it waits for approval, since that is where approval happens. */
function Mapping({ r, start, open }: { r: Row; start?: (r: Row, pull: string) => void; open?: (r: Row) => void }) {
  const d = r.d;
  if (d.mapping === "none") {
    return start ? <span className="action"><button type="button" className="small quiet" onClick={() => start(r, r.d.pulls[0]?.name ?? "")}>Map</button></span>
                 : <span className="muted">none</span>;
  }
  const state = STATE[d.mapping] ?? d.mapping;
  const text = <>{state} <span className="muted">{when(d.mapping_version).slice(5)}</span>
    {d.problems > 0 && <> · {d.problems} problem{d.problems === 1 ? "" : "s"}</>}
    {d.open_questions > 0 && <> · {d.open_questions} open</>}</>;
  return open ? <button type="button" className="link" onClick={() => open(r)} title={d.mapping === "tested" ? "Open the preview to approve" : "Open the mapping"}>{text}</button> : text;
}

function outcome(l: RunData): string {
  return l.error ? `failed: ${l.error}` : `${l.entities} entities, ${l.relationships} relationships${l.rejected ? `, ${l.rejected} rejects` : ""}`;
}

/** The newest load's outcome, then where the lake stands against it: a newer pull waits, or the load is of the newest. */
function Load({ d }: { d: Dataset }) {
  const l = d.last_load;
  const newest = d.pulls[0]?.name;
  const fresh = newest && l && l.snapshot === newest;
  const newer = newest && (!l || l.snapshot !== newest);
  if (!l) return <span className="muted">{newer ? "not loaded · a pull waits" : "–"}</span>;
  return (
    <>{when(l.run_id)} <span className="muted">· {outcome(l)}</span>
      {newer && <span className="accent"> · newer pull waits</span>}
      {fresh && <span className="muted"> · up to date</span>}
    </>
  );
}

/** The row opened: its pulls, newest first, each with the load that took it and a tick of its own. */
function Pulls({ r, picked, busy, toggle, remap, show, profile }: { r: Row; picked: (p: Pull) => boolean; busy: boolean; toggle: (p: Pull) => void;
  remap?: (p: Pull) => void; show: (run: RunData) => void; profile?: (p: Pull) => void }) {
  return (
    <tr className="pulls">
      <td></td>
      <td colSpan={7}>
        <table className="grid narrow">
          <tbody>
            {r.d.pulls.map((p) => (
              <tr key={p.name}>
                <td className="act"><input type="checkbox" checked={picked(p)} disabled={busy} onChange={() => toggle(p)}
                                           title={p.load ? "Load this pull again" : "Load this pull"} /></td>
                <td>{p.name || <span className="muted">the dataset's files</span>}</td>
                <td className="muted">{p.load ? <button type="button" className="link" onClick={() => show(p.load!)}>loaded {when(p.load.run_id)} · {outcome(p.load)}</button> : "not loaded"}</td>
                <td className="act">
                  {profile && <button type="button" className="link" onClick={() => profile(p)}>profile</button>}
                  {remap && p.name && <span className="action"> <button type="button" className="small quiet" disabled={busy} onClick={() => remap(p)}>{r.d.mapping === "none" ? "Map against this pull" : "Remap against this pull"}</button></span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </td>
    </tr>
  );
}

type Choice = { r: Row; pull: string };    // one pull of one dataset; a row's tick is its newest pull

export function Sources({ data, onView, act, map }: { data: SourcesData; onView?: (view: ViewRef, said: string) => void;
  act?: Act; map?: Map }) {
  const rows: Row[] = data.sources.flatMap((s) => s.datasets.map((d) => ({ source: s.name, d })));
  const key = (r: Row) => `${r.source}/${r.d.name}`;
  const newest = (r: Row) => r.d.pulls[0]?.name ?? "";
  const ckey = (r: Row, pull: string) => `${key(r)}@${pull}`;
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [shown, setShown] = useState<RunData | null>(null);     // one load's record, opened from a row or a pull
  const [job, setJob] = useState<{ name: string; stage: string; n: number; of: number } | null>(null);   // the mapping job running
  const approved = (r: Row) => r.d.mapping === "active";
  const toggle = (r: Row, pull: string) => setTicked((t) => { const n = new Set(t); const k = ckey(r, pull); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const chosen: Choice[] = rows.flatMap((r) => r.d.pulls.filter((p) => ticked.has(ckey(r, p.name))).map((p) => ({ r, pull: p.name })));
  const name = (r: Row) => `${r.source} ${r.d.name}`;
  const words = (c: Choice) => (c.pull && c.pull !== newest(c.r) ? `the ${c.pull} pull of the ${name(c.r)}` : `the ${name(c.r)}`);
  /** The mapping job for one dataset against one pull, followed to its end; then the preview opens, or the mapping
   *  when problems remain. What happened goes to the conversation in the person's words. */
  const runJob = async (r: Row, pull: string, n: number, of: number): Promise<MappingJob> => {
    setJob({ name: name(r), stage: "starting", n, of });
    const done = await map!({ source: r.source, dataset: r.d.name, snapshot: pull }, (j) => setJob({ name: name(r), stage: j.stage, n, of }));
    if (done.failed) throw new Error(`${name(r)}: ${done.failed}`);
    const res = done.result!;
    const against = pull && pull !== newest(r) ? ` against the ${pull} pull` : "";
    const how = res.template ? (res.model_calls ? "the template, with what this instance adds written by the mapping model" : "the template, which fits as it is")
                             : "written whole by the mapping model";
    const said = `Lore mapped the ${name(r)}${against} in the panel: version ${res.version}, from ${how}; ${res.problems} problem${res.problems === 1 ? "" : "s"}, `
      + `${res.open_questions} open question${res.open_questions === 1 ? "" : "s"}. ` + (res.previewed ? "Its preview is on the canvas for approval." : "The mapping is on the canvas.");
    onView?.(res.previewed ? { kind: "preview", operation: "mapping_preview_draft", arguments: { source: r.source, dataset: r.d.name } }
                           : { kind: "mapping", operation: "mapping_get_draft", arguments: { source: r.source, dataset: r.d.name } }, said);
    return done;
  };

  const loadSelected = async () => {
    if (chosen.length === 0) return;
    setProblem(null);
    const direct = act ? chosen.filter((c) => approved(c.r)) : [];
    const first = map ? chosen.filter((c) => !direct.includes(c)) : [];
    try {
      setBusy(true);
      if (direct.length) {
        await act!("ingest_run_loads", { datasets: direct.map((c) => ({ source: c.r.source, dataset: c.r.d.name, snapshot: c.pull })) },
                   `I loaded ${direct.map(words).join(", ")} in the panel.`);
      }
      for (const [i, c] of first.entries()) {                       // one job at a time: the service allows one per person
        requestLoad(c.r.source, c.r.d.name, c.pull);                 // remembered: approving the mapping loads this pull
        await runJob(c.r, c.pull, i + 1, first.length);
      }
      setTicked(new Set());
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); setJob(null); }
  };
  const start = async (r: Row, pull: string) => {
    setProblem(null);
    setBusy(true);
    try { await runJob(r, pull, 1, 1); }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); setJob(null); }
  };
  const mapping = (r: Row) => r.d.mapping === "tested"
    ? onView?.({ kind: "preview", operation: "mapping_preview_draft", arguments: { source: r.source, dataset: r.d.name } },
               `I opened the preview of the ${r.source} ${r.d.name} mapping on the canvas.`)
    : onView?.({ kind: "mapping", operation: "mapping_get_draft", arguments: { source: r.source, dataset: r.d.name } },
               `I opened the mapping of ${r.source} ${r.d.name} on the canvas.`);
  const remap = (r: Row, p: Pull) => start(r, p.name);             // the job checks the mapping against that pull, or writes it
  const show = (run: RunData) => setShown((s) => (s && s.run_id === run.run_id && s.dataset === run.dataset ? null : run));
  const rejects = (run: RunData) => (reason: string) => onView?.(
    { kind: "rejects", operation: "ingest_list_rejects", arguments: { source: run.source, dataset: run.dataset, run_id: run.run_id, reason } },
    `I opened the rows the ${run.source} ${run.dataset} load of ${when(run.run_id)} rejected because "${reason}" on the canvas.`);
  const flip = (r: Row) => setOpen((o) => { const n = new Set(o); if (n.has(key(r))) n.delete(key(r)); else n.add(key(r)); return n; });
  const profile = (r: Row) => (p: Pull) => onView?.(
    { kind: "profile", operation: "mapping_get_source_profile", arguments: { source: r.source, dataset: r.d.name, snapshot: p.name } },
    `I opened the profile of the ${name(r)}${p.name ? ` pull ${p.name}` : ""} on the canvas.`);

  return (
    <div className="sources">
      {(act || map) && (
        <div className="sources-bar action">
          <button type="button" className="small" onClick={loadSelected} disabled={busy || chosen.length === 0}>
            {busy ? (job ? "Mapping…" : "Loading…") : chosen.length ? `Load selected (${chosen.length})` : "Load selected"}
          </button>
          {job ? <span className="hint small">mapping the {job.name}{job.of > 1 && ` (${job.n} of ${job.of})`}: {STAGE[job.stage] ?? job.stage}… a minute or two</span>
               : <span className="hint small">tick a dataset for its newest pull, or open it and tick a pull; a dataset with no approved mapping is mapped first, by Lore, and approving the mapping on its preview loads it</span>}
          {problem && <span className="error"> {problem}</span>}
        </div>
      )}
      <table className="grid">
        <thead>
          <tr><th></th><th>Source</th><th>Dataset</th><th>Template</th><th>Mapping</th><th>Loads</th><th>Last load</th><th>Pulls</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <Fragment key={key(r)}>
            <tr>
              <td className="act">
                <input type="checkbox" checked={ticked.has(ckey(r, newest(r)))} disabled={busy} onChange={() => toggle(r, newest(r))}
                       title={approved(r) ? "Load at the newest pull" : "No approved mapping yet: Lore maps it first; approving the mapping on its preview loads it"} />
              </td>
              <td>{r.source}</td>
              <td>{r.d.name}</td>
              <td>{r.d.template ? <span title={r.d.template_targets.join(", ")}>ships</span> : <span className="muted">none</span>}</td>
              <td><Mapping r={r} start={map && !busy ? start : undefined} open={onView ? mapping : undefined} /></td>
              <td>{r.d.loads || <span className="muted">0</span>}</td>
              <td className={r.d.last_load ? "pick" : undefined} onClick={() => r.d.last_load && show(r.d.last_load)}><Load d={r.d} /></td>
              <td className="act"><button type="button" className="link" onClick={() => flip(r)}>{open.has(key(r)) ? "hide" : `${r.d.pulls.length} ▸`}</button></td>
            </tr>
            {open.has(key(r)) && <Pulls r={r} picked={(p) => ticked.has(ckey(r, p.name))} busy={busy} toggle={(p) => toggle(r, p.name)}
                                        remap={map ? (p) => remap(r, p) : undefined} show={show} profile={onView ? profile(r) : undefined} />}
            {shown && shown.source === r.source && shown.dataset === r.d.name && (
              <tr className="pulls"><td></td><td colSpan={7}><Run data={shown} show={onView ? rejects(shown) : undefined} /></td></tr>
            )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
