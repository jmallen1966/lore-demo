// What waits on a person, as one list: decisions the assistant left to them, merges to decide, fields sources disagree
// on, rows a load keeps rejecting.
// Each row opens where the decision is made; a row can be dismissed until its cause changes.
import { useState } from "react";
import { ViewRef } from "../api";

export type WorkItem = { item_id: string; kind: string; subject_id: string; subject_name: string; type: string; title: string;
  detail: string; since: string; tier: number; field: string; reason: string; source: string; dataset: string };
export type WorkData = { kind: string; total: number; counts: Record<string, number>; items: WorkItem[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

const HEADING: Record<string, string> = { pending: "Decisions waiting on you", merge: "Merges to decide",
  conflict: "Fields the sources disagree on", confirm: "Entities to confirm", rejects: "Rows a load keeps rejecting" };

/** The view a row opens: the decisions for a pending action, the entity card for a merge or a conflict, the rejected
 *  rows for rejects. */
function target(i: WorkItem): ViewRef {
  if (i.kind === "pending") return { kind: "pending", operation: "review_list_actions", arguments: {} };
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

export function Work({ data, act, onView }: { data: WorkData; act: Act; onView?: (view: ViewRef, said: string) => void }) {
  const kinds = Object.keys(HEADING).filter((k) => data.items.some((i) => i.kind === k));
  const counts = Object.entries(data.counts).map(([k, n]) => `${n} ${k === "rejects" ? "rejects" : k === "pending" ? "pending" : k + (n === 1 ? "" : "s")}`).join(" · ");
  return (
    <div className="profile work">
      <p className="hint">work{data.kind ? ` · ${data.kind}` : ""} · {counts}{data.items.length < data.total ? ` · first ${data.items.length} shown` : ""}</p>
      {data.total === 0 && <p className="hint">Nothing is waiting on you.</p>}
      {kinds.map((k) => (
        <div key={k} className="card-section">
          <div className="card-label">{HEADING[k]}</div>
          {data.items.filter((i) => i.kind === k).map((i) => <Row key={i.item_id} i={i} act={act} onView={onView} />)}
        </div>
      ))}
    </div>
  );
}
