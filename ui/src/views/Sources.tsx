// The datasets the lake holds, by source, with what Lore has done with each: the template, the mapping's state, the
// loads and the newest load's outcome. The lake's own layout (snapshots, files) is not shown; it is not Lore's.
import { useState } from "react";
import { ViewRef } from "../api";

type LastLoad = { run_id: string; status: string; entities: number; relationships: number; rejected: number; error: string };
type Dataset = { name: string; template: boolean; mapping: string; mapping_version: string; problems: number;
  loads: number; last_load: LastLoad | null; snapshots: string[] };
type Source = { name: string; datasets: Dataset[] };
export type SourcesData = { sources: Source[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

const STATE: Record<string, string> = { draft: "draft", tested: "awaiting approval", active: "active", superseded: "superseded" };

/** "2026-12-08 19:26" from a 20261208T192600Z stamp. */
function when(stamp: string): string {
  return stamp.length >= 13 ? `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6, 8)} ${stamp.slice(9, 11)}:${stamp.slice(11, 13)}` : stamp;
}

function Mapping({ d }: { d: Dataset }) {
  if (d.mapping === "none") return <span className="muted">none</span>;
  const state = STATE[d.mapping] ?? d.mapping;
  const v = `v${when(d.mapping_version)}`;
  return <>{state} <span className="muted">{v}</span>{d.problems > 0 && <> · {d.problems} open</>}</>;
}

function Load({ l }: { l: LastLoad | null }) {
  if (!l) return <span className="muted">–</span>;
  const outcome = l.error ? `failed: ${l.error}` : `${l.entities} entities, ${l.relationships} relationships${l.rejected ? `, ${l.rejected} rejects` : ""}`;
  return <>{when(l.run_id)} <span className="muted">· {outcome}</span></>;
}

/** Loading is the administrator's own act, in their session, once the dataset's mapping is active: the newest snapshot
 *  through the approved mapping, as the assistant would run it when asked. The listing is fetched again when it ends. */
function LoadButton({ source, d, act }: { source: string; d: Dataset; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (d.mapping !== "active") return null;
  const run = async () => {
    setBusy(true); setProblem(null);
    try { await act("ingest_run_load", { source, dataset: d.name }, `I loaded ${source} ${d.name} in the panel.`); }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(false); }
  };
  return (
    <span className="action">
      <button type="button" onClick={run} disabled={busy}>{busy ? "Loading…" : "Load"}</button>
      {problem && <span className="error"> {problem}</span>}
    </span>
  );
}

export function Sources({ data, onView, act }: { data: SourcesData; onView?: (view: ViewRef, said: string) => void; act?: Act }) {
  const rows = data.sources.flatMap((s) => s.datasets.map((d) => ({ source: s.name, d })));
  const mapping = (source: string, d: Dataset) => d.mapping !== "none" && onView?.(
    { kind: "mapping", operation: "mapping_get_draft", arguments: { source, dataset: d.name } },
    `I opened the mapping of ${source} ${d.name} on the canvas.`);
  const load = (source: string, d: Dataset) => d.last_load && onView?.(
    { kind: "run", operation: "ingest_get_load", arguments: { source, dataset: d.name, run_id: d.last_load.run_id } },
    `I opened the last load of ${source} ${d.name} on the canvas.`);
  return (
    <table className="grid sources">
      <thead>
        <tr><th>Source</th><th>Dataset</th><th>Template</th><th>Mapping</th><th>Loads</th><th>Last load</th><th></th></tr>
      </thead>
      <tbody>
        {rows.map(({ source, d }) => (
          <tr key={`${source}/${d.name}`}>
            <td>{source}</td>
            <td>{d.name}</td>
            <td>{d.template ? "ships" : <span className="muted">none</span>}</td>
            <td className={onView && d.mapping !== "none" ? "pick" : undefined} onClick={() => mapping(source, d)}><Mapping d={d} /></td>
            <td>{d.loads || <span className="muted">0</span>}</td>
            <td className={onView && d.last_load ? "pick" : undefined} onClick={() => load(source, d)}><Load l={d.last_load} /></td>
            <td>{act && <LoadButton source={source} d={d} act={act} />}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
