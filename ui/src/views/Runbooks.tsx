// The runbooks on the graph (2026-12-18, the Graph tab split into Estate and Runbooks): the list of triggers, one per
// problem on a service, and one trigger's procedure as the graph holds it, the signals that fire it, the chain of
// steps with the condition of each path and what confirmed the step before, who acts and on what, and the lessons.
type Named = { id: string; name: string; kind: string };
type SignalRow = Named & { service: string };
type Step = { id: string; name: string; description: string; after: string; when: string; confirms: string; by: Named[]; acts_on: Named[]; lessons: string[] };
export type RunbookData = { trigger_id: string; name: string; problem: string; signals: SignalRow[]; steps: Step[]; lessons: string[];
  replays: string[]; runbooks: { title?: string; url?: string }[] };
type Row = { trigger_id: string; name: string; problem: string; services: string[]; signals: number; steps: number; replays: string[]; lessons: number };
export type RunbooksData = { runbooks: Row[]; total: number };

type Open = (id: string, name: string) => void;

export function Runbooks({ data, pick }: { data: RunbooksData; pick?: (trigger_id: string, name: string) => void }) {
  if (data.runbooks.length === 0) {
    return <div className="profile"><p className="hint">No runbooks yet. A runbook lands when an incident's replay is approved and loaded onto the graph.</p></div>;
  }
  return (
    <div className="profile">
      <p className="hint">{data.total} runbook{data.total === 1 ? "" : "s"} · one per problem on a service, from the replays loaded onto the graph</p>
      <table className="grid">
        <thead><tr><th>Problem</th><th>Services</th><th>Signals</th><th>Steps</th><th>Lessons</th><th>Replays</th></tr></thead>
        <tbody>
          {data.runbooks.map((r) => (
            <tr key={r.trigger_id}>
              <td>{pick ? <button type="button" className="link" onClick={() => pick(r.trigger_id, r.name)}>{r.name}</button> : r.name}
                {r.problem && <div className="muted small">{r.problem.length > 160 ? r.problem.slice(0, 160) + "…" : r.problem}</div>}</td>
              <td>{r.services.join(", ")}</td>
              <td>{r.signals}</td><td>{r.steps}</td><td>{r.lessons}</td>
              <td className="muted small">{r.replays.join(", ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Who({ items, open }: { items: Named[]; open?: Open }) {
  return <>{items.map((n, i) => <span key={n.id}>{i > 0 && ", "}{open ? <button type="button" className="link" onClick={() => open(n.id, n.name)}>{n.name}</button> : n.name}</span>)}</>;
}

export function Runbook({ data, open }: { data: RunbookData; open?: Open }) {
  const names = new Map(data.steps.map((s) => [s.id, s.name]));
  return (
    <div className="profile runbook">
      <h2>{data.name}</h2>
      {data.problem && <p>{data.problem}</p>}
      <p className="muted small">
        {data.signals.length > 0 ? <>Fired by <Who items={data.signals.map((s) => ({ id: s.id, name: s.service ? `${s.name} on ${s.service}` : s.name, kind: s.kind }))} open={open} />.</> : "Nothing on the graph fires it yet."}
        {data.replays.length > 0 && <> From {data.replays.join(", ")}.</>}
      </p>
      {data.lessons.length > 0 && (
        <div className="card-why">{data.lessons.map((l, i) => <div key={i}>{l}</div>)}</div>
      )}
      <table className="grid runbook-steps">
        <thead><tr><th>#</th><th>Step</th><th>When</th><th>By</th><th>Acts on</th></tr></thead>
        <tbody>
          {data.steps.map((s, i) => (
            <tr key={s.id}>
              <td className="muted small nowrap">{i + 1}</td>
              <td>
                <div>{s.name}</div>
                {s.description && <div className="muted small">{s.description}</div>}
                {s.after && s.confirms && <div className="muted small">after {names.get(s.after) ?? s.after}, once: {s.confirms}</div>}
                {s.after && !s.confirms && i > 0 && names.get(s.after) !== data.steps[i - 1].name && <div className="muted small">after {names.get(s.after)}</div>}
                {s.lessons.length > 0 && <div className="card-why">{s.lessons.map((l, j) => <div key={j}>{l}</div>)}</div>}
              </td>
              <td className="muted small">{s.when}</td>
              <td><Who items={s.by} open={open} /></td>
              <td><Who items={s.acts_on} open={open} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.steps.length === 0 && <p className="hint">No steps hang off this trigger yet.</p>}
    </div>
  );
}
