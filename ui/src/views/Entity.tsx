type Relationship = { type: string; direction: string; other_id: string; other_type: string; other_name: string;
  properties: Record<string, unknown> };
export type EntityData = { id: string; type: string; kind: string; name: string; status: string; last_seen_run: string;
  source_keys: string[]; source_names: string[]; fields: Record<string, unknown>; relationships: Relationship[] };

const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));

export function Entity({ data }: { data: EntityData }) {
  const fields = Object.entries(data.fields);
  return (
    <div className="profile entity">
      <p className="hint">entity · {data.name} · {data.type} · {data.kind} · {data.status} · last seen {data.last_seen_run}</p>
      <table className="grid">
        <thead><tr><th>Field</th><th>Value</th></tr></thead>
        <tbody>
          {fields.map(([k, v]) => <tr key={k}><td>{k}</td><td>{show(v)}</td></tr>)}
          <tr>
            <td>sources</td>
            <td className="muted">
              {data.source_keys.map((k, i) => (
                <span key={k}>{i > 0 && " · "}{k}{data.source_names[i] ? ` "${data.source_names[i]}"` : ""}</span>
              ))}
            </td>
          </tr>
        </tbody>
      </table>
      <details>
        <summary><b>Relationships</b> · {data.relationships.length}</summary>
        {data.relationships.length === 0 && <p className="hint">None.</p>}
        {data.relationships.length > 0 && (
          <table className="grid">
            <thead><tr><th>Type</th><th></th><th>Entity</th><th>Type</th><th>Properties</th></tr></thead>
            <tbody>
              {data.relationships.map((r, i) => (
                <tr key={i}>
                  <td>{r.type}</td>
                  <td className="muted">{r.direction === "out" ? "→" : "←"}</td>
                  <td>{r.other_name}</td>
                  <td className="muted">{r.other_type}</td>
                  <td className="muted">{Object.entries(r.properties).map(([k, v]) => `${k}: ${show(v)}`).join(" · ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </details>
    </div>
  );
}
