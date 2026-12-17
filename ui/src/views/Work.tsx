// What waits on a person, as one list of decisions in collapsible sections, one per kind: pending changes, merges to
// decide, possible duplicates, entities to confirm or confirm again, rows a load keeps rejecting. A section with items
// starts open, an empty one is a heading with its count. Each row opens where the decision is made; a row can be
// dismissed until its cause changes. The list comes as one page in kind order, so a kind the page did not reach
// fetches its own page (2026-12-17, after 182 merges filled the page and the kinds below read empty beside their counts).
import { useEffect, useRef, useState } from "react";
import { Judge, ViewRef } from "../api";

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
  const approve = async () => {                      // a fix: the write it names is made
    setBusy(true); setError(null);
    try { await act("quality_approve_fix", { proposal_id: i.item_id.slice("fix:".length) }, `I approved "${i.title}" on the work list in the panel.`); }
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
        {i.kind === "fix" && <button className="quiet" disabled={busy} onClick={approve} title="make the write the judge proposed">approve</button>}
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

/** One kind's section: the rows the list's page gave it, or its own page when the list's page fell short of its count. */
function Section({ kind, count, given, act, onView, judge, load }: { kind: string; count: number; given: WorkItem[]; act: Act;
  onView?: (view: ViewRef, said: string) => void; judge?: Judge; load?: Load }) {
  const [own, setOwn] = useState<WorkItem[] | null>(null);
  const short = given.length < count;
  const fetch = useRef(load); fetch.current = load;       // the canvas remakes load each render; a refetch follows the count, not the render
  useEffect(() => {
    setOwn(null);
    if (!short || !fetch.current) return;
    let live = true;
    fetch.current("review_list_work", { kind, limit: PAGE }).then((out) => { if (live) setOwn((out as WorkData).items); }).catch(() => {});
    return () => { live = false; };
  }, [kind, count, short]);
  const rows = own ?? given;
  return (
    <details className="card-section work-kind" open={count > 0}>
      <summary className="card-label">{HEADING[kind]} <span className="count">{count}</span>
        {rows.length < count && <span className="muted small"> · first {rows.length} shown</span>}
        {JUDGED[kind] && judge && count > 0 && <JudgeButton judge={judge} kind={kind} label={JUDGED[kind]} />}</summary>
      {rows.map((i) => <Row key={i.item_id} i={i} act={act} onView={onView} />)}
      {rows.length === 0 && <div className="card-why">{count > 0 ? "Loading…" : "Nothing here."}</div>}
    </details>
  );
}

export function Work({ data, act, onView, judge, load }: { data: WorkData; act: Act; onView?: (view: ViewRef, said: string) => void;
  judge?: Judge; load?: Load }) {
  const kinds = Object.keys(HEADING).filter((k) => !data.kind || k === data.kind);
  const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
  return (
    <div className="profile work">
      <p className="hint">decisions{data.kind ? ` · ${HEADING[data.kind].toLowerCase()}` : ""} · {total} waiting</p>
      {total === 0 && <p className="hint">Nothing is waiting on you.</p>}
      {kinds.map((k) => (
        <Section key={k} kind={k} count={data.counts[k] ?? 0} given={data.items.filter((i) => i.kind === k)}
                 act={act} onView={onView} judge={judge} load={load} />
      ))}
    </div>
  );
}
