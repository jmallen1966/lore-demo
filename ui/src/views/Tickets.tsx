// The incident tickets in the lake, newest first; a row opens the incident with its records from every source.
type Ticket = { number: string; opened_at: string; resolved_at: string; state: string; priority: string;
  short_description: string; service: string; assignment_group: string };
export type TicketsData = { total: number; tickets: Ticket[] };

const day = (iso: string) => (iso ? iso.slice(0, 10) : "");

export function Tickets({ data, pick }: { data: TicketsData; pick?: (number: string) => void }) {
  return (
    <div className="profile">
      <p className="hint">incidents · {data.total}{data.tickets.length < data.total ? ` · newest ${data.tickets.length}` : ""}</p>
      {data.tickets.length === 0 && <p className="hint">The lake holds no incident tickets.</p>}
      {data.tickets.length > 0 && (
        <table className="grid">
          <thead><tr><th>Number</th><th>Opened</th><th>Incident</th><th>Service</th><th>Priority</th><th>State</th></tr></thead>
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
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
