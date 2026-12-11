// The incident tickets in the lake, newest first; a row opens the incident with its records from every source.
// The Replay column says which have a replay and where it stands; "Replay all" writes one for every ticket that
// has none yet, a few at a time, and the column fills in as they land.
import { useEffect, useState } from "react";
import type { Write } from "./Incident";

type Ticket = { number: string; opened_at: string; resolved_at: string; state: string; priority: string;
  short_description: string; service: string; assignment_group: string; replay: string };
export type TicketsData = { total: number; tickets: Ticket[] };
type ReplayRow = { number: string; status: string; created: string; steps: number };
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

const day = (iso: string) => (iso ? iso.slice(0, 10) : "");

export function Tickets({ data, pick, load, write }: { data: TicketsData; pick?: (number: string) => void; load?: Load; write?: Write }) {
  const [replays, setReplays] = useState<Record<string, ReplayRow>>({});
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const refresh = () => {
    if (!load) return;
    load("incident_list_replays", { limit: 200 })
      .then((d) => setReplays(Object.fromEntries(((d as { replays: ReplayRow[] }).replays).map((r) => [r.number, r]))))
      .catch(() => undefined);
  };
  useEffect(refresh, [data.total]);   // eslint-disable-line react-hooks/exhaustive-deps
  const status = (t: Ticket) => replays[t.number]?.status ?? t.replay;     // the list's own column, then the job's progress
  const missing = data.tickets.filter((t) => !status(t)).map((t) => t.number);
  const all = async () => {
    if (!write || missing.length === 0) return;
    setError(null); setProgress(`0 of ${missing.length}`);
    try {
      const r = await write({ all: true }, (j) => { setProgress(`${j.done} of ${j.total}`); refresh(); });
      if (r.failed.length) setError(`${r.failed.length} failed: ${r.failed.map((f) => f.number).join(", ")}`);
    } catch (e) { setError(String((e as Error).message ?? e)); }
    setProgress(null); refresh();
  };
  return (
    <div className="profile">
      <p className="hint">
        incidents · {data.total}{data.tickets.length < data.total ? ` · newest ${data.tickets.length}` : ""}
        {write && load && (progress
          ? <span className="muted"> · writing replays, {progress}</span>
          : missing.length > 0 && <button type="button" className="clear inline" onClick={all}>Replay all ({missing.length} without)</button>)}
      </p>
      {error && <p className="error">{error}</p>}
      {data.tickets.length === 0 && <p className="hint">The lake holds no incident tickets.</p>}
      {data.tickets.length > 0 && (
        <table className="grid">
          <thead><tr><th>Number</th><th>Opened</th><th>Incident</th><th>Service</th><th>Priority</th><th>State</th><th>Replay</th></tr></thead>
          <tbody>
            {data.tickets.map((t) => (
              <tr key={t.number} className={pick ? "pick-row" : ""} tabIndex={pick ? 0 : undefined}
                  onClick={() => pick?.(t.number)} onKeyDown={(e) => e.key === "Enter" && pick?.(t.number)}>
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
