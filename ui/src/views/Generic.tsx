/** Any operation result before it has a renderer of its own: a table for a list of records, key-value otherwise. */
export function Generic({ data }: { data: unknown }) {
  if (data && typeof data === "object" && !Array.isArray(data)) {
    const entries = Object.entries(data as Record<string, unknown>);
    const list = entries.find(([, v]) => Array.isArray(v) && v.length && typeof v[0] === "object");
    if (list && entries.length === 1) return <Records rows={list[1] as Record<string, unknown>[]} />;
    return (
      <table className="grid">
        <tbody>
          {entries.map(([k, v]) => (
            <tr key={k}><th>{k}</th><td>{Array.isArray(v) || typeof v === "object" ? JSON.stringify(v) : String(v)}</td></tr>
          ))}
        </tbody>
      </table>
    );
  }
  if (Array.isArray(data)) return <Records rows={data as Record<string, unknown>[]} />;
  return <pre>{String(data)}</pre>;
}

function Records({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  return (
    <table className="grid">
      <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>{cols.map((c) => <td key={c}>{typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c] ?? "")}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}
