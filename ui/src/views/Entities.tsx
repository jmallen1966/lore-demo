// Search results as collapsed cards, one per entity, each opening into the full card in place; under them, the
// pairs that look alike across sources: proposed ones with the person's decision, unjudged ones named as such.
import { useState } from "react";
import { Entity, EntityData } from "./Entity";
import { Decide, Proposal } from "./Matches";

type Hit = { id: string; type: string; kind: string; name: string; status: string;
  source_keys: string[]; source_names: string[]; links: number };
type Pair = { a_id: string; b_id: string; rule: string[] };
export type EntitiesData = { query: string; total: number; entities: Hit[]; proposals: Proposal[]; pairs: Pair[] };

type Act = (operation: string, args: Record<string, unknown>, said?: string) => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

const SOURCE: Record<string, string> = { servicenow: "ServiceNow", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty", slack: "Slack" };
const source = (s: string) => SOURCE[s] || s;
const sourcesOf = (h: Hit) => Array.from(new Set(h.source_keys.map((k) => k.split(":")[0]))).map(source).join(", ");

function Folded({ hit, act, open, load }: { hit: Hit; act: Act; open: (id: string, name: string) => void; load?: Load }) {
  const [card, setCard] = useState<EntityData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toggle = async (e: React.SyntheticEvent<HTMLDetailsElement>) => {
    if (!(e.currentTarget as HTMLDetailsElement).open || card || !load) return;
    try { setCard((await load("explore_get_entity", { entity_id: hit.id })) as EntityData); }
    catch (x) { setError(String((x as Error).message ?? x)); }
  };
  return (
    <details className="fold" onToggle={toggle}>
      <summary className="fold-line">
        <b>{hit.name}</b>
        <span className="muted"> · {hit.type}{hit.kind ? ` · ${hit.kind}` : ""} · {sourcesOf(hit)} · {hit.links} link{hit.links === 1 ? "" : "s"}
          {hit.status !== "active" ? ` · ${hit.status}` : ""}</span>
      </summary>
      {error && <p className="hint error">{error}</p>}
      {!card && !error && <p className="hint">…</p>}
      {card && <Entity data={card} act={act} open={open} />}
    </details>
  );
}

export function Entities({ data, act, open, load }: { data: EntitiesData; act: Act; open: (id: string, name: string) => void; load?: Load }) {
  const byId = Object.fromEntries(data.entities.map((h) => [h.id, h]));
  const name = (id: string) => byId[id]?.name ?? id;
  return (
    <div className="profile entities">
      <p className="hint">entities · "{data.query}" · {data.entities.length} of {data.total}</p>
      {data.total === 0 && <p className="hint">Nothing in the graph matches.</p>}
      {data.entities.map((h) => <Folded key={h.id} hit={h} act={act} open={open} load={load} />)}
      {data.proposals.map((p) => (
        <div key={p.proposal_id} className="card-section card-ask">
          <div className="card-label warn">Needs you · are {name(p.a_id)} <span className="card-tag">{p.a_sources.map(source).join(", ")}</span> and{" "}
            {name(p.b_id)} <span className="card-tag">{p.b_sources.map(source).join(", ")}</span> one thing?</div>
          <div className="card-why">{p.judged_by} says {p.judgement}: {p.reason}</div>
          <Decide p={p} act={act} />
        </div>
      ))}
      {data.pairs.map((q) => (
        <div key={q.a_id + q.b_id} className="card-section">
          <div className="card-label">May be one thing</div>
          <div className="card-why">{name(q.a_id)} and {name(q.b_id)} share {q.rule.join(" and ")} across sources; the assistant has not judged them yet.</div>
        </div>
      ))}
    </div>
  );
}
