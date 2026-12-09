type Entity = { id: string; type: string; kind: string; name: string; status: string;
  source_keys: string[]; source_names: string[] };
export type EntitiesData = { query: string; total: number; entities: Entity[] };

export function Entities({ data }: { data: EntitiesData }) {
  return (
    <div className="profile entities">
      <p className="hint">entities · "{data.query}" · {data.entities.length} of {data.total}</p>
      {data.total === 0 && <p className="hint">Nothing in the graph matches.</p>}
      {data.entities.length > 0 && (
        <table className="grid">
          <thead><tr><th>Name</th><th>Type</th><th>Kind</th><th>Status</th><th>Sources</th></tr></thead>
          <tbody>
            {data.entities.map((e) => (
              <tr key={e.id}>
                <td>{e.name}</td><td>{e.type}</td><td className="muted">{e.kind}</td>
                <td className={e.status === "active" ? "" : "muted"}>{e.status}</td>
                <td className="muted">
                  {e.source_keys.map((k, i) => (
                    <span key={k}>{i > 0 && " · "}{k}{e.source_names[i] ? ` "${e.source_names[i]}"` : ""}</span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
