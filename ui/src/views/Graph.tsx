// What the graph holds: one row per type with its kinds, counts and sources; a row lists that type.
type KindCount = { kind: string; count: number };
type TypeCount = { type: string; count: number; kinds: KindCount[]; sources: string[] };
export type GraphData = { entities: number; last_load: string; types: TypeCount[] };

const SOURCE: Record<string, string> = { servicenow: "ServiceNow", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty",
  slack: "Slack", human: "a person" };
const source = (s: string) => SOURCE[s] || s;
const words = (k: string) => k.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/_/g, " ");

/** A run id as a time to read: 20261209T153005Z → 9 Dec 2026 15:30 UTC. */
function when(run: string): string {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(run);
  if (!m) return run;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(m[3])} ${months[Number(m[2]) - 1]} ${m[1]} ${m[4]}:${m[5]} UTC`;
}

export function Graph({ data, list }: { data: GraphData; list?: (type: string) => void }) {
  return (
    <div className="profile graph">
      <p className="hint">graph · {data.entities} entities{data.last_load ? ` · last load ${when(data.last_load)}` : " · nothing loaded yet"}</p>
      {data.types.length === 0 && <p className="hint">The graph is empty.</p>}
      {data.types.length > 0 && (
        <table className="grid">
          <thead><tr><th>Type</th><th>Entities</th><th>Kinds</th><th>From</th></tr></thead>
          <tbody>
            {data.types.map((t) => (
              <tr key={t.type}>
                <td>
                  {list ? <span className="card-link-inline" role="button" tabIndex={0} onClick={() => list(t.type)}
                    onKeyDown={(e) => e.key === "Enter" && list(t.type)}>{words(t.type)}</span> : words(t.type)}
                </td>
                <td><b>{t.count}</b></td>
                <td className="muted">{t.kinds.filter((k) => k.kind).map((k) => `${k.kind} ${k.count}`).join(" · ")}</td>
                <td className="muted">{t.sources.map(source).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
