// One entity as a card: what it is, what it is called, its fields, and its links grouped by relation, each link
// opening the entity at the far end. The ids, status, run and source keys sit in a closed System section at the end.
import { useState } from "react";
import { Decide, DecidePair, MergeNote, Proposal, Verdict } from "./Matches";

type Relationship = { type: string; direction: string; other_id: string; other_type: string; other_name: string;
  other_sources: string[]; sources: string[]; properties: Record<string, unknown> };
export type EntityData = { id: string; type: string; kind: string; name: string; status: string; status_by: string; last_seen_run: string;
  source_keys: string[]; source_names: string[]; fields: Record<string, unknown>; field_sources: Record<string, string>;
  missing: string[]; relationships: Relationship[]; proposals: Proposal[]; not_this: { id: string; name: string }[];
  duplicates: { type: string; rule: string[]; score: number; a: PairSide; b: PairSide }[];
  removed: { type: string; direction: string; other_id: string; other_type: string; other_name: string; sources: string[] }[];
  trust: string[]; conflicts: { field: string; values: { source: string; value: string }[]; current: string }[];
  confirmation: { by: string; at: string; changed: string[]; days: number; aged: boolean } | null };
type PairSide = { id: string; name: string; sources: string[] };
type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;

// each type's label and colour, by type and kind
// the kind colours of the designer's dark theme (2026-12-17): each clears 3:1 on the drawing surface
export const LOOK: Record<string, [string, string]> = {
  LineOfBusiness: ["Line of business", "#d9880f"],
  "Service:business": ["Business service", "#a86ae6"], "Service:offering": ["Offering", "#d66ddc"],
  "Service:technical": ["Technical service", "#3f82ea"],
  "Service:platform": ["Platform", "#18a593"], "Service:infrastructure": ["Infrastructure", "#76a62e"],
  "Service:network": ["Network", "#b5603c"],
  "Service:api": ["API", "#8fbf3a"], Service: ["Service", "#3f82ea"],
  "Contact:team": ["Team", "#6e78e3"], "Contact:person": ["Person", "#e45e9a"], "Contact:rota": ["On-call rota", "#8b95a8"],
  Contact: ["Contact", "#6e78e3"], Role: ["Role", "#9b7df0"],
  "Rule:notify": ["Notify rule", "#e64f4f"], "Rule:limit": ["Limit rule", "#c23b3b"], Rule: ["Rule", "#e64f4f"],
  Agreement: ["Agreement", "#b89c2a"], Signal: ["Signal", "#1fa8c7"], Action: ["Action", "#2fb354"],
};
export const lookOf = (type: string, kind?: string): [string, string] => LOOK[`${type}:${kind}`] || LOOK[type] || [type, "#8b95a8"];

// how a relation reads on the card, from the entity's side
export const REL: Record<string, string> = { BELONGS_TO: "belongs to", DEPENDS_ON: "depends on", OWNED_BY: "owned by",
  HAS: "signals", NOTIFIES_VIA: "notifies via", NOTIFIES: "notifies", GOVERNED_BY: "governed by", ON_ROTA: "on rota",
  EXPOSES: "exposes", HEADED_BY: "headed by", MEASURED_BY: "measured by", FILLED_BY: "filled by", LIMITS: "limits",
  APPROVED_BY: "approved by", ACTS_ON: "acts on", IF: "leads to" };
const SOURCE: Record<string, string> = { servicenow: "ServiceNow", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty",
  slack: "Slack", human: "a person" };
const source = (s: string) => SOURCE[s] || s;

// a list of records reads as one phrase per record: [{level: high, from: 2}] → "high from 2"
const phrase = (o: Record<string, unknown>) => Object.entries(o).map(([k, v]) => (k === "level" ? String(v) : `${k} ${v}`)).join(" ");
const show = (v: unknown): string => {
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map((x) => (x && typeof x === "object" ? phrase(x as Record<string, unknown>) : String(x))).join(" · ");
  return JSON.stringify(v);
};
const words = (k: string) => k.replace(/_/g, " ");

/** A run id as a time to read: 20261209T153005Z → 9 Dec 2026 15:30 UTC. */
function when(run: string): string {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(run);
  if (!m) return run;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(m[3])} ${months[Number(m[2]) - 1]} ${m[1]} ${m[4]}:${m[5]} UTC`;
}

function SplitOff({ data, source, act }: { data: EntityData; source: string; act: Act }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async () => {
    setBusy(true); setError(null);
    try {
      await act("review_delete_match", { entity_id: data.id, source },
                `I split the ${source} record out of ${data.name} in the panel.`);
    } catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  return <span className="action"><button className="quiet" disabled={busy} onClick={go} title="not this: take this source's record out into an entity of its own">split off</button>{error && <span className="error"> {error}</span>}</span>;
}

/** A person's confirmation that the entity is right, and the button that gives or renews it. */
function Confirmed({ data, act, me }: { data: EntityData; act?: Act; me?: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const c = data.confirmation;
  const confirm = async () => {
    if (!act) return;
    setBusy(true); setError(null);
    try { await act("review_approve_entity", { entity_id: data.id }, `I confirmed ${data.name} in the panel.`); }
    catch (e) { setError(String((e as Error).message ?? e)); } finally { setBusy(false); }
  };
  const button = act && <span className="action"><button className="quiet" disabled={busy} onClick={confirm}>Confirm</button>{error && <span className="error"> {error}</span>}</span>;
  const by = c && (c.by === me ? "you" : c.by);
  if (!c) return <div className="card-from">Nobody has confirmed this yet {button}</div>;
  if (c.changed.length === 0 && c.aged) return <div className="card-from warn">Confirmed by {by} {c.days} days ago, longer than the confirmation age: look again {button}</div>;
  if (c.changed.length === 0) return <div className="card-from">Confirmed by {by}, {when(c.at)}</div>;
  return <div className="card-from warn">Changed since {by} confirmed it on {when(c.at)}: {c.changed.map(words).join(", ")} {button}</div>;
}

/** Where another source gives a different value for a field, that value sits on the row as text. The value in use
 *  is what the trust order chose; a person who wants the other asks the assistant to set it. The name's other
 *  values are the Also called pills, so they are not repeated. */
function Others({ data, field }: { data: EntityData; field: string }) {
  const c = (data.conflicts ?? []).find((x) => x.field === field);
  if (!c) return null;
  return (
    <span className="card-others">
      {c.values.filter((v) => v.source !== c.current).map((v) => (
        <span key={v.source} className="muted small">{" · "}{source(v.source)} says {v.value || "(empty)"}</span>
      ))}
    </span>
  );
}

export function Entity({ data, open, act, me, graph }: { data: EntityData; open?: (id: string, name: string) => void; act?: Act; me?: string;
  graph?: (id: string, name: string) => void }) {
  const [label, colour] = lookOf(data.type, data.kind);
  const rank = (x: string) => { const i = (data.trust ?? []).indexOf(x); return i < 0 ? (data.trust ?? []).length : i; };
  const sources = Array.from(new Set(data.source_keys.map((k) => k.split(":")[0]))).sort((a, b) => rank(a) - rank(b));
  const also = data.source_names
    .map((n, i) => ({ name: n, source: data.source_keys[i]?.split(":")[0] ?? "" }))
    .filter((a, i, all) => a.name && a.name !== data.name && all.findIndex((b) => b.name === a.name) === i);
  const description = typeof data.fields.description === "string" ? data.fields.description : "";
  const fields = Object.entries(data.fields).filter(([k]) => k !== "description");

  // links grouped as "<far end's type> · <relation>", with the link's properties in brackets and "(from)" when
  // the entity is the far end
  const groups: Record<string, Relationship[]> = {};
  for (const r of data.relationships) {
    const props = Object.values(r.properties).map(show).filter(Boolean).join(", ");
    const phrase = `${REL[r.type] || r.type.toLowerCase().replace(/_/g, " ")}${props ? ` (${props})` : ""}`;
    const key = `${lookOf(r.other_type)[0]} · ${phrase}${r.direction === "in" ? " (from)" : ""}`;
    (groups[key] = groups[key] || []).push(r);
  }

  return (
    <div className="card">
      <div className="card-identity" style={{ borderLeftColor: colour }}>
        <div className="card-type" style={{ color: colour }}>{label}{data.status !== "active" ? ` · ${data.status}${data.status_by === "human" ? " by a person" : ""}` : ""}</div>
        <div className="card-name">{data.name}</div>
        {description && <div className="card-desc">{description}</div>}
        <div className="card-from">From {sources.map(source).join(", ")} · last seen {when(data.last_seen_run)}
          {graph && <> · <button type="button" className="link" onClick={() => graph(data.id, data.name)}>graph</button></>}</div>
        <Confirmed data={data} act={act} me={me} />
      </div>

      {(also.length > 0 || data.not_this.length > 0) && (
        <div className="card-section">
          <div className="card-label">Also called</div>
          {also.length > 0 && (
            <div className="card-aliases">
              {also.map((a) => <span key={a.name} className="card-alias">{a.name} <span className="card-tag">{source(a.source)}</span></span>)}
            </div>
          )}
          {data.not_this.map((n) => (
            <div key={n.id} className="card-why">Not this: <span className="card-link-inline" role="button" tabIndex={0}
              onClick={() => open?.(n.id, n.name)} onKeyDown={(e) => e.key === "Enter" && open?.(n.id, n.name)}>{n.name || n.id}</span></div>
          ))}
        </div>
      )}

      {act && data.proposals.map((p) => {
        const other = p.a_id === data.id ? { id: p.b_id, name: p.b_name, sources: p.b_sources } : { id: p.a_id, name: p.a_name, sources: p.a_sources };
        return (
          <div key={p.proposal_id} className="card-section card-ask">
            <div className="card-question">Is this the same {p.type.toLowerCase()} as{" "}
              <span className="card-link-inline" role="button" tabIndex={0} onClick={() => open?.(other.id, other.name)}
                onKeyDown={(e) => e.key === "Enter" && open?.(other.id, other.name)}>{other.name}</span>, from{" "}
              {other.sources.map(source).join(" and ")}?</div>
            <Verdict p={p} />
            <Decide p={p} act={act} />
            <MergeNote p={p} />
          </div>
        );
      })}

      {act && (data.duplicates ?? []).map((c) => {
        const other = c.a.id === data.id ? c.b : c.a;
        return (
          <div key={other.id} className="card-section card-ask">
            <div className="card-question">May be the same {c.type.toLowerCase()} as{" "}
              <span className="card-link-inline" role="button" tabIndex={0} onClick={() => open?.(other.id, other.name)}
                onKeyDown={(e) => e.key === "Enter" && open?.(other.id, other.name)}>{other.name}</span>, from{" "}
              {other.sources.map(source).join(" and ")}: {c.rule[0] === "similar" ? `names alike, ${c.score.toFixed(2)}` : `same ${c.rule.map(words).join(" and ")}`}. Nobody has judged it yet.</div>
            <DecidePair a={{ id: data.id, name: data.name }} b={other} act={act} />
          </div>
        );
      })}

      <div className="card-section">
        <div className="card-label">Fields</div>
        {fields.map(([k, v]) => (
          <div key={k} className="card-row">
            <span className="card-key">{words(k)}</span>
            <span className="card-val">{show(v)}<Others data={data} field={k} /></span>
            {sources.length > 1 && data.field_sources[k] && <span className="card-tag">{source(data.field_sources[k])}</span>}
          </div>
        ))}
        {data.missing.length > 0 && <div className="card-missing">No source gives {data.missing.map(words).join(", ")}</div>}
      </div>

      <div className="card-section">
        <div className="card-label">Links</div>
        {data.relationships.length === 0 && <div className="card-missing">none</div>}
        {Object.entries(groups).map(([g, rs]) => (
          <div key={g}>
            <div className="card-slot">{g}</div>
            {rs.map((r) => (
              <div key={r.type + r.direction + r.other_id} className="card-row card-link" role="button" tabIndex={0}
                   onClick={() => open?.(r.other_id, r.other_name)}
                   onKeyDown={(e) => e.key === "Enter" && open?.(r.other_id, r.other_name)}>
                <i className="card-dot" style={{ background: lookOf(r.other_type)[1] }} />
                <span className="card-linkname">{r.other_name || r.other_id}</span>
                <span className="card-tag">{(r.sources.length ? r.sources : r.other_sources).map(source).join(" · ")}</span>
                <span className="card-chev">›</span>
              </div>
            ))}
          </div>
        ))}
        {data.removed.length > 0 && (
          <div>
            <div className="card-slot">removed by a person</div>
            {data.removed.map((r) => (
              <div key={"gone" + r.type + r.direction + r.other_id} className="card-row card-link muted" role="button" tabIndex={0}
                   onClick={() => open?.(r.other_id, r.other_name)}
                   onKeyDown={(e) => e.key === "Enter" && open?.(r.other_id, r.other_name)}>
                <i className="card-dot" style={{ background: lookOf(r.other_type)[1] }} />
                <span className="card-linkname">{REL[r.type] || r.type.toLowerCase().replace(/_/g, " ")}{r.direction === "in" ? " (from)" : ""} · {r.other_name || r.other_id}</span>
                <span className="card-tag">{r.sources.map(source).join(" · ")}</span>
                <span className="card-chev">›</span>
              </div>
            ))}
          </div>
        )}
      </div>

      <details className="card-section card-system">
        <summary className="card-label">System</summary>
        <div className="card-row"><span className="card-key">Lore id</span><span className="card-val mono">{data.id}</span></div>
        <div className="card-row"><span className="card-key">status</span><span className="card-val">{data.status}</span></div>
        <div className="card-row"><span className="card-key">last seen</span><span className="card-val mono">run {data.last_seen_run}</span></div>
        {data.source_keys.map((k, i) => (
          <div key={k} className="card-row">
            <span className="card-key">{i === 0 ? "sources" : ""}</span>
            <span className="card-val mono">{k}{data.source_names[i] ? <span className="muted"> "{data.source_names[i]}"</span> : null}</span>
            {act && sources.length > 1 && <SplitOff data={data} source={k.split(":")[0]} act={act} />}
          </div>
        ))}
      </details>
    </div>
  );
}
