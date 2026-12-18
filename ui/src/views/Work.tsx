// What waits on a person: tags across the top, one per kind with its count, in two runs, what the judge can take and
// what waits on the person; one tag lit at a time and the list below is that kind alone, fetched when the tag is lit
// (2026-12-17, after ten stacked sections tried to do too much: the opener pulls the counts and one row, the list comes
// when a kind is opened). Judge sits in the canvas header while a judgeable tag is lit. Each row opens where the
// decision is made; a fix row is approved or dismissed, any other row dismissed until its cause changes.
import { useContext, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Judge, ViewRef } from "../api";
import { CanvasTools } from "../slot";

export type WorkItem = { item_id: string; kind: string; subject_id: string; subject_name: string; type: string; title: string;
  detail: string; since: string; tier: number; field: string; other_id: string; reason: string; source: string; dataset: string };
export type WorkData = { kind: string; total: number; counts: Record<string, number>; items: WorkItem[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;
const PAGE = 100;

const HEADING: Record<string, string> = { pending: "Changes waiting on you", merge: "Merges to decide", fix: "Fixes to decide",
  duplicates: "Possible duplicates", orphans: "Entities with no relationship", conflicts: "Fields the sources disagree on",
  loose_ends: "Links a load could not write", confirm: "Entities to confirm", reconfirm: "Confirmations to give again",
  rejects: "Rows a load keeps rejecting" };
const JUDGED: Record<string, string> = { duplicates: "Judge them", orphans: "Judge them", conflicts: "Judge them", loose_ends: "Judge them" };
const TO_JUDGE = ["duplicates", "orphans", "conflicts", "loose_ends"];
const TO_DECIDE = ["pending", "merge", "fix", "confirm", "reconfirm", "rejects"];
const TAG: Record<string, string> = { pending: "Changes", merge: "Merges", fix: "Fixes", duplicates: "Duplicates", orphans: "Orphans",
  conflicts: "Conflicts", loose_ends: "Loose ends", confirm: "Confirm", reconfirm: "Confirm again", rejects: "Rejects" };

/** The view a row opens: the decisions for a pending action, the candidates of its type for a duplicate pair, the
 *  rejected rows for rejects, the entity card for the rest. */
function target(i: WorkItem): ViewRef {
  if (i.kind === "pending") return { kind: "pending", operation: "review_list_actions", arguments: {} };
  if (i.kind === "duplicates") return { kind: "candidates", operation: "review_list_candidates", arguments: { type: i.type } };
  if (i.kind === "rejects") {
    return { kind: "rejects", operation: "ingest_list_rejects", arguments: { source: i.source, dataset: i.dataset, reason: i.reason } };
  }
  return { kind: "entity", operation: "explore_get_entity", arguments: { entity_id: i.subject_id } };
}

function Row({ i, act, onView }: { i: WorkItem; act: Act; onView?: (view: ViewRef, said: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dismiss = async () => {
    setBusy(true); setError(null);
    try { await act("review_delete_work", { item_id: i.item_id }, `I dismissed "${i.title}" from the work list in the panel.`); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const approve = async () => {                      // a fix: the write it names is made; a merge: every record of the thing joins one
    setBusy(true); setError(null);
    const call = i.kind === "fix" ? ["quality_approve_fix", { proposal_id: i.item_id.slice("fix:".length) }] as const
                                  : ["review_approve_group", { proposal_ids: i.item_id.slice("merge:".length).split("+") }] as const;
    try { await act(call[0], call[1], `I approved "${i.title}" on the work list in the panel.`); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  return (
    <div className="work-row">
      <div className="work-main">
        <span className="card-link-inline" role="button" tabIndex={0}
          onClick={() => onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}
          onKeyDown={(e) => e.key === "Enter" && onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}>{i.title}</span>
        <div className="card-why">{i.detail}{i.tier < 9 ? ` · tier ${i.tier}` : ""}</div>
        {error && <div className="error">{error}</div>}
      </div>
      <span className="action">
        {(i.kind === "fix" || i.kind === "merge") && <button className="quiet" disabled={busy} onClick={approve}
          title={i.kind === "fix" ? "make the write the judge proposed" : "every source's record joins one entity"}>{i.kind === "merge" ? "merge" : "approve"}</button>}
        <button className="quiet" disabled={busy} onClick={dismiss}
        title={i.kind === "fix" ? "turn the judgement down; the finding comes back for the next pass" : "leave the list until this changes"}>dismiss</button></span>
    </div>
  );
}

/** Asks for the judging pass over every unjudged pair, or every unjudged finding of one kind: each judgement comes
 *  back as a merge or a fix to decide. */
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

/** The lit kind's own first page, fetched when the tag is lit and again when its count moves. */
function List({ kind, count, act, onView, load }: { kind: string; count: number; act: Act; onView?: (view: ViewRef, said: string) => void; load?: Load }) {
  const [rows, setRows] = useState<WorkItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fetch = useRef(load); fetch.current = load;       // the canvas remakes load each render; a refetch follows the count, not the render
  useEffect(() => {
    setRows(null); setError(null);
    if (!fetch.current || count === 0) { setRows([]); return; }
    let live = true;
    fetch.current("review_list_work", { kind, limit: PAGE })
      .then((out) => { if (live) setRows((out as WorkData).items); })
      .catch((e) => { if (live) setError(String((e as Error).message ?? e)); });
    return () => { live = false; };
  }, [kind, count]);
  if (error) return <p className="hint error">{error}</p>;
  if (rows === null) return <p className="hint">Loading…</p>;
  return (
    <div className="work-list">
      <p className="hint">{HEADING[kind]}{rows.length < count ? ` · first ${rows.length} of ${count}` : ""}</p>
      {rows.map((i) => <Row key={i.item_id} i={i} act={act} onView={onView} />)}
      {rows.length === 0 && <div className="card-why">Nothing here.</div>}
    </div>
  );
}

function Tags({ kinds, counts, lit, pick }: { kinds: string[]; counts: Record<string, number>; lit: string | null; pick: (k: string) => void }) {
  return (
    <span className="tags">
      {kinds.map((k) => (
        <button key={k} type="button" className={"tag" + (lit === k ? " on" : "") + ((counts[k] ?? 0) === 0 ? " off" : "")} onClick={() => pick(k)}>
          {TAG[k]} <span className="count">{counts[k] ?? 0}</span>
        </button>
      ))}
    </span>
  );
}

export function Work({ data, act, onView, judge, load }: { data: WorkData; act: Act; onView?: (view: ViewRef, said: string) => void;
  judge?: Judge; load?: Load }) {
  const slot = useContext(CanvasTools);
  const [lit, setLit] = useState<string | null>(data.kind || null);
  const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
  const tools = lit && JUDGED[lit] && judge && (data.counts[lit] ?? 0) > 0
    ? <JudgeButton judge={judge} kind={lit} label={JUDGED[lit]} /> : null;
  return (
    <div className="profile work">
      {tools && (slot ? createPortal(tools, slot) : tools)}
      <p className="hint">{total} waiting</p>
      <div className="tag-runs">
        <span className="tag-run"><span className="muted small">to judge</span><Tags kinds={TO_JUDGE} counts={data.counts} lit={lit} pick={setLit} /></span>
        <span className="tag-run"><span className="muted small">to decide</span><Tags kinds={TO_DECIDE} counts={data.counts} lit={lit} pick={setLit} /></span>
      </div>
      {lit ? <List kind={lit} count={data.counts[lit] ?? 0} act={act} onView={onView} load={load} />
           : <p className="hint">{total === 0 ? "Nothing is waiting on you." : "Open a kind."}</p>}
    </div>
  );
}
