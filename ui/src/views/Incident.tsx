// One incident's records from every source, as tabs: All first, every source's entries merged into one time order
// and tagged by source, so the story reads top to bottom; then one tab per source with its facts and its own
// timeline. The runbook and the post-mortem are documents: their text shows in full and their timeline is the
// page's history. A missing source is a greyed tab that says why. Everything is plain text as the sources gave it.
// The replay is read when the incident opens, so while it is proposed Approve and Reject sit in the canvas header
// beside Clear on every tab, and the Replay tab shows it.
import { useEffect, useState } from "react";
import { ViewRef } from "../api";
import { Replay, ReplayData, ReplayDecision } from "./Replay";

type Fact = { name: string; value: string };
type Entry = { at: string; by: string; text: string };
type Record = { source: string; found: boolean; note: string; key: string; id: string; title: string; status: string;
  started: string; ended: string; people: string[]; facts: Fact[]; entries: Entry[]; entries_total: number };
export type IncidentData = { number: string; missing: string[]; records: Record[] };

const LABEL: { [source: string]: string } = { servicenow: "ServiceNow", itsi: "ITSI", pagerduty: "PagerDuty", slack: "Slack",
  runbook: "Runbook", postmortem: "Post-mortem" };
const KIND: { [source: string]: string } = { servicenow: "ticket", itsi: "episode", pagerduty: "incident", slack: "channel",
  runbook: "page", postmortem: "review" };
const DOCUMENTS = new Set(["runbook", "postmortem"]);

const label = (s: string) => LABEL[s] || s;
const when = (iso: string) => (iso ? iso.replace("T", " ").slice(0, 16) : "");
const clock = (iso: string) => when(iso).slice(11);

/** Every record's entries in one time order; sources write times in their own offsets, so compare as instants. */
function merged(records: Record[]): (Entry & { source: string })[] {
  const all = records.flatMap((r) => r.entries.map((e) => ({ ...e, source: r.source })));
  const instant = (iso: string) => { const t = Date.parse(iso); return Number.isNaN(t) ? 0 : t; };
  return all.sort((a, b) => instant(a.at) - instant(b.at));
}

function Line({ e, source, full }: { e: Entry; source?: string; full?: boolean }) {
  return (
    <div className="incident-entry">
      <span className="muted nowrap">{full ? when(e.at) : clock(e.at)}</span>
      {source && <span className={`incident-tag tag-${source}`}>{label(source)}</span>}
      <span className="incident-by">{e.by}</span> <span className="plain">{e.text}</span>
    </div>
  );
}

function All({ records }: { records: Record[] }) {
  const lines = merged(records.filter((r) => !DOCUMENTS.has(r.source)));   // a page's edit history is not the incident
  const live = records.filter((r) => !DOCUMENTS.has(r.source));
  const shown = live.reduce((n, r) => n + r.entries.length, 0);
  const total = live.reduce((n, r) => n + r.entries_total, 0);
  let day = "";
  return (
    <div>
      <p className="card-why">{total} entries from {live.filter((r) => r.found).length} sources{shown < total ? `, showing ${shown}` : ""}</p>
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
  const doc = DOCUMENTS.has(r.source) ? r.facts.find((f) => f.name === "body") : undefined;
  const long = (f: Fact) => f !== doc && f.value.length > 80;
  const rest = r.facts.filter((f) => f !== doc);
  return (
    <div>
      <div className="incident-head">{r.title}{r.status && <span className="muted"> · {r.status}</span>} <span className="muted">{r.id}</span></div>
      <div className="card-why">
        {when(r.started)}{r.ended && ` → ${when(r.ended)}`}{r.people.length > 0 && ` · ${r.people.join(", ")}`}
      </div>
      {rest.some((f) => !long(f)) && (
        <table className="grid narrow incident-facts">
          <tbody>{rest.filter((f) => !long(f)).map((f) => <tr key={f.name}><th>{f.name}</th><td>{f.value}</td></tr>)}</tbody>
        </table>
      )}
      {rest.filter(long).map((f) => (
        <details key={f.name} className="card-section"><summary className="card-slot">{f.name}</summary><p className="plain">{f.value}</p></details>
      ))}
      {doc && <pre className="incident-doc">{doc.value}</pre>}
      <p className="card-why">{doc ? "history" : "timeline"} · {r.entries_total}{r.entries.length < r.entries_total ? ` · showing ${r.entries.length}` : ""}</p>
      {r.entries.map((e, i) => <Line key={i} e={e} full={!!doc} />)}
    </div>
  );
}

type Load = (operation: string, args: { [name: string]: unknown }) => Promise<unknown>;
type Act = (operation: string, args: { [name: string]: unknown }, said?: string) => Promise<void>;
export type Write = (ask: { number?: string; numbers?: string[]; all?: boolean; rerun?: boolean }, onProgress?: (job: { done: number; total: number }) => void)
  => Promise<{ failed: { number: string; why: string }[] }>;
type ReplayState = { status: "loading" } | { status: "none" } | { status: "writing" } | { status: "error"; message: string }
  | { status: "ready"; data: ReplayData };

/** The incident's replay, read when the incident opens and again after a decision or a write: what a model wrote
 *  from these records, step by step, for a reviewer to decide. None yet means the Replay tab offers to write one
 *  (a single model call, a minute or two). */
function useReplay(number: string, load?: Load, act?: Act, write?: Write) {
  const [state, setState] = useState<ReplayState>({ status: "loading" });
  const fetchReplay = () => {
    if (!load) { setState({ status: "none" }); return; }
    load("incident_get_replay", { number })
      .then((d) => setState({ status: "ready", data: d as ReplayData }))
      .catch((e) => {
        const message = String((e as Error).message ?? e);
        setState(message.includes("No replay") ? { status: "none" } : { status: "error", message });
      });
  };
  useEffect(fetchReplay, [number]);   // eslint-disable-line react-hooks/exhaustive-deps
  const writeIt = write && (async (rerun: boolean) => {
    setState({ status: "writing" });
    try {
      const r = await write({ number, rerun });
      if (r.failed.length) setState({ status: "error", message: r.failed[0].why }); else fetchReplay();
    } catch (e) { setState({ status: "error", message: String((e as Error).message ?? e) }); }
  });
  const decide: Act | undefined = act && (async (op, args, said) => { await act(op, args, said); fetchReplay(); });
  return { state, writeIt, decide };
}

function ReplayTab({ number, replay }: { number: string; replay: ReturnType<typeof useReplay> }) {
  const { state, writeIt, decide } = replay;
  if (state.status === "loading") return <p className="hint">…</p>;
  if (state.status === "writing") return <p className="hint">Writing the replay from the records: one model call, a minute or two…</p>;
  if (state.status === "error") return <p className="hint error">{state.message}</p>;
  if (state.status === "none") return (
    <p className="card-why">No replay has been written for {number} yet.
      {writeIt && <> <button type="button" onClick={() => writeIt(false)}>Write the replay</button></>}</p>
  );
  return <Replay data={state.data} act={decide} again={writeIt ? () => writeIt(true) : undefined} decision={false} />;
}

export function Incident({ data, load, act, write, onView }: { data: IncidentData; load?: Load; act?: Act; write?: Write;
  onView?: (view: ViewRef, said: string) => void }) {
  const [tab, setTab] = useState("all");
  const replay = useReplay(data.number, load, act, write);
  const ticket = data.records.find((r) => r.source === "servicenow");
  const current = data.records.find((r) => r.source === tab);
  return (
    <div className="profile">
      {replay.state.status === "ready" && <ReplayDecision number={data.number} status={replay.state.data.status} act={replay.decide} onView={onView} />}
      <p className="hint">{data.number}{ticket?.title && ` · ${ticket.title}`}</p>
      <div className="tabs" role="tablist">
        <button role="tab" className={`tab${tab === "all" ? " on" : ""}`} aria-selected={tab === "all"} onClick={() => setTab("all")}>All</button>
        <button role="tab" className={`tab${tab === "replay" ? " on" : ""}`} aria-selected={tab === "replay"} onClick={() => setTab("replay")}>Replay</button>
        {data.records.map((r) => (
          <button key={r.source} role="tab" className={`tab${tab === r.source ? " on" : ""}${r.found ? "" : " off"}`}
                  aria-selected={tab === r.source} title={r.found ? r.id : `not found: ${r.note}`} onClick={() => setTab(r.source)}>
            {label(r.source)}{r.found ? <span className="muted"> {r.entries_total}</span> : <span className="muted"> —</span>}
          </button>
        ))}
      </div>
      {tab === "all" ? <All records={data.records} />
        : tab === "replay" ? <ReplayTab number={data.number} replay={replay} />
        : current && <One r={current} />}
    </div>
  );
}
