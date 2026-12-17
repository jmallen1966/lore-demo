// What waits on a person, as one list of decisions in collapsible sections, one per kind: pending changes, merges to
// decide, possible duplicates, entities to confirm or confirm again, rows a load keeps rejecting. A section with items
// starts open, an empty one is a heading with its count. Each row opens where the decision is made; a row can be
// dismissed until its cause changes.
import { useState } from "react";
import { Judge, ViewRef } from "../api";

export type WorkItem = { item_id: string; kind: string; subject_id: string; subject_name: string; type: string; title: string;
  detail: string; since: string; tier: number; field: string; other_id: string; reason: string; source: string; dataset: string };
export type WorkData = { kind: string; total: number; counts: Record<string, number>; items: WorkItem[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

const HEADING: Record<string, string> = { pending: "Changes waiting on you", merge: "Merges to decide",
  duplicates: "Possible duplicates", confirm: "Entities to confirm", reconfirm: "Confirmations to give again",
  rejects: "Rows a load keeps rejecting" };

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
  return (
    <div className="work-row">
      <div className="work-main">
        <span className="card-link-inline" role="button" tabIndex={0}
          onClick={() => onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}
          onKeyDown={(e) => e.key === "Enter" && onView?.(target(i), `I opened ${i.subject_name} from the work list.`)}>{i.title}</span>
        <div className="card-why">{i.detail}{i.tier < 9 ? ` · tier ${i.tier}` : ""}</div>
        {error && <div className="error">{error}</div>}
      </div>
      <span className="action"><button className="quiet" disabled={busy} onClick={dismiss} title="leave the list until this changes">dismiss</button></span>
    </div>
  );
}

/** Asks for the judging pass over every unjudged pair: each judgement comes back as a merge to decide. */
export function JudgeButton({ judge, type, label }: { judge: Judge; type?: string; label: string }) {
  const [stage, setStage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setError(null);
    try {
      const job = await judge({ type: type || undefined }, (j) => setStage(j.stage));
      if (job.failed) setError(job.failed);
    }
    catch (e) { setError(String((e as Error).message ?? e)); }
    finally { setStage(""); }
  };
  return (
    <span className="action">
      <button type="button" className="quiet" onClick={(e) => { e.preventDefault(); void run(); }} disabled={stage !== ""}
              title="Lore judges each pair from its names, fields, links and sources; you decide each judgement">
        {stage ? `Judging… ${stage}` : label}
      </button>
      {error && <span className="error"> {error}</span>}
    </span>
  );
}

export function Work({ data, act, onView, judge }: { data: WorkData; act: Act; onView?: (view: ViewRef, said: string) => void;
  judge?: Judge }) {
  const kinds = Object.keys(HEADING).filter((k) => !data.kind || k === data.kind);
  const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
  return (
    <div className="profile work">
      <p className="hint">decisions{data.kind ? ` · ${HEADING[data.kind].toLowerCase()}` : ""} · {total} waiting{data.items.length < data.total ? ` · first ${data.items.length} shown` : ""}</p>
      {total === 0 && <p className="hint">Nothing is waiting on you.</p>}
      {kinds.map((k) => {
        const rows = data.items.filter((i) => i.kind === k);
        return (
          <details key={k} className="card-section work-kind" open={rows.length > 0}>
            <summary className="card-label">{HEADING[k]} <span className="count">{data.counts[k] ?? 0}</span>
              {k === "duplicates" && judge && (data.counts[k] ?? 0) > 0 && <JudgeButton judge={judge} label="Judge them" />}</summary>
            {rows.map((i) => <Row key={i.item_id} i={i} act={act} onView={onView} />)}
            {rows.length === 0 && <div className="card-why">Nothing here.</div>}
          </details>
        );
      })}
    </div>
  );
}
