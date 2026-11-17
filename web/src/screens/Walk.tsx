import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";
import { Ev, Quote, VERDICT, role } from "./walkShared";
import VirtualRunbook from "./VirtualRunbook";

type Action = { at: string; kind?: string; actor: { role: string; name: string | null }; verb: string; object: string; result: string;
  blast_radius: { risk: string; evidence: Ev[] } | null; evidence: Ev[]; seen_in?: number | null };
type Step = {
  order: number; label: string; runbook_step: number | null; name: string; runbook_says: string | null; at: string | null;
  not_used?: boolean;
  agreement?: { runs: number; verdicts?: (string | null)[]; agreed?: number; found_in?: number; from_run?: number };
  uncertain?: boolean;
  judgement: { verdict: string; deliberate: string; condition: string | null; required_approval: string | null;
    why: { text: string; quotes: Ev[] } | null } | null;
  actions: Action[];
  corrections: { ci: string; record: string; says: string; evidence_shows: string; evidence: Ev[] }[];
  evidence: Ev[]; checks: string[];
};
type Signal = { signal: string; kpi: string; ci: string; baseline?: string; at_trigger?: string; threshold?: string;
  first_moved?: string; value?: string; at?: string; evidence: Ev[] };
type Output = {
  format: number; incident: string; title: string; runbook: { title: string; version: string }; walked_by: string | Record<string, string>; effort: string;
  walked_at: string; status: string;
  trigger: { alert: { name: string; source: string; at: string; condition: string; ci: string; evidence: Ev[] }; signals: Signal[]; lead: string } | null;
  blast_radius: { hurt: { ci: string; how: string; breached?: string; evidence: Ev[] }[]; business: string; business_evidence: Ev[];
    duration: { from: string | null; to: string | null; minutes: number | null }; spared: { ci: string; evidence: Ev[] }[] } | null;
  roles: { role: string; team: string; name: string | null; identifier: string }[];
  assets: { ci: string; type: string; catalog_role: string | null; owner: string | null; in_catalog: boolean }[];
  steps: Step[];
  outcome: { signals_at_recovery: Signal[]; fix_steps: string[]; failed_attempts: { at: string; action: string; step: string | null }[];
    fixed_by: string | null; worked: string; recovered_at: string; alert_cleared_at: string | null; declared_resolved_at: string | null;
    recovery_minutes: number | null; disposition: string; follow_ups: { what: string; owner: string; ci: string; evidence: Ev[] }[];
    agreement?: { runs: number; dispositions: (string | null)[]; agreed: number }; uncertain?: boolean } | null;
  runbook_issues: { steps: number[]; issue: string; evidence: Ev[] }[];
  corrections_unplaced: { ci: string; record: string; says: string; evidence_shows: string }[];
  flags: string[];
  runs?: { run: number; walked_at: string; walked_by: Record<string, string> | string; prompts: Record<string, string>; base: boolean }[];
};
type Usage = { input: number; cache_write: number; cache_read: number; output: number; calls: number; cost_usd: number; cost_without_caching_usd: number };
type Walk = { incident: string; status: string; stage?: string; running?: boolean; seconds?: number | null; calls?: number;
  usage?: { kind: string; from_reply_cache: boolean; input: number; cache_write: number; cache_read: number; output: number; seconds: number }[];
  usage_totals?: Usage | null;
  old_format?: boolean; output: Output | null; saved: boolean; saved_to: string; runs?: number; errors?: string[]; combined?: boolean };
type List = { incidents: { id: string; title: string; date: string; status: string }[]; model: string; effort: string };

export default function WalkScreen() {
  const list = useData<List>("/api/walk");
  const [inc, setInc] = useState("");
  const w = useData<Walk>(inc ? `/api/walk/${inc}` : null, [inc]);
  const [err, setErr] = useState<unknown>(null);
  const [mode, setMode] = useState<"incident" | "virtual">("incident");
  const [focus, setFocus] = useState<string | null>(null);
  const pick = (i: string, step: string | null) => { setInc(i); setFocus(step); setMode("incident"); };
  const shown = inc && w.data?.incident === inc ? w.data : null;
  const running = !!shown && (!!shown.running || shown.status === "running");

  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => w.reload(), 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, inc]);

  const start = async () => {
    setErr(null);
    try { await post(`/api/walk/${inc}/run`, { live: true }); w.reload(); list.reload(); } catch (e) { setErr(e); }
  };
  const deleteOne = async () => {
    if (!confirm(`Delete the saved walk for ${inc}? This removes its output from the lake and its working file.`)) return;
    setErr(null);
    try { await post(`/api/walk/${inc}/clear`); w.reload(); list.reload(); } catch (e) { setErr(e); }
  };
  const deleteAll = async () => {
    if (!confirm("Delete the saved walks for every incident? This removes all walk outputs from the lake and all working files.")) return;
    setErr(null);
    try { await post("/api/walk/clear-all"); setInc(""); list.reload(); } catch (e) { setErr(e); }
  };
  const d = shown;
  const o = d?.output || null;

  return (
    <>
      <h1>Runbook walk</h1>
      <div className="controls">
        <span className="toggle">
          <button className={`btn ${mode === "incident" ? "on" : ""}`} onClick={() => setMode("incident")}>This incident</button>
          <button className={`btn ${mode === "virtual" ? "on" : ""}`} onClick={() => setMode("virtual")}>Virtual runbook</button>
        </span>
        <select value={inc} onChange={(e) => { setInc(e.target.value); setFocus(null); }}>
          <option value="">Choose an incident…</option>
          {(list.data?.incidents || []).map((i) => <option key={i.id} value={i.id}>{i.id} · {i.date} · {i.title} ({i.status})</option>)}
        </select>
        <button className="btn primary" disabled={!inc || running} onClick={start}>{running ? "Walking…" : `Walk it live (${shown?.runs || 3} runs)`}</button>
        <button className="btn" disabled={!inc || running} onClick={() => setInc("")} title="Clear the page. Saved walks are kept.">Clear the page</button>
        <button className="btn" disabled={!inc || running || !d || d.status === "not walked"} onClick={deleteOne}>Delete this walk</button>
        <button className="btn" disabled={running} onClick={deleteAll}>Delete all walks</button>
        <span className="tag accent">{list.data?.model} · effort {list.data?.effort}</span>
        {d && <span className="muted">{running ? `Now: ${d.stage}` : d.status === "done" ? `Done in ${d.seconds}s, ${d.calls} model calls` : d.status === "error" ? d.stage : "Not walked yet"}</span>}
      </div>
      <ErrorNote error={inc ? w.error || err : err} />
      {mode === "virtual" && <VirtualRunbook incident={inc} onPick={pick} />}
      {mode === "incident" && <>
      {!inc && <p className="lede">Choose an incident to walk. The page starts clear, so nothing from a previous incident is on screen.</p>}
      {d?.old_format && <div className="notice">This walk was saved in the earlier format. Delete it and walk it again to see it in the new sections.</div>}
      {d && !d.old_format && (
        <div className="walkfull">
          <div className="muted" style={{ marginBottom: 6 }}>
            {d.saved ? <>Saved to <code>{d.saved_to}</code></> : running ? "Not saved yet: building as the walk runs" : "Not saved"}
          </div>
          {d.usage_totals && <UsageLine t={d.usage_totals} seconds={d.seconds} calls={d.usage || []} />}
          {!o || !o.trigger ? <div className="muted">{running ? "Reconstructing the trigger, roles, assets and actions…" : "Not walked yet."}</div>
            : <Document o={o} running={running} stage={d.stage} combined={!!d.combined} focus={focus} />}
          {(d.errors || []).map((e, n) => <div key={n} className="warn">{e}</div>)}
        </div>
      )}
      </>}
    </>
  );
}

function UsageLine({ t, seconds, calls }: { t: Usage; seconds?: number | null; calls: NonNullable<Walk["usage"]> }) {
  const fmt = (n: number) => n.toLocaleString();
  const total = t.input + t.cache_write + t.cache_read;
  return (
    <details className="block usage">
      <summary>
        <strong>Model use:</strong> {t.calls} calls in {seconds}s · input {fmt(total)} tokens, of which {fmt(t.cache_read)} read from the cache
        ({total ? Math.round((100 * t.cache_read) / total) : 0}%) · output {fmt(t.output)} · about <strong>${t.cost_usd.toFixed(2)}</strong>
        <span className="muted"> (${t.cost_without_caching_usd.toFixed(2)} without caching)</span>
      </summary>
      <table className="small"><thead><tr><th>Call</th><th className="num">Input</th><th className="num">Cache write</th><th className="num">Cache read</th><th className="num">Output</th><th className="num">Seconds</th></tr></thead>
        <tbody>{calls.map((c, n) => <tr key={n}><td>{c.kind}{c.from_reply_cache ? " (stored reply)" : ""}</td><td className="num">{fmt(c.input)}</td>
          <td className="num">{fmt(c.cache_write)}</td><td className="num">{fmt(c.cache_read)}</td><td className="num">{fmt(c.output)}</td><td className="num">{c.seconds}</td></tr>)}</tbody></table>
    </details>
  );
}

function SignalsTable({ rows, recovery }: { rows: Signal[]; recovery?: boolean }) {
  return (
    <table className="small">
      <thead><tr><th>Signal</th><th>KPI</th><th>Asset</th>{recovery ? <><th>Value</th><th>At</th></> :
        <><th>Baseline</th><th>At trigger</th><th>Threshold</th><th>First moved</th></>}</tr></thead>
      <tbody>{rows.map((s, n) => (
        <tr key={n}><td>{s.signal}</td><td>{s.kpi}</td><td><code>{s.ci}</code></td>
          {recovery ? <><td>{s.value}</td><td>{s.at}</td></> : <><td>{s.baseline}</td><td>{s.at_trigger}</td><td>{s.threshold}</td><td>{s.first_moved}</td></>}</tr>
      ))}</tbody>
    </table>
  );
}

function Agree({ s }: { s: Step }) {
  const a = s.agreement;
  if (!a || a.runs < 2) return null;
  if (a.found_in !== undefined)
    return a.found_in < a.runs ? <span className={`agree ${s.uncertain ? "uncertain" : ""}`}>found in {a.found_in} of {a.runs} runs</span> : null;
  if (!a.verdicts) return null;
  if (s.uncertain) return <span className="agree uncertain">uncertain: the runs said {a.verdicts.map((v) => VERDICT[v || ""] || v || "none").join(" / ")}</span>;
  return a.agreed !== undefined && a.agreed < a.runs ? <span className="agree">{a.agreed} of {a.runs} runs</span> : null;
}

function Document({ o, running, stage, combined, focus }: { o: Output; running: boolean; stage?: string; combined: boolean; focus: string | null }) {
  useEffect(() => {
    if (focus === null) return;
    const el = document.querySelector(".ostep.focus");
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [focus, o]);
  return (
    <div className="outdoc">
      {running && <div className="notice">Showing run 1 as it walks. The three runs are combined when all have finished.</div>}
      {combined && o.runs && <div className="muted">Combined from {o.runs.length} runs ({o.runs.map((r) => `run ${r.run} ${r.walked_at?.slice(11, 16)}`).join(", ")}): where two of three agree, that answer is kept; where all differ, the step is marked uncertain.</div>}
      <div className="muted">{o.incident} · {o.title} · {o.runbook.title} · walked by {typeof o.walked_by === "string" ? o.walked_by : Object.entries(o.walked_by).map(([k, v]) => `${k}: ${v}`).join(", ")} (effort {o.effort}) · status <strong>{o.status}</strong></div>

      <h3>1. Trigger</h3>
      {o.trigger && <>
        <div><strong>Alert:</strong> {o.trigger.alert.name} · {o.trigger.alert.source} · fired {o.trigger.alert.at} · condition: {o.trigger.alert.condition} · on <code>{o.trigger.alert.ci}</code></div>
        <SignalsTable rows={o.trigger.signals} />
        <div><strong>Moved first:</strong> {o.trigger.lead}</div>
      </>}

      <h3>Blast radius of the incident</h3>
      {o.blast_radius ? <>
        <table className="small"><thead><tr><th>Hurt</th><th>How</th></tr></thead>
          <tbody>{o.blast_radius.hurt.map((h, n) => <tr key={n}><td><code>{h.ci}</code></td><td>{h.how}{h.breached === "yes" ? " (threshold breached)" : h.breached === "no" ? " (under threshold)" : ""}</td></tr>)}</tbody></table>
        <div><strong>Business impact:</strong> {o.blast_radius.business}</div>
        <div><strong>For:</strong> {o.blast_radius.duration.minutes !== null ? `${o.blast_radius.duration.minutes} minutes (${o.blast_radius.duration.from} to ${o.blast_radius.duration.to})` : "not known yet"}</div>
        <div><strong>Spared:</strong> {o.blast_radius.spared.length ? o.blast_radius.spared.map((x) => x.ci).join(", ") : "none recorded"}</div>
      </> : <div className="muted">Not yet.</div>}

      <h3>2. Roles</h3>
      <table className="small"><thead><tr><th>Role</th><th>Team</th><th>Filled by</th><th>Identifier</th></tr></thead>
        <tbody>{o.roles.map((r, n) => <tr key={n}><td>{role(r.role)}</td><td>{r.team}</td><td>{r.name || <span className="muted">no person named</span>}</td><td className="muted">{r.identifier}</td></tr>)}</tbody></table>

      <h3>3. Assets</h3>
      <table className="small"><thead><tr><th>CI</th><th>Type</th><th>Catalog role</th><th>Owner</th><th></th></tr></thead>
        <tbody>{o.assets.map((a) => <tr key={a.ci}><td><code>{a.ci}</code></td><td>{a.type}</td><td>{a.catalog_role || "–"}</td><td>{a.owner || "–"}</td>
          <td>{a.in_catalog ? "" : <span className="warn">not in the catalog</span>}</td></tr>)}</tbody></table>

      <h3>4–5. Steps, in the order they happened</h3>
      {o.steps.map((s) => (
        <div key={s.order} className={`ostep ${s.judgement?.verdict || (s.label === "new" ? "new" : s.label === "investigation" ? "investigation" : "pending")} ${s.not_used ? "notused" : ""} ${(focus !== null && (focus === `rb:${s.runbook_step}` || focus === `o:${s.order}`)) ? "focus" : ""}`}>
          <div className="shead"><strong>{s.order}. {s.name}</strong>
            <span className="steptag">{s.label === "new" ? "new: not in the runbook" : s.label === "investigation" ? "checks and housekeeping" : `runbook ${s.label}`}</span>
            <span className="muted">{s.not_used ? "never touched" : s.at}</span>
            <Agree s={s} />
          </div>
          {s.judgement ? (
            <div className="judgement">
              <span className={`ob ${s.judgement.verdict}`}>{VERDICT[s.judgement.verdict] || s.judgement.verdict}</span>
              {s.judgement.deliberate !== "not_a_deviation" && <span className={`dl ${s.judgement.deliberate}`}>{s.judgement.deliberate}</span>}
              {s.judgement.condition && <span> · {s.judgement.condition}</span>}
              {s.judgement.required_approval && <span> · needs {s.judgement.required_approval}</span>}
              {s.judgement.why && <span> · {s.judgement.why.quotes[0] ? <>{s.judgement.why.quotes[0].who}: “{s.judgement.why.quotes[0].text}”</> : s.judgement.why.text}</span>}
            </div>
          ) : s.label !== "new" && s.label !== "investigation" && running ? <div className="muted">checking…</div> : null}
          {s.runbook_says && <div className="says">Runbook says: “{s.runbook_says}”</div>}
          {s.actions.length > 0 && (
            <table className="small acts"><thead><tr><th>At</th><th>Actor</th><th>Verb</th><th>Object</th><th>Result</th></tr></thead>
              <tbody>{s.actions.map((a, n) => (
                <tr key={n}><td>{a.at}</td><td>{role(a.actor.role)}{a.actor.name ? ` (${a.actor.name})` : ""}</td><td>{a.verb}</td><td>{a.object}</td>
                  <td>{a.result}{a.blast_radius && <div className="risk">Blast radius: {a.blast_radius.risk}{a.blast_radius.evidence[0] ? ` (${a.blast_radius.evidence[0].who}, ${a.blast_radius.evidence[0].at})` : ""}</div>}</td></tr>
              ))}</tbody></table>
          )}
          {s.corrections.map((c, n) => <div key={n} className="corrline">Correction to the {c.record} for <code>{c.ci}</code>: it says {c.says}; the evidence shows {c.evidence_shows}.</div>)}
          {s.evidence.length > 0 && <details><summary>Evidence ({s.evidence.length})</summary>{s.evidence.map((q) => <Quote key={q.id} e={q} />)}</details>}
          {s.checks.map((c, n) => <div key={n} className="warn">Check: {c}</div>)}
        </div>
      ))}
      {running && <div className="muted">Now: {stage}</div>}

      <h3>6. Outcome</h3>
      {o.outcome ? <>
        <SignalsTable rows={o.outcome.signals_at_recovery} recovery />
        {o.outcome.uncertain && o.outcome.agreement && <div className="agree uncertain">uncertain: the runs said {o.outcome.agreement.dispositions.join(" / ")}</div>}
        <div><strong>Fix:</strong> {o.outcome.fix_steps.length ? o.outcome.fix_steps.join(", ") : o.outcome.fixed_by ? `by ${o.outcome.fixed_by}` : "not identified"} · worked: {o.outcome.worked} · <strong>{o.outcome.disposition.replace(/_/g, " ")}</strong></div>
        {o.outcome.failed_attempts.map((f, n) => <div key={n}>Tried and did not work: {f.at} {f.action}{f.step ? ` (${f.step})` : ""}</div>)}
        <div><strong>Recovered:</strong> {o.outcome.recovered_at || "not in the record"}{o.outcome.recovery_minutes !== null ? ` (${o.outcome.recovery_minutes} min after the trigger)` : ""}
          {o.outcome.alert_cleared_at && ` · alert cleared ${o.outcome.alert_cleared_at}`}{o.outcome.declared_resolved_at && ` · declared resolved ${o.outcome.declared_resolved_at}`}</div>
        {o.outcome.follow_ups.map((f, n) => <div key={n}>Follow-up: {f.what} · owner {role(f.owner)} · <code>{f.ci}</code></div>)}
      </> : <div className="muted">Not yet.</div>}

      <h3>7. Runbook issues</h3>
      {o.runbook_issues.length === 0 ? <div className="muted">None found.</div> :
        o.runbook_issues.map((x, n) => <div key={n} className="oitem">Step {x.steps.join(", ")}: {x.issue}</div>)}

      {o.corrections_unplaced.length > 0 && <><h3>Other corrections</h3>{o.corrections_unplaced.map((c, n) => <div key={n} className="corrline"><code>{c.ci}</code>: the {c.record} says {c.says}; the evidence shows {c.evidence_shows}.</div>)}</>}
      {o.flags.length > 0 && <><h3>Flags</h3>{o.flags.map((f, n) => <div key={n} className="warn">{f}</div>)}</>}
    </div>
  );
}
