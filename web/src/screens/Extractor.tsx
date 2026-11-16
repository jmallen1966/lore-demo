import { Fragment, useEffect, useState } from "react";
import { get, hhmmss, post, when } from "../api";
import { ErrorNote, useData } from "../components";

type Ev = { incident: string; source: string; quote: string; at: string };
type Attach = { step: number | null; new_step: string | null };
type Check = { action: string; target: string; when: string | null } | null;
type Rule = {
  id: string; status: string; rule: string; when_applies: string; when_not: string; why: string | null; kind: string;
  draft_check: Check; attaches_to: Attach[]; bar: string; bar_detail: string; evidence: Ev[]; incidents: string[];
  history: { incident: string; change: string; note: string }[];
};
type Obs = { id: string; text: string; why_not_a_rule: string; evidence: Ev[]; incidents: string[]; promoted_to?: string };
type Summary = { new_rules: string[]; updated: string[]; promoted: string[]; contradicted: string[]; observations: string[];
  noise: number; dropped_evidence: number };
type IncRow = { id: string; title: string; date: string; status: "done" | "next" | "pending"; summary: Summary | null;
  seconds: number | null; from_cache: boolean | null };
type Job = { running: boolean; incident: string | null; started_at: string | null; live: boolean | null; error: string | null; finished: string | null };
type State = { incidents: IncRow[]; next: string | null; rules: Rule[]; observations: Obs[]; noise: { count: number; examples: string[] };
  dropped_evidence: number; updated_at: string | null; model: string; effort: string; job: Job;
  usage: { calls: number; cap: number; reached: boolean } };
type Entry = { at: string; source: string; who: string | null; text: string; cited: boolean };
type Sources = {
  meta: { id: string; title: string; start: string; end: string; service: string };
  alert: { at: string; title: string; details: string }; runbook: string; catalog: unknown;
  phases: { type: string; decided_at: string; action: string; target: string; review: string | null; entries: Entry[] }[];
  after: Entry[]; given_rules_so_far: string; runbook_cited: boolean; prompt: string | null; files: string[];
  store: string; system_prompt: string;
};
type Change = { id: string; change: string; note: string; fields: Record<string, [unknown, unknown]>; evidence_added: number; from?: string };
type Step = {
  incident: string; n: number; of: number; model: string; effort: string; started_at: string; seconds: number;
  model_calls: number; from_cache: boolean; given_rules_so_far: string;
  summary: Summary & { changes: Change[]; rejected: { rule: string; reason: string }[];
    dropped_quotes: { for: string; source: string; quote: string }[]; noise_examples: string[] };
  after: (Rule | Obs)[];
};
type Storage = { folder: string; absolute: string; files: { path: string; bytes: number; modified: string }[];
  cached_replies: number; cache_folder: string; records_from: string };

const TABS = ["What it read", "What it wrote", "The rule set", "Where it is stored"];
const FIELD_LABEL: Record<string, string> = { rule: "Rule", when_applies: "When it applies", when_not: "When it doesn't",
  why: "Why", kind: "Kind", draft_check: "Check", attaches_to: "Attaches to", bar: "Bar passed", bar_detail: "Bar detail" };

function steps(a: Attach[]) {
  if (!a || a.length === 0) return "every incident";
  return a.map((x) => (x.step ? `runbook step ${x.step}` : `new step: ${x.new_step}`)).join("; ");
}
function checkText(c: Check) {
  return c ? `block ${c.action} on ${c.target}${c.when ? `, ${c.when}` : ""}` : "";
}
function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "(empty)";
  if (typeof v === "string") return v;
  if (Array.isArray(v) && v.length && typeof v[0] === "object" && v[0] && "step" in (v[0] as object)) return steps(v as Attach[]);
  if (typeof v === "object" && v && "action" in (v as object)) return checkText(v as Check);
  return JSON.stringify(v);
}

export default function Extractor() {
  const st = useData<State>("/api/extract/state");
  const [sel, setSel] = useState<string | null>(null);
  const [tab, setTab] = useState(0);
  const [err, setErr] = useState<unknown>(null);
  const [now, setNow] = useState(Date.now());
  const job = st.data?.job;

  // While the extractor runs, poll and tick the clock; when it finishes, show what it wrote.
  useEffect(() => {
    if (!job?.running) return;
    const t = setInterval(() => { setNow(Date.now()); st.reload(); }, 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.running]);
  const [wasRunning, setWasRunning] = useState<string | null>(null);
  useEffect(() => {
    if (job?.running && job.incident) setWasRunning(job.incident);
    if (!job?.running && wasRunning) { setSel(wasRunning); setTab(1); setWasRunning(null); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.running]);

  const incs = st.data?.incidents || [];
  const lastDone = [...incs].reverse().find((i) => i.status === "done")?.id;
  const current = sel || lastDone || st.data?.next || "INC-001";
  const row = incs.find((i) => i.id === current);

  const run = async (live: boolean) => {
    setErr(null);
    try { await post("/api/extract/next", { live }); setSel(st.data?.next || null); setTab(0); st.reload(); }
    catch (e) { setErr(e); }
  };
  const startOver = async () => {
    if (!confirm("Start the rule set over? The rules built so far are cleared. Cached model replies are kept, so replaying from the cache stays free.")) return;
    setErr(null);
    try { await post("/api/extract/reset"); setSel(null); setTab(0); st.reload(); } catch (e) { setErr(e); }
  };
  const elapsed = job?.running && job.started_at ? Math.max(0, Math.round((now - new Date(job.started_at).getTime()) / 1000)) : 0;

  return (
    <>
      <h1>Extractor</h1>
      <p className="lede">
        The first rule-building agent. It replays the team's past incidents one at a time, in date order, the way the team lived
        them, and reads each in full: the runbook, the chat, the timeline, the telemetry and the decision the team took at each step.
        From that it writes small rules with quoted evidence, and builds on them incident by incident. Every rule stays
        <strong> proposed</strong> until a person approves it.
      </p>
      <div className="controls">
        <button className="btn primary" disabled={!st.data?.next || job?.running || st.data?.usage.reached} onClick={() => run(true)}>
          {st.data?.next ? `Run ${st.data.next} live` : "All 12 incidents replayed"}
        </button>
        <button className="btn" disabled={!st.data?.next || job?.running} onClick={() => run(false)}
          title="Use the stored reply for exactly this input, if there is one: instant and free">
          Run {st.data?.next || "next"} from the cache
        </button>
        <button className="btn" disabled={job?.running} onClick={startOver}>Start over</button>
        <span className="tag accent">{st.data?.model} · effort {st.data?.effort}</span>
        <span className="muted">{st.data ? `${st.data.rules.length} rules, ${st.data.observations.filter((o) => !o.promoted_to).length} observations so far` : ""}</span>
      </div>
      {job?.running && (
        <div className="notice">
          <strong>Replaying {job.incident}{job.live ? " live" : " from the cache"}…</strong> {elapsed}s.
          {job.live && " Opus at high effort usually takes two to three minutes per incident."}
          <div className="progress"><div style={{ width: `${Math.min(100, (elapsed / 180) * 100)}%` }} /></div>
        </div>
      )}
      {job?.error && <div className="notice error">The last run stopped: {job.error}</div>}
      <ErrorNote error={st.error || err} />

      <div className="stepper">
        {incs.map((i, n) => (
          <button key={i.id} className={`stepchip ${i.status} ${i.id === current ? "sel" : ""} ${job?.running && job.incident === i.id ? "running" : ""}`}
            onClick={() => { setSel(i.id); if (i.status !== "done") setTab(0); }}>
            <span className="n">{n + 1}</span>{i.id}
            <span className="d">{i.date.slice(5)}</span>
            <span className="s">{i.status === "done" ? (i.summary ? `+${i.summary.new_rules.length + i.summary.promoted.length} rules, ${i.summary.updated.length} updated` : "done") : i.status === "next" ? "next" : ""}</span>
          </button>
        ))}
      </div>

      {row && (
        <>
          <h2 style={{ marginTop: 14 }}>{row.id} · {row.title}</h2>
          <div className="tabs">
            {TABS.map((t, n) => (
              <button key={t} className={tab === n ? "on" : ""} onClick={() => setTab(n)}
                disabled={n === 1 && row.status !== "done"}>{n + 1}. {t}</button>
            ))}
          </div>
          {tab === 0 && <ReadTab id={row.id} done={row.status === "done"} />}
          {tab === 1 && row.status === "done" && <WroteTab id={row.id} />}
          {tab === 2 && st.data && <RuleSetTab rules={st.data.rules} observations={st.data.observations} highlight={row.id} />}
          {tab === 3 && <StorageTab />}
        </>
      )}
    </>
  );
}

function ReadTab({ id, done }: { id: string; done: boolean }) {
  const { data, error } = useData<Sources>(`/api/extract/sources/${id}`, [done]);
  const [openRunbook, setOpenRunbook] = useState(false);
  const [openCatalog, setOpenCatalog] = useState(false);
  const [openPrompt, setOpenPrompt] = useState(false);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <div className="muted">Loading…</div>;
  const cited = [...data.phases.flatMap((p) => p.entries), ...data.after].filter((e) => e.cited).length;
  const counts = (src: string) => [...data.phases.flatMap((p) => p.entries), ...data.after].filter((e) => e.source === src).length;
  return (
    <div className="readtab">
      <div className="srcbar">
        <div><strong>Read from</strong> the {data.store === "s3" ? "RustFS lake" : "local record store"}: {data.files.map((f) => <code key={f} className="file">{f}</code>)}</div>
        <div className="muted" style={{ marginTop: 4 }}>
          {counts("chat")} chat messages · {counts("timeline")} timeline entries · {counts("telemetry")} telemetry readings ·
          the runbook · the service catalog · {data.phases.length} team decisions{data.phases.some((p) => p.review) ? " · incident review notes" : ""}.
          {done ? <> <span className="citedmark">Highlighted</span>: the {cited} entries it quoted as evidence.</> : " Not replayed yet."}
        </div>
      </div>
      <details className="block"><summary><strong>What it was given about rules already built</strong> (from the incidents before this one)</summary>
        <pre>{data.given_rules_so_far}</pre></details>
      <div className="block">
        <button className="link" onClick={() => setOpenRunbook(!openRunbook)}>{openRunbook ? "▾" : "▸"} The runbook the team had (v7)</button>
        {data.runbook_cited && <span className="citedmark" style={{ marginLeft: 8 }}>quoted</span>}
        {openRunbook && <pre>{data.runbook}</pre>}
      </div>
      <div className="block">
        <button className="link" onClick={() => setOpenCatalog(!openCatalog)}>{openCatalog ? "▾" : "▸"} The service catalog as it stood</button>
        {openCatalog && <pre>{JSON.stringify(data.catalog, null, 1)}</pre>}
      </div>
      <div className="block"><strong>Alert</strong> {hhmmss(data.alert.at)} · {data.alert.title}. {data.alert.details}</div>
      {data.phases.map((p) => (
        <div key={p.type} className="phase">
          <div className="phasehead"><span className="dot" /> {p.type.toUpperCase()} <span className="muted">· everything up to the team's decision at {hhmmss(p.decided_at)}</span></div>
          {p.entries.map((e, n) => <EntryRow key={n} e={e} />)}
          <div className="teamdec">Team decision at {hhmmss(p.decided_at)}: <code>{p.action}{p.target ? ` ${p.target}` : ""}</code></div>
          {p.review && <div className="teamdec review">Incident review note: {p.review}</div>}
        </div>
      ))}
      <div className="phase">
        <div className="phasehead"><span className="dot" /> AFTER THE LAST DECISION <span className="muted">· resolution</span></div>
        {data.after.map((e, n) => <EntryRow key={n} e={e} />)}
      </div>
      <div className="block">
        <button className="link" onClick={() => setOpenPrompt(!openPrompt)}>{openPrompt ? "▾" : "▸"} The extractor's instructions{data.prompt ? " and the exact input it will get" : ""}</button>
        {openPrompt && <><h4>Instructions (system prompt)</h4><pre>{data.system_prompt}</pre>
          {data.prompt && <><h4>Input for {id}</h4><pre>{data.prompt}</pre></>}</>}
      </div>
    </div>
  );
}

function EntryRow({ e }: { e: Entry }) {
  return (
    <div className={`entry ${e.cited ? "cited" : ""}`}>
      <span className="t">{hhmmss(e.at)}</span>
      <span className={`srctag ${e.source}`}>{e.source}</span>
      {e.who && <span className="who">{e.who}</span>}
      <span>{e.text}</span>
    </div>
  );
}

function WroteTab({ id }: { id: string }) {
  const { data, error } = useData<Step>(`/api/extract/step/${id}`);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <div className="muted">Loading…</div>;
  const s = data.summary;
  const after = Object.fromEntries(data.after.map((x) => [x.id, x]));
  return (
    <div>
      <div className="srcbar">
        Incident {data.n} of {data.of}. {data.from_cache ? "Replayed from the cache" : `Live: ${data.model}, effort ${data.effort}, ${data.seconds}s, ${data.model_calls} model call`}
        {" "}({when(data.started_at)}). <strong>{s.new_rules.length}</strong> new rule(s), <strong>{s.promoted.length}</strong> promoted from
        observations, <strong>{s.updated.length}</strong> updated, <strong>{s.contradicted.length}</strong> contradicted,
        <strong> {s.observations.length}</strong> observation(s), <strong>{s.noise}</strong> things dismissed as noise,
        <strong> {s.dropped_evidence}</strong> quote(s) dropped for not being word for word.
      </div>
      {s.changes.map((c, n) => {
        const item = after[c.id];
        return (
          <div key={n} className={`change ${c.change.replace(/\s/g, "_")}`}>
            <div className="chead"><span className="tag">{c.id}</span> <span className="chtype">{c.change}{c.from ? ` from ${c.from}` : ""}</span>
              {c.evidence_added > 0 && <span className="muted"> · {c.evidence_added} new quote(s)</span>}</div>
            {item && "rule" in item ? <RuleBody r={item as Rule} incident={id} /> : item ? <ObsBody o={item as Obs} incident={id} /> : null}
            {Object.keys(c.fields).length > 0 && (
              <div className="diff">{Object.entries(c.fields).map(([f, [b, a]]) => (
                <div key={f}><strong>{FIELD_LABEL[f] || f}</strong>: <span className="before">{show(b)}</span> → <span className="afterv">{show(a)}</span></div>
              ))}</div>
            )}
            {c.note && <div className="muted" style={{ marginTop: 4 }}>Extractor's note: {c.note}</div>}
          </div>
        );
      })}
      {(s.rejected.length > 0 || s.dropped_quotes.length > 0) && (
        <div className="block"><h4>Thrown out by code</h4>
          {s.rejected.map((r, n) => <div key={n}>Rejected: {r.rule} <span className="muted">({r.reason})</span></div>)}
          {s.dropped_quotes.map((d, n) => <div key={n}>Quote dropped ({d.source}, for {d.for}): <span className="before">“{d.quote}”</span> <span className="muted">not word for word in the record</span></div>)}
        </div>
      )}
      <div className="block"><h4>Dismissed as noise ({s.noise})</h4>{s.noise_examples.map((x, n) => <div key={n} className="muted">· {x}</div>)}</div>
    </div>
  );
}

function RuleBody({ r, incident }: { r: Rule; incident?: string }) {
  return (
    <div className="rulebody">
      <div className="rtext">{r.rule}</div>
      <table className="kv"><tbody>
        <tr><th>Kind</th><td>{r.kind === "guardrail" ? "Guardrail" : "Guidance"}{r.draft_check && <> · draft check: <code>{checkText(r.draft_check)}</code></>}</td></tr>
        <tr><th>When it applies</th><td>{r.when_applies}</td></tr>
        <tr><th>When it doesn't</th><td>{r.when_not}</td></tr>
        <tr><th>Why</th><td>{r.why || <span className="muted">none given in the record</span>}</td></tr>
        <tr><th>Attaches to</th><td>{steps(r.attaches_to)}</td></tr>
        <tr><th>Bar passed</th><td>{r.bar.replace(/_/g, " ")}: {r.bar_detail}</td></tr>
        <tr><th>Seen in</th><td>{r.incidents.join(", ")}</td></tr>
      </tbody></table>
      <Evidence ev={r.evidence} incident={incident} />
    </div>
  );
}

function ObsBody({ o, incident }: { o: Obs; incident?: string }) {
  return (
    <div className="rulebody">
      <div>{o.text}</div>
      <div className="muted">Not a rule yet: {o.why_not_a_rule}{o.promoted_to ? ` Promoted to ${o.promoted_to}.` : ""}</div>
      <Evidence ev={o.evidence} incident={incident} />
    </div>
  );
}

function Evidence({ ev, incident }: { ev: Ev[]; incident?: string }) {
  return (
    <div className="evlist">{ev.map((e, n) => (
      <div key={n} className={`evq ${incident && e.incident === incident ? "new" : ""}`}>
        <span className="muted">{e.incident} {e.at} {e.source}</span> “{e.quote}”
      </div>
    ))}</div>
  );
}

function RuleSetTab({ rules, observations, highlight }: { rules: Rule[]; observations: Obs[]; highlight: string }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div>
      <p className="lede">The whole proposed rule set as it stands now: {rules.length} rules and {observations.filter((o) => !o.promoted_to).length} open observations.
        Rules touched by {highlight} are marked. Click a rule for its fields, evidence and history.</p>
      <table>
        <thead><tr><th>Id</th><th>Rule</th><th>Kind</th><th>Attaches to</th><th>Seen in</th><th>Evidence</th></tr></thead>
        <tbody>
          {rules.map((r) => (
            <Fragment key={r.id}>
              <tr className={`clickable ${r.history.some((h) => h.incident === highlight) ? "touched" : ""}`} onClick={() => setOpen(open === r.id ? null : r.id)}>
                <td><span className="tag">{r.id}</span></td><td>{r.rule}</td>
                <td>{r.kind === "guardrail" ? <span className="tag accent">Guardrail</span> : "Guidance"}</td>
                <td>{steps(r.attaches_to)}</td><td>{r.incidents.join(", ")}</td><td className="num">{r.evidence.length}</td>
              </tr>
              {open === r.id && (
                <tr><td colSpan={6}>
                  <RuleBody r={r} />
                  <div className="muted">History: {r.history.map((h) => `${h.incident} ${h.change}`).join(" → ")}</div>
                </td></tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      <h3 style={{ marginTop: 18 }}>Observations (not yet rules)</h3>
      {observations.map((o) => (
        <div key={o.id} className={`obsrow ${o.promoted_to ? "promoted" : ""}`}><span className="tag">{o.id}</span> {o.text}
          <span className="muted"> ({o.incidents.join(", ")}){o.promoted_to ? ` → promoted to ${o.promoted_to}` : ""}</span></div>
      ))}
    </div>
  );
}

function StorageTab() {
  const { data, error } = useData<Storage>("/api/extract/storage");
  const [view, setView] = useState<{ path: string; json: unknown } | null>(null);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <div className="muted">Loading…</div>;
  const open = async (path: string) => setView(await get(`/api/extract/file?path=${encodeURIComponent(path)}`));
  return (
    <div>
      <div className="block">
        <p style={{ marginTop: 0 }}><strong>Where the rules are stored.</strong> As JSON files on the VM, in <code>{data.absolute}</code> (inside the
          repository at <code>{data.folder}</code>, not committed to git). The incidents themselves are read from the {data.records_from}.</p>
        <ul>
          <li><code>rules.json</code>: the rule set as it stands: every rule and observation with its fields, evidence and history, plus the
            log of each incident's changes. This is the one file the next stages (the curator, the runbook writer) will read.</li>
          <li><code>steps/&lt;incident&gt;.json</code>: one replay: what the extractor was told about rules so far, its full reply, what code
            applied or threw out, the time taken and whether it came from the cache.</li>
          <li><code>snapshots/&lt;incident&gt;.json</code>: the whole rule set right after that incident, so you can see how it grew.</li>
          <li>Model replies are also cached in <code>{data.cache_folder}</code> ({data.cached_replies} replies), keyed by a hash of the exact input,
            so replaying from the cache is free and gives the same result.</li>
        </ul>
        <p className="muted" style={{ marginBottom: 0 }}>Every rule here is <strong>proposed</strong>. None is in force: nothing reads these files to brief or block an agent until a person
          approves the rule set (a later increment).</p>
      </div>
      <table>
        <thead><tr><th>File</th><th className="num">Size</th><th>Modified</th><th></th></tr></thead>
        <tbody>{data.files.map((f) => (
          <tr key={f.path}><td><code>{f.path}</code></td><td className="num">{(f.bytes / 1024).toFixed(1)} KB</td><td>{when(f.modified)}</td>
            <td><button className="btn small" onClick={() => open(f.path)}>View</button></td></tr>
        ))}</tbody>
      </table>
      {view && (
        <div className="modal-bg" onClick={() => setView(null)}>
          <div className="modal wide" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between" }}><h3><code>{view.path}</code></h3>
              <button className="btn" onClick={() => setView(null)}>Close</button></div>
            <pre className="json">{JSON.stringify(view.json, null, 2)}</pre>
          </div>
        </div>
      )}
    </div>
  );
}
