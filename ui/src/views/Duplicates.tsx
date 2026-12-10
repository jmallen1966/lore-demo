// Pairs across sources that look like the same thing and nobody has decided; each side opens its entity. The
// decision itself is a reviewer's act on the matches view.
type Twin = { id: string; name: string; kind: string; sources: string[] };
type Duplicate = { type: string; rule: string[]; a: Twin; b: Twin; judgement: string };
export type DuplicatesData = { type: string; duplicates: Duplicate[] };

export function Duplicates({ data, open }: { data: DuplicatesData; open?: (id: string, name: string) => void }) {
  const side = (t: Twin) => (
    <span>
      <span className="card-link" role="button" tabIndex={0} onClick={() => open?.(t.id, t.name)}
            onKeyDown={(e) => e.key === "Enter" && open?.(t.id, t.name)}>{t.name || t.id}</span>
      <span className="muted"> · {t.sources.join(", ")}</span>
    </span>
  );
  return (
    <div className="profile">
      <p className="hint">duplicates · {data.type || "every type"} · {data.duplicates.length}</p>
      {data.duplicates.length === 0 && <p className="hint">Nothing looks like the same thing twice.</p>}
      {data.duplicates.length > 0 && (
        <table className="grid">
          <thead><tr><th>Type</th><th>Paired by</th><th>A</th><th>B</th><th>Judgement</th></tr></thead>
          <tbody>
            {data.duplicates.map((d) => (
              <tr key={d.a.id + d.b.id}>
                <td>{d.a.kind} {d.type.toLowerCase()}</td>
                <td>{d.rule.join(" + ")}</td>
                <td>{side(d.a)}</td>
                <td>{side(d.b)}</td>
                <td className={d.judgement ? "" : "muted"}>{d.judgement || "nobody has judged"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
