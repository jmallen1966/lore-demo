// What waits on a person, as one queue of proposals (2026-12-18, after the owner found ten tags in two rows and a
// Judge per kind clunky): one Judge in the canvas header runs the judging pass over every kind of finding nobody has
// judged, pairs then orphans, conflicts and loose ends, and the unjudged are one count beside it, not rows. The rows
// are what waits on the person, in the list's order: changes, merges, fixes, confirmations, rejects; a row of filter
// tags above them with counts, All lit by default. Each row says its kind, asks its question, gives the judge's reason
// under it, and has approve where the row is a merge or a fix and dismiss always. A checkbox on every row and one in
// the header over the rows shown pick several; Approve selected and Dismiss selected run the row's own operation one
// after another, each recorded under the person, so no new core tool. Each row opens where the decision is made.
import { useContext, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Judge, ViewRef } from "../api";
import { CanvasTools } from "../slot";

export type WorkItem = { item_id: string; kind: string; subject_id: string; subject_name: string; type: string; title: string;
  detail: string; since: string; tier: number; field: string; other_id: string; reason: string; source: string; dataset: string };
export type WorkData = { kind: string; total: number; counts: Record<string, number>; items: WorkItem[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;
const PAGE = 200;

const TO_JUDGE = ["duplicates", "orphans", "conflicts", "loose_ends"];      // findings nobody has judged: one count, not rows
const TO_DECIDE = ["pending", "merge", "fix", "confirm", "reconfirm", "rejects"];
const TAG: Record<string, string> = { pending: "Changes", merge: "Merges", fix: "Fixes", confirm: "Confirm", reconfirm: "Confirm again",
  rejects: "Rejects" };
const WORD: Record<string, string> = { pending: "change", merge: "merge", fix: "fix", confirm: "confirm", reconfirm: "confirm again",
  rejects: "rejects" };
const APPROVABLE = new Set(["merge", "fix"]);

/** The view a row opens: the decisions for a pending action, the rejected rows for rejects, the entity card for the rest. */
function target(i: WorkItem): ViewRef {
  if (i.kind === "pending") return { kind: "pending", operation: "review_list_actions", arguments: {} };
  if (i.kind === "rejects") {
    return { kind: "rejects", operation: "ingest_list_rejects", arguments: { source: i.source, dataset: i.dataset, reason: i.reason } };
  }
  return { kind: "entity", operation: "explore_get_entity", arguments: { entity_id: i.subject_id } };
}

/** The operation a row's approval runs: a fix makes the write the judge named; a merge joins every record of the thing. */
function approval(i: WorkItem): readonly [string, Record<string, unknown>] | null {
  if (i.kind === "fix") return ["quality_approve_fix", { proposal_id: i.item_id.slice("fix:".length) }];
  if (i.kind === "merge") return ["review_approve_group", { proposal_ids: i.item_id.slice("merge:".length).split("+") }];
  return null;
}

function Row({ i, act, onView, picked, toggle }: { i: WorkItem; act: Act; onView?: (view: ViewRef, said: string) => void;
  picked: boolean; toggle: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (call: readonly [string, Record<string, unknown>], said: string) => {
    setBusy(true); setError(null);
    try { await act(call[0], call[1], said); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const approve = approval(i);
  return (
    <div className="work-row">
      <input type="checkbox" className="work-pick" checked={picked} onChange={toggle} aria-label={`pick ${i.title}`} />
      <div className="work-main">
        <span className={`incident-tag tag-${i.kind}`}>{WORD[i.kind] ?? i.kind}</span>
        <span className="card-link-inline" role="button" tabIndex={0}
          onClick={() => onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}
          onKeyDown={(e) => e.key === "Enter" && onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}>{i.title}</span>
        <div className="card-why">{i.detail}{i.tier < 9 ? ` · tier ${i.tier}` : ""}</div>
        {error && <div className="error">{error}</div>}
      </div>
      <span className="action">
        {approve && <button className="quiet" disabled={busy} onClick={() => run(approve, `I approved "${i.title}" on the work list in the panel.`)}
          title={i.kind === "fix" ? "make the write the judge proposed" : "every source's record joins one entity"}>approve</button>}
        <button className="quiet" disabled={busy}
          onClick={() => run(["review_delete_work", { item_id: i.item_id }], `I dismissed "${i.title}" from the work list in the panel.`)}
          title={i.kind === "fix" ? "turn the judgement down; the finding comes back for the next pass" : "leave the list until this changes"}>dismiss</button>
      </span>
    </div>
  );
}

/** Asks for the judging pass: over every unjudged finding of every kind (the Work page), or the unjudged pairs of
 *  one type (the candidates); each judgement comes back as a merge or a fix to decide. */
export function JudgeButton({ judge, type, kind, label }: { judge: Judge; type?: string; kind?: string; label: string }) {
  const [stage, setStage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setError(null);
    try {
      const job = await judge({ type: type || undefined, kind: kind || undefined }, (j) => setStage(j.stage));
      if (job.failed) setError(job.failed);
    }
    catch (e) { setError(String((e as Error).message ?? e)); }
    finally { setStage(""); }
  };
  return (
    <span className="action">
      <button type="button" className="quiet" onClick={(e) => { e.preventDefault(); void run(); }} disabled={stage !== ""}
              title="Lore judges each from its records, neighbours and sources; you decide each judgement">
        {stage ? `Judging… ${stage}` : label}
      </button>
      {error && <span className="error"> {error}</span>}
    </span>
  );
}

/** Every kind that waits on the person, each fetched when its count is first seen and again when it moves, so an
 *  approval or a dismissal updates the queue without refetching the rest. A kind's newest request is the one that
 *  lands (a counter, not an effect cleanup: development mounts an effect twice, and a cleanup that dropped the first
 *  run's results left the page loading for good). */
function useQueue(counts: Record<string, number>, load?: Load) {
  const [rows, setRows] = useState<Record<string, WorkItem[]>>({});
  const [error, setError] = useState<string | null>(null);
  const fetch = useRef(load); fetch.current = load;       // the canvas remakes load each render; a refetch follows the count, not the render
  const key = TO_DECIDE.map((k) => counts[k] ?? 0).join(",");
  const seen = useRef<Record<string, number>>({});
  const asked = useRef<Record<string, number>>({});
  useEffect(() => {
    for (const k of TO_DECIDE) {
      const n = counts[k] ?? 0;
      if (seen.current[k] === n) continue;
      seen.current[k] = n;
      const mine = (asked.current[k] = (asked.current[k] ?? 0) + 1);
      if (n === 0 || !fetch.current) { setRows((r) => ({ ...r, [k]: [] })); continue; }
      fetch.current("review_list_work", { kind: k, limit: PAGE })
        .then((out) => { if (asked.current[k] === mine) setRows((r) => ({ ...r, [k]: (out as WorkData).items })); })
        .catch((e) => { if (asked.current[k] === mine) setError(String((e as Error).message ?? e)); });
    }
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps
  const loaded = TO_DECIDE.every((k) => (counts[k] ?? 0) === 0 || rows[k] !== undefined);
  return { rows, error, loaded };
}

export function Work({ data, act, onView, judge, load }: { data: WorkData; act: Act; onView?: (view: ViewRef, said: string) => void;
  judge?: Judge; load?: Load }) {
  const slot = useContext(CanvasTools);
  const [lit, setLit] = useState<string>(TAG[data.kind] ? data.kind : "all");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [bulk, setBulk] = useState<string | null>(null);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const { rows, error, loaded } = useQueue(data.counts, load);
  const unjudged = TO_JUDGE.reduce((n, k) => n + (data.counts[k] ?? 0), 0);
  const waiting = TO_DECIDE.reduce((n, k) => n + (data.counts[k] ?? 0), 0);
  const all = TO_DECIDE.flatMap((k) => rows[k] ?? []);
  const shown = lit === "all" ? all : all.filter((i) => i.kind === lit);
  const selected = all.filter((i) => picked.has(i.item_id));
  const approvable = selected.filter((i) => APPROVABLE.has(i.kind));
  const allShown = shown.length > 0 && shown.every((i) => picked.has(i.item_id));
  const toggle = (id: string) => setPicked((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const toggleShown = () => setPicked((p) => {
    const n = new Set(p);
    if (allShown) shown.forEach((i) => n.delete(i.item_id)); else shown.forEach((i) => n.add(i.item_id));
    return n;
  });
  /** The picked rows' own operations, one after another, each the person's; the conversation hears of it once. */
  const decideSelected = async (what: "approve" | "dismiss") => {
    const items = what === "approve" ? approvable : selected;
    if (items.length === 0) return;
    setBulk(`${what === "approve" ? "approving" : "dismissing"} 0 of ${items.length}`); setBulkError(null);
    let done = 0; const failed: string[] = [];
    for (const i of items) {
      const call = what === "approve" ? approval(i)! : ["review_delete_work", { item_id: i.item_id }] as const;
      const last = done + failed.length === items.length - 1;
      const said = last ? `I ${what === "approve" ? "approved" : "dismissed"} ${items.length} items on the work list in the panel.` : undefined;
      try { await act(call[0], call[1], said); done += 1; }
      catch (e) { failed.push(`${i.title}: ${String((e as Error).message ?? e)}`); }
      setBulk(`${what === "approve" ? "approving" : "dismissing"} ${done + failed.length} of ${items.length}`);
    }
    if (failed.length) setBulkError(`${failed.length} failed: ${failed.join("; ")}`);
    setPicked(new Set()); setBulk(null);
  };
  const tools = judge && unjudged > 0 ? <JudgeButton judge={judge} kind="all" label={`Judge ${unjudged} findings`} /> : null;
  return (
    <div className="profile work">
      {tools && (slot ? createPortal(tools, slot) : tools)}
      <p className="hint">
        {waiting} to decide{unjudged > 0 ? ` · ${unjudged} findings not yet judged` : ""}
        {bulk ? <span className="muted"> · {bulk}</span> : selected.length > 0 && <>
          <button type="button" className="clear inline" disabled={approvable.length === 0} onClick={() => decideSelected("approve")}
                  title="merges and fixes among the picked; the rest have no approval">Approve selected ({approvable.length})</button>
          <button type="button" className="clear inline" onClick={() => decideSelected("dismiss")}>Dismiss selected ({selected.length})</button>
        </>}
      </p>
      {bulkError && <p className="error">{bulkError}</p>}
      <div className="tags work-filter">
        <button type="button" className={"tag" + (lit === "all" ? " on" : "")} onClick={() => setLit("all")}>All <span className="count">{waiting}</span></button>
        {TO_DECIDE.map((k) => (
          <button key={k} type="button" className={"tag" + (lit === k ? " on" : "") + ((data.counts[k] ?? 0) === 0 ? " off" : "")} onClick={() => setLit(k)}>
            {TAG[k]} <span className="count">{data.counts[k] ?? 0}</span>
          </button>
        ))}
        {shown.length > 0 && <label className="work-pick-all muted small">
          <input type="checkbox" checked={allShown} onChange={toggleShown} /> every row shown</label>}
      </div>
      {error && <p className="hint error">{error}</p>}
      {!loaded && !error && <p className="hint">Loading…</p>}
      {loaded && shown.length === 0 && (
        <p className="hint">{waiting === 0 ? (unjudged > 0 ? "Nothing waits on you until the findings are judged." : "Nothing is waiting on you.")
                                           : "Nothing of that kind."}</p>
      )}
      {loaded && shown.length > 0 && (
        <div className="work-list">
          {shown.map((i) => <Row key={i.item_id} i={i} act={act} onView={onView} picked={picked.has(i.item_id)} toggle={() => toggle(i.item_id)} />)}
        </div>
      )}
    </div>
  );
}
