// What people have set in the graph by hand: entities a person retired, fields a person corrected, and
// relationships a person removed. The sources cannot undo any of it; each row opens its entity.
type DecidedEntity = { id: string; type: string; kind: string; name: string; status: string; retired_by_person: boolean;
  fields: Record<string, string> };
type RemovedRelationship = { type: string; from_id: string; from_name: string; to_id: string; to_name: string; sources: string[] };
export type DecisionsData = { retired: number; corrected: number; removed: number; entities: DecidedEntity[];
  relationships: RemovedRelationship[] };

export function Decisions({ data, open }: { data: DecisionsData; open?: (id: string, name: string) => void }) {
  const link = (id: string, name: string) => (
    <span className="card-link" role="button" tabIndex={0} onClick={() => open?.(id, name)}
          onKeyDown={(e) => e.key === "Enter" && open?.(id, name)}>{name || id}</span>
  );
  const nothing = data.entities.length === 0 && data.relationships.length === 0;
  return (
    <div className="profile">
      <p className="hint">decisions · {data.retired} retired · {data.corrected} corrected · {data.removed} removed</p>
      {nothing && <p className="hint">Nobody has changed the graph by hand.</p>}
      {data.entities.map((e) => (
        <div key={e.id} className="work-row">
          <div className="work-main">
            <div className="card-title">{link(e.id, e.name)} <span className="muted">{e.kind} {e.type.toLowerCase()}</span></div>
            {e.retired_by_person && <div className="card-why">retired by a person</div>}
            {Object.entries(e.fields).map(([k, v]) => <div key={k} className="card-why">{k.replace(/_/g, " ")} set to {v}</div>)}
          </div>
        </div>
      ))}
      {data.relationships.map((r) => (
        <div key={r.type + r.from_id + r.to_id} className="work-row">
          <div className="work-main">
            <div className="card-title">{link(r.from_id, r.from_name)} <span className="muted">{r.type.toLowerCase().replace(/_/g, " ")}</span> {link(r.to_id, r.to_name)}</div>
            <div className="card-why">removed by a person{r.sources.length ? ` · still given by ${r.sources.join(", ")}` : ""}</div>
          </div>
        </div>
      ))}
    </div>
  );
}
