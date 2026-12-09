// The trust order per entity type: which source's value stands for a field when several sources give it.
export type TrustData = { rows: { type: string; sources: string[] }[] };

export function Trust({ data }: { data: TrustData }) {
  return (
    <div className="profile trust">
      <p className="hint">trust · which source wins a field, per type · set by an administrator</p>
      <table className="grid">
        <thead><tr><th>Type</th><th>Trusted sources, most trusted first</th></tr></thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.type}>
              <td>{r.type}</td>
              <td>{r.sources.length ? r.sources.join(", then ") : <span className="muted">none set · the first source to give a field keeps it</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
