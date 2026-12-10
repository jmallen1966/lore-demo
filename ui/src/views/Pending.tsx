// Decisions waiting on the person: what each would do and until when, with the two buttons that decide it. The
// assistant proposed these; only the person who asked can do them, here.
import { useState } from "react";

export type PendingRow = { action_id: string; operation: string; title: string; preview: Record<string, unknown>;
  created_at: string; expires_at: string };
export type PendingData = { total: number; actions: PendingRow[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

const SKIP = new Set(["source", "dataset", "snapshot", "arguments"]);   // already in the title, or raw

/** "14:05 UTC" from a 20261210T140500Z stamp. */
function clock(stamp: string): string {
  return stamp.length >= 13 ? `${stamp.slice(9, 11)}:${stamp.slice(11, 13)} UTC` : stamp;
}

/** A preview value in words: numbers as they are, lists of counted things as "name n", changes as "field: old →
 *  new", maps as "key n". */
function words(v: unknown): string {
  if (Array.isArray(v)) return v.map((x) => {
    if (x && typeof x === "object" && "target" in (x as object)) return `${(x as { target: string }).target} ${(x as { count: number }).count}`;
    if (x && typeof x === "object" && "from_value" in (x as object)) {
      const c = x as { field: string; from_value: string; to_value: string };
      return `${c.field.replace(/_/g, " ")}: ${c.from_value || "nothing"} → ${c.to_value}`;
    }
    if (x && typeof x === "object" && "name" in (x as object)) return (x as { name: string }).name;
    return String(x);
  }).join("; ");
  if (v && typeof v === "object") return Object.entries(v as Record<string, unknown>).map(([k, n]) => `${k} ${String(n)}`).join(", ");
  return String(v);
}

function Row({ a, act }: { a: PendingRow; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async (op: string, said: string) => {
    setBusy(true); setError(null);
    try { await act(op, { action_id: a.action_id }, said); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const facts = Object.entries(a.preview).filter(([k, v]) => !SKIP.has(k) && v !== "" && v !== null && !(Array.isArray(v) && v.length === 0));
  return (
    <div className="work-row">
      <div className="work-main">
        <div className="card-title">{a.title}</div>
        {facts.map(([k, v]) => <div key={k} className="card-why">{k.replace(/_/g, " ")}: {words(v)}</div>)}
        <div className="card-why">asked for at {clock(a.created_at)} · open until {clock(a.expires_at)}</div>
        {error && <div className="error">{error}</div>}
      </div>
      <span className="action">
        <button disabled={busy} onClick={() => go("review_approve_action", `I did "${a.title}" in the panel.`)}>Do it</button>{" "}
        <button className="quiet" disabled={busy} onClick={() => go("review_delete_action", `I cancelled "${a.title}" in the panel.`)}>Cancel</button>
      </span>
    </div>
  );
}

export function Pending({ data, act }: { data: PendingData; act: Act }) {
  return (
    <div className="profile work">
      <p className="hint">decisions · {data.total}</p>
      {data.total === 0 && <p className="hint">Nothing is waiting on your decision.</p>}
      {data.actions.map((a) => <Row key={a.action_id} a={a} act={act} />)}
    </div>
  );
}
