type Holdings = { source: string; dataset: string; profiles: number; drafts: number; previews: number;
  approvals: number; active: boolean; loads: number };
export type WorkspaceData = { source: string; dataset: string; datasets: Holdings[]; batches: number; matches: number;
  entities: Record<string, number> };

export function Workspace({ data }: { data: WorkspaceData }) {
  const scope = data.dataset ? `${data.source}/${data.dataset}` : data.source || "everything";
  const total = Object.values(data.entities).reduce((n, c) => n + c, 0);
  const graph = total ? Object.entries(data.entities).map(([t, n]) => `${n} ${t}`).join(", ") : "empty";
  return (
    <div className="profile workspace">
      <p className="hint">workspace · {scope} · {data.batches} batch records · {data.matches} match proposals · graph: {graph}</p>
      {data.datasets.length === 0 && <p className="hint">Nothing saved for this scope.</p>}
      {data.datasets.length > 0 && (
        <table className="grid">
          <thead>
            <tr><th>Source</th><th>Dataset</th><th>Profiles</th><th>Drafts</th><th>Previews</th><th>Approvals</th><th>Mapping</th><th>Loads</th></tr>
          </thead>
          <tbody>
            {data.datasets.map((r) => (
              <tr key={r.source + "/" + r.dataset}>
                <td>{r.source}</td><td>{r.dataset}</td>
                <td>{r.profiles}</td><td>{r.drafts}</td><td>{r.previews}</td><td>{r.approvals}</td>
                <td className={r.active ? "" : "muted"}>{r.active ? "active" : "none"}</td>
                <td>{r.loads}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
