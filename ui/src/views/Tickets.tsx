// The incident tickets in the lake, newest opened first; a row opens the incident with its records from every source.
// The view opens with whatever page the assistant read; the table is the whole list, so when that page is short of
// the total it fetches every ticket, up to the listing's cap, as the signed-in person.
// Tags above the table filter by where the replay stands: all, replayed (approved), proposed, rejected when any are,
// and none; each carries its count and one is lit at a time. The Replay column says the same per row. A checkbox on
// every row and one in the header over the rows shown pick the incidents to replay; "Replay selected" writes those,
// again where one exists, a few at a time, and the column fills in as they land.
import { useEffect, useState } from "react";
import type { Write } from "./Incident";

type Ticket = { number: string; opened_at: string; resolved_at: string; state: string; priority: string;
  short_description: string; service: string; assignment_group: string; replay: string };
export type TicketsData = { total: number; tickets: Ticket[] };
type ReplayRow = { number: string; status: string; created: string; steps: number };
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

const day = (iso: string) => (iso ? iso.slice(0, 10) : "");
/** Sources write times in their own offsets, so order as instants, newest first; an unreadable time sorts last. */
const instant = (iso: string) => { const t = Date.parse(iso); return Number.isNaN(t) ? -Infinity : t; };

// The filter's tags in order, each the status word the list uses; "" is a ticket with no replay.
const FILTERS: { key: string; label: string }[] = [
  { key: "all", label: "All" }, { key: "approved", label: "Replayed" }, { key: "proposed", label: "Proposed" },
  { key: "rejected", label: "Rejected" }, { key: "", label: "None" }];

export function Tickets({ data, pick, load, write }: { data: TicketsData; pick?: (number: string) => void; load?: Load; write?: Write }) {
  const [replays, setReplays] = useState<Record<string, ReplayRow>>({});
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [tickets, setTickets] = useState<Ticket[]>(data.tickets);
  useEffect(() => {
    setTickets(data.tickets);
    if (!load || data.tickets.length >= data.total) return;
    load("incident_list_tickets", { limit: 200 })
      .then((d) => setTickets((d as TicketsData).tickets))
      .catch(() => undefined);   // the page the assistant read stays
  }, [data]);   // eslint-disable-line react-hooks/exhaustive-deps
  const refresh = () => {
    if (!load) return;
    load("incident_list_replays", { limit: 200 })
      .then((d) => setReplays(Object.fromEntries(((d as { replays: ReplayRow[] }).replays).map((r) => [r.number, r]))))
      .catch(() => undefined);
  };
  useEffect(refresh, [data.total]);   // eslint-disable-line react-hooks/exhaustive-deps
  const status = (t: Ticket) => replays[t.number]?.status ?? t.replay;     // the list's own column, then the job's progress
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const ordered = [...tickets].sort((a, b) => instant(b.opened_at) - instant(a.opened_at));
  const counts: Record<string, number> = { all: ordered.length };
  for (const t of ordered) counts[status(t)] = (counts[status(t)] ?? 0) + 1;
  const shown = filter === "all" ? ordered : ordered.filter((t) => status(t) === filter);
  const selected = ordered.filter((t) => picked.has(t.number));
  const allShown = shown.length > 0 && shown.every((t) => picked.has(t.number));
  const toggle = (number: string) => setPicked((p) => { const n = new Set(p); if (n.has(number)) n.delete(number); else n.add(number); return n; });
  const toggleShown = () => setPicked((p) => {
    const n = new Set(p);
    if (allShown) shown.forEach((t) => n.delete(t.number)); else shown.forEach((t) => n.add(t.number));
    return n;
  });
  const replaySelected = async () => {
    if (!write || selected.length === 0) return;
    const numbers = selected.map((t) => t.number);
    const rerun = selected.some((t) => !!status(t));   // a picked ticket with a replay is written again
    setError(null); setProgress(`0 of ${numbers.length}`);
    try {
      const r = await write({ numbers, rerun }, (j) => { setProgress(`${j.done} of ${j.total}`); refresh(); });
      if (r.failed.length) setError(`${r.failed.length} failed: ${r.failed.map((f) => f.number).join(", ")}`);
      setPicked(new Set());
    } catch (e) { setError(String((e as Error).message ?? e)); }
    setProgress(null); refresh();
  };
  return (
    <div className="profile">
      <p className="hint">
        incidents · {data.total}{tickets.length < data.total ? ` · newest ${tickets.length}` : ""}
        {write && load && (progress
          ? <span className="muted"> · writing replays, {progress}</span>
          : <button type="button" className="clear inline" disabled={selected.length === 0} onClick={replaySelected}>
              Replay selected ({selected.length})</button>)}
      </p>
      {error && <p className="error">{error}</p>}
      {tickets.length === 0 && <p className="hint">The lake holds no incident tickets.</p>}
      {tickets.length > 0 && (
        <span className="tags tickets-filter">
          {FILTERS.filter((f) => f.key !== "rejected" || (counts.rejected ?? 0) > 0).map((f) => (
            <button key={f.key} type="button" className={"tag" + (filter === f.key ? " on" : "") + ((counts[f.key] ?? 0) === 0 ? " off" : "")}
                    onClick={() => setFilter(f.key)}>
              {f.label} <span className="count">{counts[f.key] ?? 0}</span>
            </button>
          ))}
        </span>
      )}
      {tickets.length > 0 && shown.length === 0 && <p className="hint">No incident has a replay in that state.</p>}
      {shown.length > 0 && (
        <table className="grid">
          <thead><tr>
            {write && <th className="pick"><input type="checkbox" checked={allShown} onChange={toggleShown} title="every row shown" /></th>}
            <th>Number</th><th>Opened</th><th>Incident</th><th>Service</th><th>Priority</th><th>State</th><th>Replay</th></tr></thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.number} className={pick ? "pick-row" : ""} tabIndex={pick ? 0 : undefined}
                  onClick={() => pick?.(t.number)} onKeyDown={(e) => e.key === "Enter" && pick?.(t.number)}>
                {write && <td className="pick" onClick={(e) => e.stopPropagation()}>
                  <input type="checkbox" checked={picked.has(t.number)} onChange={() => toggle(t.number)} /></td>}
                <td className="nowrap">{t.number}</td>
                <td className="nowrap">{day(t.opened_at)}</td>
                <td>{t.short_description}<div className="card-why">{t.assignment_group}</div></td>
                <td>{t.service}</td>
                <td className="nowrap">{t.priority}</td>
                <td className="nowrap">{t.state}</td>
                <td className="nowrap">{status(t)
                  ? <span className={`incident-tag tag-${status(t)}`}>{status(t)}</span>
                  : <span className="muted">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
