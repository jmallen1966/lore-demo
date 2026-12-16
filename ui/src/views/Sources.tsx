// The datasets the lake holds, by source, with what Lore has done with each: the template, the mapping's state, the
// loads and the newest load's outcome, and whether a pull is newer than the last load. Two acts live here. Mapping is
// a judgement, so Map / Remap asks the assistant, which drafts, asks its open questions and stops at the preview for
// approval. Loading is the person's own click: tick the rows, Load selected. A row with an approved mapping loads at
// once, one run through the API as themselves, the listing fetched again when it ends; a row without one goes to the
// assistant in the person's words, since a first load builds the mapping. A row opens to its last ten pulls, each
// with the load that took it and a Load of its own, so an older pull can be loaded, or any pull loaded again.
import { Fragment, useState } from "react";
import { ViewRef } from "../api";

type LastLoad = { run_id: string; snapshot: string; status: string; entities: number; relationships: number; rejected: number; error: string };
type Pull = { name: string; load: LastLoad | null };
type Dataset = { name: string; template: boolean; mapping: string; mapping_version: string; problems: number;
  loads: number; last_load: LastLoad | null; pulls: Pull[] };
type Source = { name: string; datasets: Dataset[] };
type IncidentsDataset = { source: string; dataset: string };
export type SourcesData = { sources: Source[]; incidents: IncidentsDataset[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Row = { source: string; d: Dataset };

const STATE: Record<string, string> = { draft: "draft", tested: "awaiting approval", active: "active", superseded: "superseded" };

/** "2026-12-08 19:26" from a 20261208T192600Z stamp. */
function when(stamp: string): string {
  return stamp.length >= 13 ? `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6, 8)} ${stamp.slice(9, 11)}:${stamp.slice(11, 13)}` : stamp;
}

/** The one mapping cell: Map where there is none, which starts the process with the assistant; otherwise the state,
 *  which opens the mapping, or the preview when it waits for approval, since that is where approval happens. */
function Mapping({ r, say, open }: { r: Row; say?: (text: string) => void; open?: (r: Row) => void }) {
  const d = r.d;
  if (d.mapping === "none") {
    return say ? <span className="action"><button type="button" className="small quiet" onClick={() => say(`Map the ${r.source} ${d.name}.`)}>Map</button></span>
               : <span className="muted">none</span>;
  }
  const state = STATE[d.mapping] ?? d.mapping;
  const text = <>{state} <span className="muted">{when(d.mapping_version).slice(5)}</span>{d.problems > 0 && <> · {d.problems} open</>}</>;
  return open ? <button type="button" className="link" onClick={() => open(r)} title={d.mapping === "tested" ? "Open the preview to approve" : "Open the mapping"}>{text}</button> : text;
}

function outcome(l: LastLoad): string {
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
function Pulls({ r, picked, busy, toggle, remap }: { r: Row; picked: (p: Pull) => boolean; busy: boolean; toggle: (p: Pull) => void;
  remap?: (p: Pull) => void }) {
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
                <td className="muted">{p.load ? <>loaded {when(p.load.run_id)} · {outcome(p.load)}</> : "not loaded"}</td>
                <td className="act">{remap && p.name && <span className="action"><button type="button" className="small quiet" disabled={busy} onClick={() => remap(p)}>{r.d.mapping === "none" ? "Map against this pull" : "Remap against this pull"}</button></span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </td>
    </tr>
  );
}

type Choice = { r: Row; pull: string };    // one pull of one dataset; a row's tick is its newest pull

export function Sources({ data, onView, act, say }: { data: SourcesData; onView?: (view: ViewRef, said: string) => void;
  act?: Act; say?: (text: string) => void }) {
  const rows: Row[] = data.sources.flatMap((s) => s.datasets.map((d) => ({ source: s.name, d })));
  const key = (r: Row) => `${r.source}/${r.d.name}`;
  const newest = (r: Row) => r.d.pulls[0]?.name ?? "";
  const ckey = (r: Row, pull: string) => `${key(r)}@${pull}`;
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const approved = (r: Row) => r.d.mapping === "active";
  const toggle = (r: Row, pull: string) => setTicked((t) => { const n = new Set(t); const k = ckey(r, pull); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const chosen: Choice[] = rows.flatMap((r) => r.d.pulls.filter((p) => ticked.has(ckey(r, p.name))).map((p) => ({ r, pull: p.name })));
  const name = (r: Row) => `${r.source} ${r.d.name}`;
  const words = (c: Choice) => (c.pull && c.pull !== newest(c.r) ? `the ${c.pull} pull of the ${name(c.r)}` : `the ${name(c.r)}`);
  /** A ticked dataset with no approved mapping is mapped first, against the pull ticked; the load is a later tick. */
  const mapWords = (c: Choice) => (c.pull && c.pull !== newest(c.r) ? `the ${name(c.r)} against the ${c.pull} pull` : `the ${name(c.r)}`);

  const loadSelected = async () => {
    if (chosen.length === 0) return;
    setProblem(null);
    const direct = act ? chosen.filter((c) => approved(c.r)) : [];
    const first = chosen.filter((c) => !direct.includes(c));
    try {
      for (const [i, c] of direct.entries()) {
        setBusy(key(c.r));
        const last = i === direct.length - 1;
        await act!("ingest_run_load", { source: c.r.source, dataset: c.r.d.name, snapshot: c.pull },
                   last ? `I loaded ${direct.map(words).join(", ")} in the panel.` : undefined);
      }
      if (first.length && say) say(`Map ${first.map(mapWords).join(" and ")}.`);
      setTicked(new Set());
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(null); }
  };
  const mapping = (r: Row) => r.d.mapping === "tested"
    ? onView?.({ kind: "preview", operation: "mapping_preview_draft", arguments: { source: r.source, dataset: r.d.name } },
               `I opened the preview of the ${r.source} ${r.d.name} mapping on the canvas.`)
    : onView?.({ kind: "mapping", operation: "mapping_get_draft", arguments: { source: r.source, dataset: r.d.name } },
               `I opened the mapping of ${r.source} ${r.d.name} on the canvas.`);
  const remap = (r: Row, p: Pull) => say?.(r.d.mapping === "none" ? `Map the ${name(r)} against the ${p.name} pull.`
                                                                 : `Update the mapping of the ${name(r)} against the ${p.name} pull.`);
  const lastLoad = (r: Row) => r.d.last_load && onView?.(
    { kind: "run", operation: "ingest_get_load", arguments: { source: r.source, dataset: r.d.name, run_id: r.d.last_load.run_id } },
    `I opened the last load of ${r.source} ${r.d.name} on the canvas.`);
  const flip = (r: Row) => setOpen((o) => { const n = new Set(o); if (n.has(key(r))) n.delete(key(r)); else n.add(key(r)); return n; });

  return (
    <div className="sources">
      {(act || say) && (
        <div className="sources-bar action">
          <button type="button" className="small" onClick={loadSelected} disabled={busy !== null || chosen.length === 0}>
            {busy ? `Loading ${busy}…` : chosen.length ? `Load selected (${chosen.length})` : "Load selected"}
          </button>
          <span className="hint small">tick a dataset for its newest pull, or open it and tick a pull; a dataset with no approved mapping is mapped with the assistant first, then ticked again</span>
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
                <input type="checkbox" checked={ticked.has(ckey(r, newest(r)))} disabled={busy !== null} onChange={() => toggle(r, newest(r))}
                       title={approved(r) ? "Load at the newest pull" : "No approved mapping yet: the assistant builds it first; tick again to load"} />
              </td>
              <td>{r.source}</td>
              <td>{r.d.name}</td>
              <td>{r.d.template ? "ships" : <span className="muted">none</span>}</td>
              <td><Mapping r={r} say={say} open={onView ? mapping : undefined} /></td>
              <td>{r.d.loads || <span className="muted">0</span>}</td>
              <td className={onView && r.d.last_load ? "pick" : undefined} onClick={() => lastLoad(r)}><Load d={r.d} /></td>
              <td className="act"><button type="button" className="link" onClick={() => flip(r)}>{open.has(key(r)) ? "hide" : `${r.d.pulls.length} ▸`}</button></td>
            </tr>
            {open.has(key(r)) && <Pulls r={r} picked={(p) => ticked.has(ckey(r, p.name))} busy={busy !== null} toggle={(p) => toggle(r, p.name)}
                                        remap={say ? (p) => remap(r, p) : undefined} />}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
