type Where = { column: string; equals: string | null; in: string[] | null };
type FieldMap = { target: string; source: string | null; value: string | null; cast: string | null;
  lookup: Record<string, string> | null; split: string | null; only: string | null };
type EntityMap = { table: string; key: string; route: { column: string; values: Record<string, string> } | null;
  target: string | null; where: Where | null; fields: FieldMap[] };
type RelationshipMap = { table: string; type: string | null; type_column: string | null;
  type_lookup: Record<string, string> | null; from: string; to: string; where: Where | null;
  properties: Record<string, string> };
type Mapping = { source: string; dataset: string; schema_version: number; entities: EntityMap[];
  relationships: RelationshipMap[] };
type Gap = { gap: string; table: string; column: string; field: string; value: string; rows: number };
export type DraftData = { source: string; dataset: string; status: string; version: string;
  created_by: string; checked_against: string; problems: string[]; notes: string[]; gaps: Gap[]; open_questions: string[];
  template: boolean; additions: Record<string, unknown>[]; mapping: Mapping };

import { useState } from "react";
import { OnView } from "../Canvas";
import { Approve, OpenQuestions, TrustRows, usePreview } from "./Preview";

const gap = (g: Gap) => g.gap === "route_value" ? `${g.table}: ${g.column} = ${g.value} (${g.rows} rows) has no target`
  : g.gap === "lookup_value" ? `${g.table}: ${g.field}'s lookup does not cover ${g.column} = ${g.value} (${g.rows} rows)`
  : `${g.table}: ${g.field} reads ${g.column}, which this pull lacks`;

const pairs = (m: Record<string, string>) => Object.entries(m).map(([k, v]) => `${k} → ${v}`).join(", ");
const where = (w: Where | null) => w ? `where ${w.column} ${w.equals !== null ? `= ${w.equals}` : `in ${w.in?.join(", ")}`}` : "";

function how(f: FieldMap) {
  if (f.value !== null) return `constant ${f.value}`;
  if (f.cast) return `as ${f.cast}`;
  if (f.split) return `split on "${f.split}"`;
  if (f.lookup) return pairs(f.lookup);
  return "";
}

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

/** The mapping: the rules a person reads, talks over in the chat and approves. The dry run over the pull is read
 *  beside it as evidence, with the trust choice the approval carries; the load is a later step of its own. */
export function MappingDraft({ data, act, load, onView }: { data: DraftData; act?: Act; load?: Load; onView?: OnView }) {
  const added = data.additions?.length ?? 0;
  const m = data.mapping;
  const [firstFor, setFirstFor] = useState<string[]>([]);
  const preview = usePreview(load, data.source, data.dataset, data.problems.length === 0 && data.status !== "draft");
  const openPreview = () => onView?.({ kind: "preview", operation: "mapping_preview_draft", arguments: { source: data.source, dataset: data.dataset } },
                                     `I opened the preview of the ${data.source} ${data.dataset} mapping on the canvas.`);
  return (
    <div className="profile mapping">
      <p className="summary-line">
        <span className="hint">
          {m.source} / {m.dataset} · {data.status}{data.version && ` · version ${data.version}`} · checked against {data.checked_against || "flat"} ·
          {" "}schema v{m.schema_version}{data.template && " · from the shipped template"}
          {added > 0 && ` · ${added} rule${added === 1 ? "" : "s"} added by the mapping model`}
        </span>
        {act && data.version && <Approve data={data} act={act} firstFor={firstFor} />}
      </p>
      {preview && (
        <p className="muted small">
          Dry run over {preview.snapshot || "the flat files"}: <b>{preview.entities}</b> entities, <b>{preview.relationships}</b> relationships,{" "}
          <b className={preview.rejected ? "warn" : ""}>{preview.rejected}</b> rejected
          {onView && <> · <button type="button" className="link" onClick={openPreview}>open the preview</button></>}
        </p>
      )}
      {preview && <TrustRows data={{ source: data.source, trust: preview.trust }} firstFor={firstFor} setFirstFor={setFirstFor} choosable={data.status === "tested"} />}
      <OpenQuestions questions={data.open_questions ?? []} />
      {data.problems.length > 0 ? (
        <div className="problems">
          <b>{data.problems.length} problem{data.problems.length === 1 ? "" : "s"}</b>
          <ul>{data.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
        </div>
      ) : <p className="muted small">No problems found.</p>}
      {(data.gaps ?? []).length > 0 && (
        <details className="notes">
          <summary className="muted small">{data.gaps.length} gap{data.gaps.length === 1 ? "" : "s"} between the mapping and this pull</summary>
          <ul className="muted small">{data.gaps.map((g, i) => <li key={i}>{gap(g)}</li>)}</ul>
        </details>
      )}
      {data.notes.length > 0 && (
        <details className="notes">
          <summary className="muted small">{data.notes.length} note{data.notes.length === 1 ? "" : "s"}: listed but not in this snapshot</summary>
          <ul className="muted small">{data.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </details>
      )}
      {m.entities.map((e, i) => (
        <details key={i}>
          <summary>
            <b>{e.table}</b> → {e.target ?? `by ${e.route?.column}`} · key {e.key} {where(e.where)}
          </summary>
          {e.route && <p className="muted small">{pairs(e.route.values)}</p>}
          <table className="grid">
            <thead><tr><th>Target field</th><th>From</th><th>How</th><th>Only</th></tr></thead>
            <tbody>
              {e.fields.map((f, j) => (
                <tr key={j}>
                  <td>{f.target}</td>
                  <td>{f.source ?? ""}</td>
                  <td className="muted">{how(f)}</td>
                  <td className="muted">{f.only ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
      {m.relationships.length > 0 && (
        <details>
          <summary><b>Relationships</b> · {m.relationships.length}</summary>
          <table className="grid">
            <thead><tr><th>Table</th><th>Type</th><th>From</th><th>To</th><th>Properties</th></tr></thead>
            <tbody>
              {m.relationships.map((r, i) => (
                <tr key={i}>
                  <td>{r.table}</td>
                  <td>{r.type ?? <span>by {r.type_column}: <span className="muted">{pairs(r.type_lookup ?? {})}</span></span>}</td>
                  <td>{r.from}</td>
                  <td>{r.to}</td>
                  <td className="muted">{pairs(r.properties)} {where(r.where)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  );
}
