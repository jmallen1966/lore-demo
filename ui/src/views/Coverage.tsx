// How complete the graph is: a block per type that opens into one per kind, each with how many entities, how many
// stand alone, and how many carry each of the kind's fields. The first type starts open.
type FieldCoverage = { field: string; required: boolean; filled: number; share: number };
type TypeCoverage = { type: string; kind: string; total: number; unlinked: number; fields: FieldCoverage[] };
export type CoverageData = { type: string; types: TypeCoverage[] };

/** The share of required values present: required fields filled over required fields times entities. */
function required(blocks: TypeCoverage[]): string {
  let have = 0, want = 0;
  for (const t of blocks) for (const f of t.fields) if (f.required) { have += f.filled; want += t.total; }
  return want ? `required ${Math.round((have / want) * 100)}%` : "no required fields";
}

function Block({ t, open }: { t: TypeCoverage; open: boolean }) {
  const weak = t.fields.filter((f) => f.filled === 0).length;
  return (
    <details className="card-section coverage-kind" open={open}>
      <summary className="card-slot">
        {t.kind ? `${t.kind} ${t.type.toLowerCase()}` : t.type} · {t.total}
        <span className="muted"> · {required([t])} · {t.unlinked} without links · {weak} empty field{weak === 1 ? "" : "s"}</span>
      </summary>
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
    </details>
  );
}

export function Coverage({ data }: { data: CoverageData }) {
  const types: string[] = [];
  for (const t of data.types) if (!types.includes(t.type)) types.push(t.type);
  return (
    <div className="profile">
      <p className="hint">coverage · {data.type || "every type"}</p>
      {types.length === 0 && <p className="hint">The graph is empty.</p>}
      {types.map((type, i) => {
        const blocks = data.types.filter((t) => t.type === type);
        const total = blocks.reduce((n, t) => n + t.total, 0);
        const unlinked = blocks.reduce((n, t) => n + t.unlinked, 0);
        const kinds = blocks.length > 1 || blocks[0].kind;
        return (
          <details key={type} className="card-section" open={i === 0}>
            <summary className="card-label">
              {type} · {total}<span className="muted"> · {required(blocks)} · {unlinked} without links{kinds ? ` · ${blocks.length} kinds` : ""}</span>
            </summary>
            {blocks.map((t, j) => <Block key={t.kind || type} t={t} open={!kinds || j === 0} />)}
          </details>
        );
      })}
    </div>
  );
}
