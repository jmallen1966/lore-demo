// One incident's records from every source, side by side: the ticket, the episode it was raised from, the page and
// the channel the response ran in. Each is found or missing with why; a found one shows who, when, a few facts and
// its timeline. Everything is plain text as the sources gave it.
type Fact = { name: string; value: string };
type Entry = { at: string; by: string; text: string };
type Record = { source: string; found: boolean; note: string; key: string; id: string; title: string; status: string;
  started: string; ended: string; people: string[]; facts: Fact[]; entries: Entry[]; entries_total: number };
export type IncidentData = { number: string; missing: string[]; records: Record[] };

const LABEL: { [source: string]: string } = { servicenow: "ServiceNow ticket", itsi: "ITSI episode",
  pagerduty: "PagerDuty incident", slack: "Slack channel" };

const when = (iso: string) => (iso ? iso.replace("T", " ").slice(0, 16) : "");

function Card({ r }: { r: Record }) {
  const label = LABEL[r.source] || r.source;
  if (!r.found) {
    return (
      <div className="incident-card missing">
        <div className="card-title muted">{label}</div>
        <div className="card-why">not found: {r.note}</div>
      </div>
    );
  }
  const long = (f: Fact) => f.value.length > 80;
  return (
    <div className="incident-card">
      <div className="card-title">{label} <span className="muted">{r.id}</span></div>
      <div className="incident-head">{r.title}{r.status && <span className="muted"> · {r.status}</span>}</div>
      <div className="card-why">
        {when(r.started)}{r.ended && ` → ${when(r.ended)}`}{r.people.length > 0 && ` · ${r.people.join(", ")}`}
      </div>
      {r.facts.filter((f) => !long(f)).length > 0 && (
        <table className="grid narrow">
          <tbody>
            {r.facts.filter((f) => !long(f)).map((f) => <tr key={f.name}><th>{f.name}</th><td>{f.value}</td></tr>)}
          </tbody>
        </table>
      )}
      {r.facts.filter(long).map((f) => (
        <details key={f.name} className="card-section"><summary className="card-slot">{f.name}</summary><p className="plain">{f.value}</p></details>
      ))}
      <details className="card-section" open>
        <summary className="card-slot">
          timeline · {r.entries_total}{r.entries.length < r.entries_total ? ` · showing ${r.entries.length}` : ""}
        </summary>
        {r.entries.map((e, i) => (
          <div key={i} className="incident-entry">
            <span className="muted nowrap">{when(e.at).slice(11)}</span> <span className="incident-by">{e.by}</span> <span className="plain">{e.text}</span>
          </div>
        ))}
      </details>
    </div>
  );
}

export function Incident({ data }: { data: IncidentData }) {
  const ticket = data.records.find((r) => r.source === "servicenow");
  return (
    <div className="profile">
      <p className="hint">
        {data.number}{ticket?.title && ` · ${ticket.title}`}
        {data.missing.length > 0 && <span className="muted"> · missing {data.missing.map((m) => LABEL[m] || m).join(", ")}</span>}
      </p>
      <div className="incident-grid">{data.records.map((r) => <Card key={r.source} r={r} />)}</div>
    </div>
  );
}
