type RejectRow = { table: string; key: string; reason: string; cause: string; values: Record<string, string> };
type ReasonCount = { reason: string; cause: string; count: number };
export type RejectsData = { run_id: string; source: string; dataset: string; reason: string; total: number; reasons: ReasonCount[]; rows: RejectRow[] };

/** The cause the loader tagged: what the reason points at. */
const CAUSE: Record<string, string> = { mapping: "the mapping", source: "the source", either: "the mapping or the source: the values decide" };

/** The rows a run rejected, each with the values its reason names, so a person can see whether the mapping or the
 *  source needs a change. */
export function Rejects({ data }: { data: RejectsData }) {
  const shown = data.rows.length;
  return (
    <div className="profile rejects">
      <p className="hint">
        run {data.run_id} · {data.source} / {data.dataset} · {data.reason ? <>reason: {data.reason} · </> : null}
        <b>{data.total}</b> rejected row{data.total === 1 ? "" : "s"}{shown < data.total ? `, first ${shown} shown` : ""}
      </p>
      {data.reasons.length > 0 && (
        <table className="grid">
          <thead><tr><th>Reason</th><th>Rows</th><th>Points at</th></tr></thead>
          <tbody>
            {data.reasons.map((c) => <tr key={c.reason}><td>{c.reason}</td><td>{c.count}</td><td className="muted">{CAUSE[c.cause] ?? c.cause}</td></tr>)}
          </tbody>
        </table>
      )}
      {shown === 0 ? <p className="muted">Nothing was rejected.</p> : (
        <table className="grid">
          <thead><tr><th>Table</th><th>Key</th>{!data.reason && <th>Reason</th>}<th>Cause</th><th>Values</th></tr></thead>
          <tbody>
            {data.rows.map((r, i) => (
              <tr key={i}>
                <td>{r.table}</td>
                <td>{r.key}</td>
                {!data.reason && <td>{r.reason}</td>}
                <td className="muted">{r.cause}</td>
                <td className="muted">{Object.entries(r.values).map(([k, v]) => `${k} = ${v === "" ? "(empty)" : v}`).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
