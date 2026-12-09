type RejectCount = { reason: string; count: number; examples: string[] };
export type RunData = { run_id: string; source: string; dataset: string; snapshot: string; mapping_version: string;
  started_by: string; status: string; rows_in: Record<string, number>; entities: number; relationships: number;
  rejected: number; by_target: Record<string, number>; by_type: Record<string, number>; rejects: RejectCount[];
  created: number; updated: number; linked: number; unresolved_ends: number; retired: number; matched: number;
  ambiguous: number; error: string };

function Counts({ title, counts }: { title: string; counts: Record<string, number> }) {
  return (
    <details>
      <summary><b>{title}</b> · {Object.values(counts).reduce((n, c) => n + c, 0)}</summary>
      <table className="grid">
        <tbody>
          {Object.entries(counts).map(([k, n]) => <tr key={k}><th>{k}</th><td>{n}</td></tr>)}
        </tbody>
      </table>
    </details>
  );
}

export function Run({ data }: { data: RunData }) {
  const rows = Object.entries(data.rows_in).map(([t, n]) => `${t} ${n}`).join(", ");
  return (
    <div className="profile run">
      <p className="hint">
        run {data.run_id} · {data.source} / {data.dataset} · snapshot {data.snapshot || "flat"} · mapping version {data.mapping_version} ·
        {" "}by {data.started_by} · rows in: {rows}
      </p>
      <p>
        <b>{data.status}</b> · <b>{data.entities}</b> entities · <b>{data.relationships}</b> relationships ·{" "}
        <b className={data.rejected ? "warn" : ""}>{data.rejected}</b> rejected
      </p>
      {data.status === "applied" && (
        <p className="muted small">
          In the graph: {data.created} created, {data.updated} updated, {data.matched} matched to another source's entity,{" "}
          {data.linked} linked, {data.retired} retired
          {data.ambiguous > 0 && <span className="warn">, {data.ambiguous} ambiguous between several entities</span>}
          {data.unresolved_ends > 0 && <span className="warn">, {data.unresolved_ends} links skipped for an end with no entity</span>}
        </p>
      )}
      {data.error && <p className="hint error">The load was written but the graph refused it ({data.error}); repeat the run.</p>}
      <Counts title="Entities" counts={data.by_target} />
      <Counts title="Relationships" counts={data.by_type} />
      {data.rejects.length > 0 && (
        <details open>
          <summary><b className="warn">Rejected</b> · {data.rejected}</summary>
          <table className="grid">
            <thead><tr><th>Reason</th><th>Rows</th><th>Examples</th></tr></thead>
            <tbody>
              {data.rejects.map((j) => (
                <tr key={j.reason}><td>{j.reason}</td><td>{j.count}</td><td className="muted">{j.examples.join(", ")}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  );
}
