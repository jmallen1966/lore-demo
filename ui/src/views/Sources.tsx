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
export type SourcesData = { sources: Source[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Row = { source: string; d: Dataset };

const STATE: Record<string, string> = { draft: "draft", tested: "awaiting approval", active: "active", superseded: "superseded" };

/** "2026-12-08 19:26" from a 20261208T192600Z stamp. */
function when(stamp: string): string {
  return stamp.length >= 13 ? `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6, 8)} ${stamp.slice(9, 11)}:${stamp.slice(11, 13)}` : stamp;
}

function Mapping({ d }: { d: Dataset }) {
  if (d.mapping === "none") return <span className="muted">none</span>;
  const state = STATE[d.mapping] ?? d.mapping;
  return <>{state} <span className="muted">v{when(d.mapping_version)}</span>{d.problems > 0 && <> · {d.problems} open</>}</>;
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

/** The row opened: its pulls, newest first, each with the load that took it and a Load of its own. */
function Pulls({ r, busy, load }: { r: Row; busy: boolean; load: (r: Row, pull: Pull) => void }) {
  return (
    <tr className="pulls">
      <td></td>
      <td colSpan={7}>
        <table className="grid narrow">
          <tbody>
            {r.d.pulls.map((p) => (
              <tr key={p.name}>
                <td>{p.name || <span className="muted">the dataset's files</span>}</td>
                <td className="muted">{p.load ? <>loaded {when(p.load.run_id)} · {outcome(p.load)}</> : "not loaded"}</td>
                <td className="act"><span className="action"><button type="button" className="small quiet" disabled={busy} onClick={() => load(r, p)}>{p.load ? "Load again" : "Load"}</button></span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </td>
    </tr>
  );
}

export function Sources({ data, onView, act, say }: { data: SourcesData; onView?: (view: ViewRef, said: string) => void;
  act?: Act; say?: (text: string) => void }) {
  const rows: Row[] = data.sources.flatMap((s) => s.datasets.map((d) => ({ source: s.name, d })));
  const key = (r: Row) => `${r.source}/${r.d.name}`;
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const approved = (r: Row) => r.d.mapping === "active";
  const toggle = (r: Row) => setTicked((t) => { const n = new Set(t); if (n.has(key(r))) n.delete(key(r)); else n.add(key(r)); return n; });
  const chosen = rows.filter((r) => ticked.has(key(r)));
  const name = (r: Row) => `${r.source} ${r.d.name}`;

  const loadSelected = async () => {
    if (chosen.length === 0) return;
    setProblem(null);
    const direct = act ? chosen.filter(approved) : [];
    const first = chosen.filter((r) => !direct.includes(r));
    try {
      for (const [i, r] of direct.entries()) {
        setBusy(key(r));
        const last = i === direct.length - 1;
        await act!("ingest_run_load", { source: r.source, dataset: r.d.name }, last ? `I loaded ${direct.map(name).join(", ")} in the panel.` : undefined);
      }
      if (first.length && say) say(`Load the ${first.map(name).join(" and the ")}.`);
      setTicked(new Set());
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(null); }
  };
  const mapping = (r: Row) => r.d.mapping !== "none" && onView?.(
    { kind: "mapping", operation: "mapping_get_draft", arguments: { source: r.source, dataset: r.d.name } },
    `I opened the mapping of ${r.source} ${r.d.name} on the canvas.`);
  const lastLoad = (r: Row) => r.d.last_load && onView?.(
    { kind: "run", operation: "ingest_get_load", arguments: { source: r.source, dataset: r.d.name, run_id: r.d.last_load.run_id } },
    `I opened the last load of ${r.source} ${r.d.name} on the canvas.`);
  const map = (r: Row) => say?.(r.d.mapping === "none" ? `Map the ${r.source} ${r.d.name}.` : `Update the mapping of the ${r.source} ${r.d.name}.`);
  const flip = (r: Row) => setOpen((o) => { const n = new Set(o); if (n.has(key(r))) n.delete(key(r)); else n.add(key(r)); return n; });
  /** One pull, loaded as the person when the mapping is approved; asked of the assistant otherwise. */
  const loadPull = async (r: Row, p: Pull) => {
    const which = p.name ? `the ${p.name} pull of ` : "";
    if (!approved(r) || !act) { say?.(`Load ${which}the ${name(r)}.`); return; }
    setProblem(null); setBusy(key(r));
    try { await act("ingest_run_load", { source: r.source, dataset: r.d.name, snapshot: p.name }, `I loaded ${which}${name(r)} in the panel.`); }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(null); }
  };

  return (
    <div className="sources">
      {(act || say) && (
        <div className="sources-bar action">
          <button type="button" className="small" onClick={loadSelected} disabled={busy !== null || chosen.length === 0}>
            {busy ? `Loading ${busy}…` : chosen.length ? `Load selected (${chosen.length})` : "Load selected"}
          </button>
          <span className="hint small">tick the datasets to load at their newest pull; a first load builds the mapping with the assistant</span>
          {problem && <span className="error"> {problem}</span>}
        </div>
      )}
      <table className="grid">
        <thead>
          <tr><th></th><th>Source</th><th>Dataset</th><th>Template</th><th>Mapping</th><th></th><th>Loads</th><th>Last load</th><th>Pulls</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <Fragment key={key(r)}>
            <tr>
              <td className="act">
                <input type="checkbox" checked={ticked.has(key(r))} disabled={busy !== null} onChange={() => toggle(r)}
                       title={approved(r) ? "Load at the newest pull" : "First load: the mapping is built with the assistant, then loaded"} />
              </td>
              <td>{r.source}</td>
              <td>{r.d.name}</td>
              <td>{r.d.template ? "ships" : <span className="muted">none</span>}</td>
              <td className={onView && r.d.mapping !== "none" ? "pick" : undefined} onClick={() => mapping(r)}><Mapping d={r.d} /></td>
              <td className="act">
                {say && <span className="action"><button type="button" className="small quiet" onClick={() => map(r)}>{r.d.mapping === "none" ? "Map" : "Remap"}</button></span>}
              </td>
              <td>{r.d.loads || <span className="muted">0</span>}</td>
              <td className={onView && r.d.last_load ? "pick" : undefined} onClick={() => lastLoad(r)}><Load d={r.d} /></td>
              <td className="act"><button type="button" className="link" onClick={() => flip(r)}>{open.has(key(r)) ? "hide" : `${r.d.pulls.length} ▸`}</button></td>
            </tr>
            {open.has(key(r)) && <Pulls r={r} busy={busy !== null} load={loadPull} />}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
