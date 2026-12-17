import { useContext, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { CanvasTools } from "../slot";
import { MappingAsk, MappingJob } from "../api";
import { OnView } from "../Canvas";

export type Map = (ask: MappingAsk, onProgress?: (job: MappingJob) => void) => Promise<MappingJob>;

type EntityCount = { target: string; count: number; sample: Record<string, unknown>[] };
type RelationshipSample = { from_key: string; to_key: string; from_name: string | null; to_name: string | null;
  properties: Record<string, string> };
type RelationshipCount = { type: string; count: number; unresolved_ends: number; sample: RelationshipSample[] };
type RejectCount = { reason: string; count: number; examples: string[] };
export type PreviewData = { source: string; dataset: string; version: string; status: string; snapshot: string;
  rows_in: Record<string, number>; entities: number; relationships: number; rejected: number;
  by_target: EntityCount[]; by_type: RelationshipCount[]; rejects: RejectCount[];
  unmapped: Record<string, string[]>; left_out: Record<string, Record<string, number>>; trust: { type: string; sources: string[] }[];
  open_questions: string[] };

/** The stage of a running mapping job, as a line. */
export const STAGE: Record<string, string> = { starting: "starting", profiling: "profiling the pull", checking: "checking the mapping",
  writing: "the mapping model is writing", fixing: "the mapping model is fixing what the checker found", previewing: "making the preview",
  opening: "the mapping model is reading what it made", done: "done" };

/** What the mapping model could not decide. A person answers in the chat, which talks to the mapping model while the
 *  mapping is on the canvas. */
export function OpenQuestions({ questions }: { questions: string[] }) {
  if (!questions.length) return null;
  return (
    <div className="problems">
      <b>{questions.length} open question{questions.length === 1 ? "" : "s"}</b> <span className="muted small">· the mapping stands without the answers; answer one in the chat</span>
      <ul>{questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
    </div>
  );
}

/** Rows an entity table dropped with nothing to map, by rule: a where, a route value skipped, a blank key or value. */
function LeftOut({ left }: { left: Record<string, Record<string, number>> }) {
  const parts = Object.entries(left ?? {}).map(([t, rules]) => `${t}: ${Object.entries(rules).map(([rule, n]) => `${n} by ${rule}`).join(", ")}`);
  if (!parts.length) return null;
  return <p className="muted small">Left out, nothing to map · {parts.join(" · ")}</p>;
}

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
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

/** Approving is the person's own act, in their session, after looking at this preview, and the load follows it: the
 *  pull the preview was run over is loaded as them, in the same click. The assistant has no such tool. The approval
 *  carries the trust choice made on the preview: the types this source is to be trusted first for. Done, the canvas
 *  moves to the graph's counts and the conversation about the mapping is over. */
function Approve({ data, act, onView, firstFor }: { data: { source: string; dataset: string; status: string; snapshot: string }; act: Act;
  onView?: OnView; firstFor: string[] }) {
  const [busy, setBusy] = useState<"" | "approving" | "loading">("");
  const [problem, setProblem] = useState<string | null>(null);
  const slot = useContext(CanvasTools);
  if (data.status !== "tested") return null;
  const approve = async () => {
    setProblem(null);
    const choice = firstFor.length ? `, trusting ${data.source} first for ${firstFor.join(", ")}` : "";
    try {
      setBusy("approving");
      await act("mapping_approve_draft", { source: data.source, dataset: data.dataset, first_for: firstFor });
      setBusy("loading");
      await act("ingest_run_loads", { datasets: [{ source: data.source, dataset: data.dataset, snapshot: data.snapshot }] });
      onView?.({ kind: "counts", operation: "explore_count_entities", arguments: {} },
               `I approved the ${data.source}/${data.dataset} mapping in the panel${choice} and loaded ${data.snapshot ? `pull ${data.snapshot}` : "it"}.`,
               undefined, true);
    }
    catch (e) { setProblem(String((e as Error).message ?? e)); }
    finally { setBusy(""); }
  };
  // the button sits in the canvas header beside the tabs, above the scrolling preview; a failure reads here, by the counts
  const button = (
    <span className="action">
      <button type="button" onClick={approve} disabled={busy !== ""}>
        {busy === "approving" ? "Approving…" : busy === "loading" ? "Loading…" : "Approve and load"}
      </button>
    </span>
  );
  return (
    <>
      {slot ? createPortal(button, slot) : button}
      {problem && <span className="action"><span className="error">{problem}</span></span>}
    </>
  );
}

/** The preview's summary, as the mapping page shows it: the dry run is the evidence, a click away. */
export type PreviewSummary = { snapshot: string; entities: number; relationships: number; rejected: number };

/** The dry run of a mapping with no problems, read by the mapping page as the signed-in user. */
export function usePreview(load: Load | undefined, source: string, dataset: string, wanted: boolean): PreviewSummary | null {
  const [preview, setPreview] = useState<PreviewSummary | null>(null);
  useEffect(() => {
    if (!load || !wanted) { setPreview(null); return; }
    let cancelled = false;
    load("mapping_preview_draft", { source, dataset }).then((p) => !cancelled && setPreview(p as PreviewSummary), () => !cancelled && setPreview(null));
    return () => { cancelled = true; };
  }, [load, source, dataset, wanted]);
  return preview;
}

/** One row per type the mapping produces: where the source sits once approved. A type another source already gives
 *  offers the choice, as the two resulting orders, where the choice can still be made; the first source for a type
 *  is just a line. */
function TrustRows({ data, firstFor, setFirstFor, choosable }: { data: { source: string; trust: { type: string; sources: string[] }[] };
  firstFor: string[]; setFirstFor: (t: string[]) => void; choosable: boolean }) {
  const rows = data.trust ?? [];
  if (!rows.length) return null;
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

/** The mapping and its preview are a pair: two tabs at the top of both pages, the one on view lit, so the person
 *  moves between the rules and the dry run with a click and never by asking a model. */
export function Pair({ on, source, dataset, onView, approvable }: { on: "mapping" | "preview"; source: string; dataset: string;
  onView?: OnView; approvable?: boolean }) {
  const go = (to: "mapping" | "preview") => to === on ? undefined
    : to === "mapping" ? onView?.({ kind: "mapping", operation: "mapping_get_draft", arguments: { source, dataset } },
                                  `I opened the mapping of ${source} ${dataset} on the canvas.`)
    : onView?.({ kind: "preview", operation: "mapping_preview_draft", arguments: { source, dataset } },
               `I opened the preview of the ${source} ${dataset} mapping on the canvas.`);
  const slot = useContext(CanvasTools);
  if (!onView) return null;
  const row = (
    <div className="pair" role="tablist" aria-label="Mapping or preview">
      <button type="button" role="tab" aria-selected={on === "mapping"} className={on === "mapping" ? "on" : ""} onClick={() => go("mapping")}>Mapping</button>
      <button type="button" role="tab" aria-selected={on === "preview"} className={on === "preview" ? "on" : ""} onClick={() => go("preview")}
              title={approvable ? "The dry run, where the mapping is approved and loaded" : "The dry run over the pull"}>
        Preview{approvable ? " · approve and load" : ""}
      </button>
    </div>
  );
  return slot ? createPortal(row, slot) : row;
}

/** The dry run of the mapping over the pull: what a load would produce, the evidence on which the mapping is
 *  approved, here, with the trust choice; the approval loads the pull. The mapping's rules are the other tab. */
export function Preview({ data, act, onView }: { data: PreviewData; act: Act; onView?: OnView }) {
  const rows = Object.entries(data.rows_in).map(([t, n]) => `${t} ${n}`).join(", ");
  const [firstFor, setFirstFor] = useState<string[]>([]);
  return (
    <div className="profile preview">
      <Pair on="preview" source={data.source} dataset={data.dataset} onView={onView} />
      <OpenQuestions questions={data.open_questions ?? []} />
      <p className="hint">
        {data.source} / {data.dataset} · version {data.version} · {data.status} · snapshot {data.snapshot || "flat"} · rows in: {rows}
      </p>
      <p className="summary-line">
        <span>
          <b>{data.entities}</b> entities · <b>{data.relationships}</b> relationships ·{" "}
          <b className={data.rejected ? "warn" : ""}>{data.rejected}</b> rejected
        </span>
        {data.status === "active" ? <span className="ok">active mapping · loads from the inventory list</span>
          : <Approve data={data} act={act} onView={onView} firstFor={firstFor} />}
      </p>
      <LeftOut left={data.left_out} />
      <TrustRows data={data} firstFor={firstFor} setFirstFor={setFirstFor} choosable={data.status === "tested"} />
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
