import { useState } from "react";
import { loadRequested, loadDone } from "./Sources";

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

/** Approving is the person's own act, in their session, after looking at this preview. The assistant has no such tool.
 *  The approval carries the trust choice made on the preview: the types this source is to be trusted first for. */
export function Approve({ data, act, firstFor = [] }: { data: { source: string; dataset: string; status: string }; act: Act;
  firstFor?: string[] }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (data.status === "active") return <span className="ok">active mapping for this dataset</span>;
  if (data.status !== "tested") return null;
  const requested = loadRequested(data.source, data.dataset);   // the person ticked this dataset to load: approval loads it
  const approve = async () => {
    setBusy(true);
    setProblem(null);
    const choice = firstFor.length ? `, trusting ${data.source} first for ${firstFor.join(", ")}` : "";
    try {
      if (requested === null) {
        await act("mapping_approve_draft", { source: data.source, dataset: data.dataset, first_for: firstFor },
                  `I approved the ${data.source}/${data.dataset} mapping in the panel${choice}.`);
      } else {
        await act("mapping_approve_draft", { source: data.source, dataset: data.dataset, first_for: firstFor });
        await act("ingest_run_loads", { datasets: [{ source: data.source, dataset: data.dataset, snapshot: requested }] },
                  `I approved the ${data.source}/${data.dataset} mapping in the panel${choice} and loaded it.`);
        loadDone(data.source, data.dataset);
      }
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button type="button" onClick={approve} disabled={busy}>
        {busy ? (requested === null ? "Approving…" : "Approving and loading…") : requested === null ? "Approve this mapping" : "Approve and load"}
      </button>
      {problem && <span className="error"> {problem}</span>}
    </span>
  );
}

/** One row per type the mapping produces: where the source sits once approved. A type another source already gives
 *  offers the choice, as the two resulting orders; the first source for a type is just a line. */
function TrustRows({ data, firstFor, setFirstFor }: { data: PreviewData; firstFor: string[]; setFirstFor: (t: string[]) => void }) {
  const rows = data.trust ?? [];
  if (!rows.length) return null;
  const choosable = data.status === "tested";
  const toggle = (type: string, first: boolean) =>
    setFirstFor(first ? [...firstFor.filter((t) => t !== type), type] : firstFor.filter((t) => t !== type));
  const order = (r: { type: string; sources: string[] }, first: boolean) =>
    (first ? [data.source, ...r.sources.filter((x) => x !== data.source)] : r.sources).join(", then ");
  return (
    <div className="trust-rows">
      <p className="muted small">
        Trust once approved{rows.some((r) => r.sources.length > 1) ? " · a later source fills gaps and never overwrites a more trusted one" : ""}
      </p>
      <table className="grid narrow">
        <tbody>
          {rows.map((r) => {
            const others = r.sources.filter((x) => x !== data.source);
            const first = firstFor.includes(r.type);
            return (
              <tr key={r.type}>
                <th>{r.type}</th>
                <td>
                  {others.length === 0 ? <span className="muted">{data.source}, first source</span>
                    : choosable ? (
                      <select value={first ? "first" : "after"} onChange={(e) => toggle(r.type, e.target.value === "first")}>
                        <option value="after">{order(r, false)}</option>
                        <option value="first">{order(r, true)}</option>
                      </select>
                    ) : order(r, first)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function Preview({ data, act }: { data: PreviewData; act: Act }) {
  const rows = Object.entries(data.rows_in).map(([t, n]) => `${t} ${n}`).join(", ");
  const [firstFor, setFirstFor] = useState<string[]>([]);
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
        <Approve data={data} act={act} firstFor={firstFor} />
      </p>
      <TrustRows data={data} firstFor={firstFor} setFirstFor={setFirstFor} />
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
