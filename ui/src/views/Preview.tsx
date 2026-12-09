import { useState } from "react";

type EntityCount = { target: string; count: number; sample: Record<string, unknown>[] };
type RelationshipSample = { from_key: string; to_key: string; from_name: string | null; to_name: string | null;
  properties: Record<string, string> };
type RelationshipCount = { type: string; count: number; unresolved_ends: number; sample: RelationshipSample[] };
type RejectCount = { reason: string; count: number; examples: string[] };
export type PreviewData = { source: string; dataset: string; version: string; status: string; snapshot: string;
  rows_in: Record<string, number>; entities: number; relationships: number; rejected: number;
  by_target: EntityCount[]; by_type: RelationshipCount[]; rejects: RejectCount[];
  unmapped: Record<string, string[]>; trust: { type: string; sources: string[] }[] };

const show = (v: unknown) => Array.isArray(v) ? v.join(", ") : String(v ?? "");
const end = (key: string, name: string | null) => name ? `${name}` : <span className="muted">{key} (no entity)</span>;

function Samples({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  return (
    <table className="grid">
      <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>
        {rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{show(r[c])}</td>)}</tr>)}
      </tbody>
    </table>
  );
}

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

/** Approving is the person's own act, in their session, after looking at this preview. The assistant has no such tool. */
export function Approve({ data, act }: { data: { source: string; dataset: string; status: string }; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (data.status === "active") return <span className="ok">active mapping for this dataset</span>;
  if (data.status !== "tested") return null;
  const approve = async () => {
    setBusy(true);
    setProblem(null);
    try {
      await act("mapping_approve_draft", { source: data.source, dataset: data.dataset },
                `I approved the ${data.source}/${data.dataset} mapping in the panel.`);
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button type="button" onClick={approve} disabled={busy}>{busy ? "Approving…" : "Approve this mapping"}</button>
      {problem && <span className="error"> {problem}</span>}
    </span>
  );
}

export function Preview({ data, act }: { data: PreviewData; act: Act }) {
  const rows = Object.entries(data.rows_in).map(([t, n]) => `${t} ${n}`).join(", ");
  return (
    <div className="profile preview">
      <p className="hint">
        {data.source} / {data.dataset} · version {data.version} · {data.status} · snapshot {data.snapshot || "flat"} · rows in: {rows}
      </p>
      <p className="summary-line">
        <span>
          <b>{data.entities}</b> entities · <b>{data.relationships}</b> relationships ·{" "}
          <b className={data.rejected ? "warn" : ""}>{data.rejected}</b> rejected
        </span>
        <Approve data={data} act={act} />
      </p>
      {(data.trust ?? []).length > 0 && (
        <p className="muted small">
          Trust once approved: {data.trust.map((r) => `${r.type}: ${r.sources.join(", then ")}`).join(" · ")}
          {data.trust.some((r) => r.sources.length > 1) ? " · a later source fills gaps and never overwrites an earlier one; reorder with the trust tool" : ""}
        </p>
      )}
      {data.by_target.map((t) => (
        <details key={t.target}>
          <summary><b>{t.target}</b> · {t.count}</summary>
          <Samples rows={t.sample} />
        </details>
      ))}
      {data.by_type.map((r) => (
        <details key={r.type}>
          <summary>
            <b>{r.type}</b> · {r.count}
            {r.unresolved_ends > 0 && <span className="warn"> · {r.unresolved_ends} end{r.unresolved_ends === 1 ? "" : "s"} match no entity</span>}
          </summary>
          <table className="grid">
            <thead><tr><th>From</th><th>To</th><th>Properties</th></tr></thead>
            <tbody>
              {r.sample.map((s, i) => (
                <tr key={i}>
                  <td>{end(s.from_key, s.from_name)}</td>
                  <td>{end(s.to_key, s.to_name)}</td>
                  <td className="muted">{Object.entries(s.properties).map(([k, v]) => `${k} → ${v}`).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
      {data.rejects.length > 0 && (
        <details open>
          <summary><b className="warn">Rejected</b> · {data.rejected}</summary>
          <table className="grid">
            <thead><tr><th>Reason</th><th>Rows</th><th>Examples</th></tr></thead>
            <tbody>
              {data.rejects.map((j) => (
                <tr key={j.reason}><td>{j.reason}</td><td>{j.count}</td><td className="muted">{j.examples.join(", ")}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {Object.keys(data.unmapped).length > 0 && (
        <details>
          <summary><b>Unmapped columns</b> · {Object.values(data.unmapped).reduce((n, c) => n + c.length, 0)}</summary>
          <table className="grid">
            <tbody>
              {Object.entries(data.unmapped).map(([t, cols]) => (
                <tr key={t}><th>{t}</th><td className="muted">{cols.join(", ")}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  );
}
