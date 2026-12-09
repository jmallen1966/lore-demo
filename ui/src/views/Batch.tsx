import { RunData } from "./Run";

type Skipped = { source: string; dataset: string; snapshot: string; reason: string; detail: string };
export type BatchData = { batch_id: string; started_by: string; chosen: string; runs: RunData[]; skipped: Skipped[] };

export function Batch({ data }: { data: BatchData }) {
  const sum = (k: keyof RunData) => data.runs.reduce((n, r) => n + (r[k] as number), 0);
  return (
    <div className="profile batch">
      <p className="hint">batch {data.batch_id} · {data.chosen} · by {data.started_by}</p>
      <p>
        <b>{data.runs.length}</b> loaded · <b className={data.skipped.length ? "warn" : ""}>{data.skipped.length}</b> skipped ·{" "}
        <b>{sum("entities")}</b> entities · <b>{sum("relationships")}</b> relationships ·{" "}
        <b className={sum("rejected") ? "warn" : ""}>{sum("rejected")}</b> rejected
      </p>
      {data.runs.length > 0 && (
        <table className="grid">
          <thead>
            <tr><th>Source</th><th>Dataset</th><th>Snapshot</th><th>Run</th><th>Status</th><th>Entities</th><th>Relationships</th><th>Rejected</th><th>In the graph</th></tr>
          </thead>
          <tbody>
            {data.runs.map((r) => (
              <tr key={r.run_id + r.source + r.dataset}>
                <td>{r.source}</td><td>{r.dataset}</td><td>{r.snapshot || "flat"}</td><td className="muted">{r.run_id}</td>
                <td>{r.status}</td><td>{r.entities}</td><td>{r.relationships}</td>
                <td className={r.rejected ? "warn" : ""}>{r.rejected}</td>
                <td className="muted">{r.created} created, {r.updated} updated, {r.matched} matched, {r.linked} linked, {r.retired} retired{r.ambiguous ? `, ${r.ambiguous} ambiguous` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data.skipped.length > 0 && (
        <details open>
          <summary><b className="warn">Skipped</b> · {data.skipped.length}</summary>
          <table className="grid">
            <thead><tr><th>Source</th><th>Dataset</th><th>Snapshot</th><th>Reason</th><th>Detail</th></tr></thead>
            <tbody>
              {data.skipped.map((k, i) => (
                <tr key={i}><td>{k.source}</td><td>{k.dataset}</td><td>{k.snapshot || "newest"}</td><td>{k.reason}</td><td className="muted">{k.detail}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  );
}
