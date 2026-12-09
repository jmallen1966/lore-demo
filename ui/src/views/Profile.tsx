type Column = { name: string; kind: string; filled: number; distinct: number; max_length: number | null;
  keys: string[] | null; item_kind: string | null; values: Record<string, number> | null };
type Table = { name: string; file: string; rows: number; columns_with_values: number; columns: Column[];
  empty_columns: string[]; parent: string | null };
export type ProfileData = { source: string; dataset: string; snapshot: string; tables: Table[];
  skipped: { file: string; reason: string }[] };

export function Profile({ data }: { data: ProfileData }) {
  return (
    <div className="profile">
      <p className="hint">
        {data.source} / {data.dataset} / {data.snapshot || "flat"}: {data.tables.length} tables
        {data.skipped.length ? `, ${data.skipped.length} files skipped` : ""}
      </p>
      {data.tables.map((t) => (
        <details key={t.name} open={!t.parent} className={t.parent ? "nested" : ""}>
          <summary>
            <b>{t.name}</b> · {t.rows} rows · {t.columns_with_values} columns with values
          </summary>
          <table className="grid">
            <thead><tr><th>Column</th><th>Kind</th><th>Filled</th><th>Distinct</th><th>Detail</th></tr></thead>
            <tbody>
              {t.columns.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>{c.kind}</td>
                  <td>{c.filled}/{t.rows}</td>
                  <td>{c.distinct}</td>
                  <td className="muted">
                    {c.kind === "object" && c.keys ? `keys: ${c.keys.join(", ")}` : ""}
                    {c.kind === "list" && c.item_kind ? `items: ${c.item_kind}` : ""}
                    {c.values ? Object.entries(c.values).map(([v, n]) => `${v} (${n})`).join(", ")
                      : c.kind === "text" && c.max_length ? `up to ${c.max_length} chars` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {t.empty_columns.length > 0 && (
            <p className="muted small">Empty in every row: {t.empty_columns.join(", ")}</p>
          )}
        </details>
      ))}
      {data.skipped.map((s) => <p key={s.file} className="hint error">{s.file}: {s.reason}</p>)}
    </div>
  );
}
