import { useState } from "react";

type RejectRow = { table: string; key: string; reason: string; cause: string; values: Record<string, string> };
type ReasonCount = { reason: string; cause: string; count: number };
export type RejectsData = { run_id: string; source: string; dataset: string; reason: string; total: number; reasons: ReasonCount[];
  rows: RejectRow[]; file: string };
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

const PAGE = 2000;    // the read's cap per call

/** The load's rejects as a file: every row of the load, read page by page as the signed-in user and saved as JSON
 *  lines, one per rejected row, the shape the load wrote. */
function Download({ data, load }: { data: RejectsData; load: Load }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setProblem(null);
    try {
      const rows: RejectRow[] = [];
      for (let offset = 0; ; offset += PAGE) {
        const page = (await load("ingest_list_rejects", { source: data.source, dataset: data.dataset, run_id: data.run_id, limit: PAGE, offset })) as RejectsData;
        rows.push(...page.rows);
        if (rows.length >= page.total || page.rows.length === 0) break;
      }
      const blob = new Blob([rows.map((r) => JSON.stringify(r)).join("\n") + (rows.length ? "\n" : "")], { type: "application/x-ndjson" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `rejects-${data.source}-${data.dataset}-${data.run_id}.jsonl`;
      a.click();
      URL.revokeObjectURL(a.href);
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button type="button" className="small quiet" onClick={save} disabled={busy}>{busy ? "Reading…" : "Download rejects.jsonl"}</button>
      {problem && <span className="error"> {problem}</span>}
    </span>
  );
}

/** The cause the loader tagged: what the reason points at. */
const CAUSE: Record<string, string> = { mapping: "the mapping", source: "the source", either: "the mapping or the source: the values decide" };

/** The rows a run rejected, each with the values its reason names, so a person can see whether the mapping or the
 *  source needs a change. */
export function Rejects({ data, load }: { data: RejectsData; load?: Load }) {
  const shown = data.rows.length;
  return (
    <div className="profile rejects">
      <p className="hint">
        run {data.run_id} · {data.source} / {data.dataset} · {data.reason ? <>reason: {data.reason} · </> : null}
        <b>{data.total}</b> rejected row{data.total === 1 ? "" : "s"}{shown < data.total ? `, first ${shown} shown` : ""}
      </p>
      {data.file && (
        <p className="muted small">
          The load's file in the lake: <code>{data.file}</code>{load && <> · <Download data={data} load={load} /></>}
        </p>
      )}
      {data.reasons.length > 0 && (
        <table className="grid">
          <thead><tr><th>Reason</th><th>Rows</th><th>Points at</th></tr></thead>
          <tbody>
            {data.reasons.map((c) => <tr key={c.reason}><td>{c.reason}</td><td>{c.count}</td><td className="muted">{CAUSE[c.cause] ?? c.cause}</td></tr>)}
          </tbody>
        </table>
      )}
      {shown === 0 ? <p className="muted">Nothing was rejected.</p> : (
        <table className="grid">
          <thead><tr><th>Table</th><th>Key</th>{!data.reason && <th>Reason</th>}<th>Cause</th><th>Values</th></tr></thead>
          <tbody>
            {data.rows.map((r, i) => (
              <tr key={i}>
                <td>{r.table}</td>
                <td>{r.key}</td>
                {!data.reason && <td>{r.reason}</td>}
                <td className="muted">{r.cause}</td>
                <td className="muted">{Object.entries(r.values).map(([k, v]) => `${k} = ${v === "" ? "(empty)" : v}`).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
