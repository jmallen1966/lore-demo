type FieldDef = { description: string; required: boolean; values: string[] | null; examples?: string[] | null };
type KindDef = { description: string; fields: Record<string, FieldDef> };
type MatchRule = { fields: string[]; description: string };
type EntityType = { description: string; fields: Record<string, FieldDef>; kinds: Record<string, KindDef>;
  match: MatchRule[] };
type Connects = { from_type: string; to: string; from_kind: string | null; to_kind: string | null;
  description: string };
type RelationshipType = { description: string; connects: Connects[]; properties: Record<string, FieldDef> };
export type SchemaData = { version: number; system_fields: Record<string, string>;
  entity_types: Record<string, EntityType>; relationship_types: Record<string, RelationshipType>;
  trust: Record<string, string[]> };

const end = (type: string, kind: string | null) => (kind ? `${type} (${kind})` : type);

function FieldRows({ fields, owner }: { fields: Record<string, FieldDef>; owner: string }) {
  return (
    <>
      {Object.entries(fields).map(([name, f]) => (
        <tr key={name}>
          <td className="muted">{owner}</td>
          <td>{name}</td>
          <td className="muted">{f.required ? "yes" : ""}</td>
          <td>{f.description}{f.values ? <span className="muted"> · one of {f.values.join(", ")}</span> : f.examples ? <span className="muted"> · such as {f.examples.join(", ")}</span> : null}</td>
        </tr>
      ))}
    </>
  );
}

export function Schema({ data }: { data: SchemaData }) {
  const types = Object.entries(data.entity_types);
  const rels = Object.entries(data.relationship_types);
  return (
    <div className="profile schema">
      <p className="hint">
        Standard schema v{data.version} · {types.length} entity types · {rels.length} relationship types
      </p>
      <details>
        <summary><b>System fields</b> · on every node, set by Lore</summary>
        <table className="grid">
          <thead><tr><th>Field</th><th>Meaning</th></tr></thead>
          <tbody>
            {Object.entries(data.system_fields).map(([name, meaning]) => (
              <tr key={name}><td>{name}</td><td>{meaning}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
      {types.map(([name, t]) => (
        <details key={name}>
          <summary><b>{name}</b> · {t.description}</summary>
          <table className="grid">
            <thead><tr><th>Kind</th><th>Field</th><th>Required</th><th>Meaning</th></tr></thead>
            <tbody>
              <FieldRows fields={t.fields} owner="all" />
              {Object.entries(t.kinds).map(([k, kd]) => <FieldRows key={k} fields={kd.fields} owner={k} />)}
            </tbody>
          </table>
          <p className="muted small">
            Matched by: {["source key", ...t.match.map((m) => m.fields.join(" + "))].join(", then ")}
            <br />Trusted sources: {(data.trust?.[name] ?? []).length ? data.trust[name].join(", then ") : "none set, the first source to give a field keeps it"}
          </p>
        </details>
      ))}
      <details>
        <summary><b>Relationships</b> · how things connect</summary>
        <table className="grid">
          <thead><tr><th>Type</th><th>From</th><th>To</th><th>Meaning</th></tr></thead>
          <tbody>
            {rels.flatMap(([name, r]) => [
              ...r.connects.map((c, i) => (
                <tr key={`${name}/${i}`}>
                  <td>{i === 0 ? name : ""}</td>
                  <td>{end(c.from_type, c.from_kind)}</td>
                  <td>{end(c.to, c.to_kind)}</td>
                  <td>{c.description || (i === 0 ? r.description : "")}</td>
                </tr>
              )),
              ...Object.entries(r.properties).map(([pname, f]) => (
                <tr key={`${name}/${pname}`}>
                  <td></td>
                  <td className="muted" colSpan={2}>carries {pname}{f.required ? " (required)" : ""}</td>
                  <td>{f.description}{f.values ? <span className="muted"> · one of {f.values.join(", ")}</span> : f.examples ? <span className="muted"> · such as {f.examples.join(", ")}</span> : null}</td>
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </details>
    </div>
  );
}
