// Pairs the schema's match rules find across sources, waiting for the assistant's judgement.
type Side = { id: string; name: string; type: string; kind: string; sources: string[]; fields: Record<string, unknown> };
type Candidate = { type: string; rule: string[]; a: Side; b: Side };
export type CandidatesData = { type: string; candidates: Candidate[] };

const show = (f: Record<string, unknown>) => Object.entries(f).map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(" · ");

export function Candidates({ data }: { data: CandidatesData }) {
  return (
    <div className="profile candidates">
      <p className="hint">candidates · {data.type || "every type"} · {data.candidates.length}</p>
      {data.candidates.length === 0 && <p className="hint">No pairs left to judge.</p>}
      {data.candidates.length > 0 && (
        <table className="grid">
          <thead><tr><th>Type</th><th>Paired by</th><th>A</th><th>B</th></tr></thead>
          <tbody>
            {data.candidates.map((c) => (
              <tr key={c.a.id + c.b.id}>
                <td className="muted">{c.type}</td>
                <td className="muted">{c.rule.join(" + ")}</td>
                <td><b>{c.a.name}</b> <span className="muted small">{c.a.kind} · {c.a.sources.join(", ")}</span><div className="muted small">{show(c.a.fields)}</div></td>
                <td><b>{c.b.name}</b> <span className="muted small">{c.b.kind} · {c.b.sources.join(", ")}</span><div className="muted small">{show(c.b.fields)}</div></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
