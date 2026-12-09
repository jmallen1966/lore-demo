type RejectRow = { table: string; key: string; reason: string; values: Record<string, string> };
export type RejectsData = { run_id: string; source: string; dataset: string; reason: string; total: number; rows: RejectRow[] };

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
      {shown === 0 ? <p className="muted">Nothing was rejected.</p> : (
        <table className="grid">
          <thead><tr><th>Table</th><th>Key</th>{!data.reason && <th>Reason</th>}<th>Values</th></tr></thead>
          <tbody>
            {data.rows.map((r, i) => (
              <tr key={i}>
                <td>{r.table}</td>
                <td>{r.key}</td>
                {!data.reason && <td>{r.reason}</td>}
                <td className="muted">{Object.entries(r.values).map(([k, v]) => `${k} = ${v === "" ? "(empty)" : v}`).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
