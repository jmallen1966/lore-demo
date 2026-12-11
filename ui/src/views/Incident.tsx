// One incident's records from every source, as tabs: All first, every source's entries merged into one time order
// and tagged by source, so the story reads top to bottom; then one tab per source with its facts and its own
// timeline. A missing source is a greyed tab that says why. Everything is plain text as the sources gave it.
import { useState } from "react";

type Fact = { name: string; value: string };
type Entry = { at: string; by: string; text: string };
type Record = { source: string; found: boolean; note: string; key: string; id: string; title: string; status: string;
  started: string; ended: string; people: string[]; facts: Fact[]; entries: Entry[]; entries_total: number };
export type IncidentData = { number: string; missing: string[]; records: Record[] };

const LABEL: { [source: string]: string } = { servicenow: "ServiceNow", itsi: "ITSI", pagerduty: "PagerDuty", slack: "Slack" };
const KIND: { [source: string]: string } = { servicenow: "ticket", itsi: "episode", pagerduty: "incident", slack: "channel" };

const label = (s: string) => LABEL[s] || s;
const when = (iso: string) => (iso ? iso.replace("T", " ").slice(0, 16) : "");
const clock = (iso: string) => when(iso).slice(11);

/** Every record's entries in one time order; sources write times in their own offsets, so compare as instants. */
function merged(records: Record[]): (Entry & { source: string })[] {
  const all = records.flatMap((r) => r.entries.map((e) => ({ ...e, source: r.source })));
  const instant = (iso: string) => { const t = Date.parse(iso); return Number.isNaN(t) ? 0 : t; };
  return all.sort((a, b) => instant(a.at) - instant(b.at));
}

function Line({ e, source }: { e: Entry; source?: string }) {
  return (
    <div className="incident-entry">
      <span className="muted nowrap">{clock(e.at)}</span>
      {source && <span className={`incident-tag tag-${source}`}>{label(source)}</span>}
      <span className="incident-by">{e.by}</span> <span className="plain">{e.text}</span>
    </div>
  );
}

function All({ records }: { records: Record[] }) {
  const lines = merged(records);
  const shown = records.reduce((n, r) => n + r.entries.length, 0);
  const total = records.reduce((n, r) => n + r.entries_total, 0);
  let day = "";
  return (
    <div>
      <p className="card-why">{total} entries from {records.filter((r) => r.found).length} sources{shown < total ? `, showing ${shown}` : ""}</p>
      {lines.map((e, i) => {
        const d = when(e.at).slice(0, 10);
        const head = d !== day ? <div key={`d${i}`} className="incident-day">{d}</div> : null;
        day = d;
        return <div key={i}>{head}<Line e={e} source={e.source} /></div>;
      })}
    </div>
  );
}

function One({ r }: { r: Record }) {
  if (!r.found) return <p className="card-why">No {label(r.source)} {KIND[r.source] || "record"} was found: {r.note}.</p>;
  const long = (f: Fact) => f.value.length > 80;
  return (
    <div>
      <div className="incident-head">{r.title}{r.status && <span className="muted"> · {r.status}</span>} <span className="muted">{r.id}</span></div>
      <div className="card-why">
        {when(r.started)}{r.ended && ` → ${when(r.ended)}`}{r.people.length > 0 && ` · ${r.people.join(", ")}`}
      </div>
      {r.facts.some((f) => !long(f)) && (
        <table className="grid narrow incident-facts">
          <tbody>{r.facts.filter((f) => !long(f)).map((f) => <tr key={f.name}><th>{f.name}</th><td>{f.value}</td></tr>)}</tbody>
        </table>
      )}
      {r.facts.filter(long).map((f) => (
        <details key={f.name} className="card-section"><summary className="card-slot">{f.name}</summary><p className="plain">{f.value}</p></details>
      ))}
      <p className="card-why">timeline · {r.entries_total}{r.entries.length < r.entries_total ? ` · showing ${r.entries.length}` : ""}</p>
      {r.entries.map((e, i) => <Line key={i} e={e} />)}
    </div>
  );
}

export function Incident({ data }: { data: IncidentData }) {
  const [tab, setTab] = useState("all");
  const ticket = data.records.find((r) => r.source === "servicenow");
  const current = data.records.find((r) => r.source === tab);
  return (
    <div className="profile">
      <p className="hint">{data.number}{ticket?.title && ` · ${ticket.title}`}</p>
      <div className="tabs" role="tablist">
        <button role="tab" className={`tab${tab === "all" ? " on" : ""}`} aria-selected={tab === "all"} onClick={() => setTab("all")}>All</button>
        {data.records.map((r) => (
          <button key={r.source} role="tab" className={`tab${tab === r.source ? " on" : ""}${r.found ? "" : " off"}`}
                  aria-selected={tab === r.source} title={r.found ? r.id : `not found: ${r.note}`} onClick={() => setTab(r.source)}>
            {label(r.source)}{r.found ? <span className="muted"> {r.entries_total}</span> : <span className="muted"> —</span>}
          </button>
        ))}
      </div>
      {tab === "all" ? <All records={data.records} /> : current && <One r={current} />}
    </div>
  );
}
