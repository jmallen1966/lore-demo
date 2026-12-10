// How complete the graph is, per type: how many entities, how many stand alone, and how many carry each field.
type FieldCoverage = { field: string; required: boolean; filled: number; share: number };
type TypeCoverage = { type: string; total: number; unlinked: number; fields: FieldCoverage[] };
export type CoverageData = { type: string; types: TypeCoverage[] };

export function Coverage({ data }: { data: CoverageData }) {
  return (
    <div className="profile">
      <p className="hint">coverage · {data.type || "every type"}</p>
      {data.types.length === 0 && <p className="hint">The graph is empty.</p>}
      {data.types.map((t) => (
        <div key={t.type} className="card-section">
          <div className="card-label">{t.type} · {t.total} · {t.unlinked} without links</div>
          <table className="grid">
            <thead><tr><th>Field</th><th>Filled</th><th>Share</th></tr></thead>
            <tbody>
              {t.fields.map((f) => (
                <tr key={f.field} className={f.filled === 0 ? "muted" : ""}>
                  <td>{f.field.replace(/_/g, " ")}{f.required ? " *" : ""}</td>
                  <td>{f.filled} of {t.total}</td>
                  <td>
                    <span className="bar" style={{ width: `${Math.round(f.share * 100)}%` }} />
                    {Math.round(f.share * 100)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}
