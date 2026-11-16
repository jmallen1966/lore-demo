import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

type Ev = { id: string; at: string; source: string; who: string; text: string };
type OStep = { n: number; title: string; runbook_says: string; outcome: string | null; deliberate: string | null;
  what_happened: string | null; when: string | null; who: string | null; why: { text: string; quotes: Ev[] } | null;
  condition: string | null; required_approval: string | null; runbook_issue: string | null;
  evidence: Ev[]; corrections: { record: string; says: string; evidence_shows: string }[]; checks: string[] };
type Output = {
  incident: string; title: string; runbook: { title: string; version: string }; walked_by: string; effort: string;
  walked_at: string; status: string; situation: { failing: string; error_rate: string; deploys: string } | null;
  steps: OStep[];
  action_log: { n: number; at: string; who: string; what: string; step: number | null; evidence: Ev[] }[];
  not_in_runbook: { at: string; who: string; what: string; evidence: Ev[] }[];
  corrections: { record: string; says: string; evidence_shows: string; affects_step: number | null; evidence: Ev[] }[];
  runbook_issues: { steps: number[]; issue: string; evidence: Ev[] }[];
  decisions: { type: string; at: string; action: string; target: string; called_by: { kind: string; name: string | null }; carried_out_by?: { kind: string; name: string | null };
    evidence: Ev[]; review: string | null }[];
  outcome: { fix: string; at: string; by: string; worked: boolean; recovered_at: string; recovery_minutes: number;
    disposition: string; follow_ups: { what: string; evidence: Ev[] }[]; evidence: Ev[] } | null;
  flags: string[];
};
type Walk = { incident: string; status: string; stage?: string; running?: boolean; seconds?: number | null; calls?: number;
  runbook: { title: string; version: string; steps: { n: number; title: string; text: string }[] };
  output: Output | null; saved: boolean; saved_to: string };
type List = { incidents: { id: string; title: string; date: string; status: string }[]; model: string; effort: string };

const OUTCOME: Record<string, string> = { followed: "Followed", followed_with_condition: "Followed, with an added condition", followed_late: "Followed late", checked_not_needed: "Checked, not needed",
  not_applicable: "Not applicable", skipped: "Skipped", done_differently: "Done differently" };
const DEVIATION = new Set(["done_differently", "skipped", "followed_late", "followed_with_condition"]);

function calledBy(c: { kind: string; name: string | null } | undefined) {
  if (!c || c.kind === "unknown" || !c.name) return "not recorded";
  return c.kind === "team" ? `${c.name} (team)` : c.name;
}

function Quote({ e }: { e: Ev }) {
  return <div className="quoteline"><span className="muted">{e.who || e.source}, {e.at}, {e.source} · {e.id}</span> “{e.text}”</div>;
}

export default function WalkScreen() {
  const list = useData<List>("/api/walk");
  const [inc, setInc] = useState("");   // the page opens clear; nothing is shown until an incident is chosen
  const w = useData<Walk>(inc ? `/api/walk/${inc}` : null, [inc]);
  const [focus, setFocus] = useState<number | null>(null);
  const [raw, setRaw] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const shown = inc && w.data?.incident === inc ? w.data : null;
  const running = !!shown && (!!shown.running || shown.status === "running");

  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => w.reload(), 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, inc]);
  useEffect(() => { setFocus(null); setRaw(false); }, [inc]);
  useEffect(() => {
    if (focus === null) return;
    document.getElementById(`ostep-${focus}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [focus]);

  const start = async () => {
    setErr(null);
    try { await post(`/api/walk/${inc}/run`, { live: true }); w.reload(); list.reload(); } catch (e) { setErr(e); }
  };
  const deleteOne = async () => {
    if (!confirm(`Delete the saved walk for ${inc}? This removes its output from the lake and its working file. The next walk starts from nothing.`)) return;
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
        <select value={inc} onChange={(e) => setInc(e.target.value)}>
          <option value="">Choose an incident…</option>
          {(list.data?.incidents || []).map((i) => <option key={i.id} value={i.id}>{i.id} · {i.date} · {i.title} ({i.status})</option>)}
        </select>
        <button className="btn primary" disabled={!inc || running} onClick={start}>{running ? "Walking…" : "Walk it live"}</button>
        <button className="btn" disabled={!inc || running} onClick={() => setInc("")}
          title="Clear the page. Saved walks are kept.">Clear the page</button>
        <button className="btn" disabled={!inc || running || !d || d.status === "not walked"} onClick={deleteOne}
          title="Delete this incident's saved walk, so it can be walked fresh">Delete this walk</button>
        <button className="btn" disabled={running} onClick={deleteAll}>Delete all walks</button>
        <span className="tag accent">{list.data?.model} · effort {list.data?.effort}</span>
        {d && <span className="muted">{running ? `Now: ${d.stage}` : d.status === "done" ? `Done in ${d.seconds}s, ${d.calls} model calls` : d.status === "error" ? d.stage : "Not walked yet"}</span>}
      </div>
      <ErrorNote error={inc ? w.error || err : err} />
      {!inc && <p className="lede">Choose an incident to walk. The page starts clear, so nothing from a previous incident is on screen.</p>}
      {inc && d && d.incident === inc && (
        <div className="walk2">
          <TheWalk o={o} running={running} focus={focus} setFocus={setFocus} />
          <div className="outpanel">
            <div className="outhead">
              <div><strong>The output</strong> {d.saved ? <>· saved to <code>{d.saved_to}</code></> : <span className="muted">· not saved yet{running ? ": building as the walk runs" : ""}</span>}</div>
              <button className="btn small" onClick={() => setRaw(!raw)} disabled={!o}>{raw ? "Show as a document" : "View as saved (JSON)"}</button>
            </div>
            {!o && <div className="muted" style={{ padding: 12 }}>Walk the incident to produce its annotated runbook.</div>}
            {o && raw && <pre className="json">{JSON.stringify(o, null, 2)}</pre>}
            {o && !raw && <OutputDoc o={o} focus={focus} setFocus={setFocus} />}
          </div>
        </div>
      )}
    </>
  );
}

function TheWalk({ o, running, focus, setFocus }: { o: Output | null; running: boolean; focus: number | null; setFocus: (n: number | null) => void }) {
  if (!o || !o.situation) return <div className="walkcol muted">{running ? "Reconstructing what happened…" : "Not walked yet."}</div>;
  type Item = { at: string; kind: "action" | "decision"; i: number };
  const items: Item[] = [
    ...o.action_log.map((a, i) => ({ at: a.at, kind: "action" as const, i })),
    ...o.decisions.map((x, i) => ({ at: x.at, kind: "decision" as const, i })),
  ].sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : a.kind === "action" ? -1 : 1));
  const phases: { name: string; items: Item[] }[] = o.decisions.map((x) => ({ name: x.type, items: [] }));
  const resolution: Item[] = [];
  for (const it of items) {
    const p = it.kind === "decision" ? it.i : o.decisions.findIndex((x) => x.at >= it.at);
    (p >= 0 ? phases[p].items : resolution).push(it);
  }
  const stepOf = (n: number | null) => (n ? o.steps.find((s) => s.n === n) : undefined);
  const renderItem = (it: Item, k: number) => {
    if (it.kind === "decision") {
      const x = o.decisions[it.i];
      return (
        <div key={k} className="wi decision">
          <span className="wt">{x.at}</span> <strong>Decision ({x.type}):</strong> <code>{x.action}{x.target ? ` ${x.target}` : ""}</code>
          <span className="muted"> · called by {calledBy(x.called_by)} · carried out by {calledBy(x.carried_out_by)}</span>
          {x.review && <div className="warn">Incident review: {x.review}</div>}
        </div>
      );
    }
    const a = o.action_log[it.i];
    const st = stepOf(a.step);
    const dev = st && st.outcome && DEVIATION.has(st.outcome);
    return (
      <div key={k} className={`wi action ${dev ? "dev" : ""} ${st && focus === st.n ? "sel" : ""}`} onClick={() => setFocus(st ? st.n : null)}>
        <span className="wt">{a.at}</span> <strong>{a.who}</strong>: {a.what}
        <span className={`steptag ${st ? "" : "none"}`}>{st ? `step ${st.n} · ${st.title}` : "not in the runbook"}</span>
        {dev && st && <div className="devnote"><span className={`dl ${st.deliberate}`}>{OUTCOME[st.outcome!]} · {st.deliberate}</span>
          {st.condition && <span className="cond"> When: {st.condition}</span>}
          {st.required_approval && <span className="cond"> · Needs: {st.required_approval}</span>}
          {st.why ? st.why.quotes.map((q) => <Quote key={q.id} e={q} />) : <span className="muted"> no reason given</span>}</div>}
      </div>
    );
  };
  return (
    <div className="walkcol">
      <div className="block"><strong>What was failing:</strong> {o.situation.failing}<div className="muted">Error rate: {o.situation.error_rate} · Deploys: {o.situation.deploys}</div></div>
      {phases.map((p) => (
        <div key={p.name} className="wphase">
          <div className="phasehead"><span className="dot" /> {p.name.toUpperCase()}</div>
          {p.items.map(renderItem)}
        </div>
      ))}
      <div className="wphase">
        <div className="phasehead"><span className="dot" /> RESOLUTION</div>
        {resolution.map(renderItem)}
        {o.outcome ? (
          <div className="wi decision"><strong>Fixed:</strong> {o.outcome.fix} ({o.outcome.at}, {o.outcome.by}) ·
            {o.outcome.worked ? " worked" : " did not work"} · recovered {o.outcome.recovered_at}, {o.outcome.recovery_minutes} min after the alert ·
            <strong> {o.outcome.disposition.replace(/_/g, " ")}</strong></div>
        ) : running ? <div className="muted">Working out the fix and disposition…</div> : null}
      </div>
    </div>
  );
}

function OutputDoc({ o, focus, setFocus }: { o: Output; focus: number | null; setFocus: (n: number | null) => void }) {
  return (
    <div className="outdoc">
      <div className="muted">{o.incident} · {o.title} · {o.runbook.title} · walked by {o.walked_by} (effort {o.effort}) · status <strong>{o.status}</strong></div>
      <h3>Runbook {o.runbook.version}, step by step</h3>
      {o.steps.map((s) => (
        <div key={s.n} id={`ostep-${s.n}`} className={`ostep ${s.outcome || "pending"} ${focus === s.n ? "sel" : ""}`} onClick={() => setFocus(focus === s.n ? null : s.n)}>
          <div className="shead"><strong>{s.n}. {s.title}</strong>
            <span className={`ob ${s.outcome || ""}`}>{s.outcome ? OUTCOME[s.outcome] : "checking…"}</span>
            {s.deliberate && s.deliberate !== "not_a_deviation" && <span className={`dl ${s.deliberate}`}>{s.deliberate}</span>}
          </div>
          <div className="says">Runbook says: “{s.runbook_says}”</div>
          {s.what_happened && <div><strong>What happened:</strong> {s.what_happened}{s.when ? ` · ${s.when}` : ""}{s.who ? ` · ${s.who}` : ""}</div>}
          {s.condition && <div><strong>Condition:</strong> {s.condition}</div>}
          {s.required_approval && <div><strong>Required approval:</strong> {s.required_approval}</div>}
          {s.outcome && <div><strong>Why:</strong> {s.why ? s.why.text : <span className="muted">not given</span>}</div>}
          {s.why && s.why.quotes.map((q) => <Quote key={q.id} e={q} />)}
          {s.runbook_issue && <div className="issueline">Runbook issue: {s.runbook_issue}</div>}
          {s.corrections.map((c, n) => <div key={n} className="corrline">Correction to the {c.record}: it says {c.says}; the evidence shows {c.evidence_shows}.</div>)}
          {s.evidence.length > 0 && <details><summary>Evidence ({s.evidence.length})</summary>{s.evidence.map((q) => <Quote key={q.id} e={q} />)}</details>}
          {s.checks.map((c, n) => <div key={n} className="warn">Check: {c}</div>)}
        </div>
      ))}
      <h3>Not in the runbook</h3>
      {o.not_in_runbook.length === 0 ? <div className="muted">Every action the team took is covered by a step.</div> :
        o.not_in_runbook.map((a, n) => <div key={n} className="oitem">{a.at} · {a.who}: {a.what}{a.evidence.map((q) => <Quote key={q.id} e={q} />)}</div>)}
      <h3>Corrections to the records</h3>
      {o.corrections.length === 0 ? <div className="muted">None found.</div> :
        o.corrections.map((c, n) => <div key={n} className="oitem">The {c.record} says {c.says}; the evidence shows {c.evidence_shows}{c.affects_step ? ` (affects step ${c.affects_step})` : ""}.
          {c.evidence.map((q) => <Quote key={q.id} e={q} />)}</div>)}
      <h3>Runbook issues</h3>
      {(o.runbook_issues || []).length === 0 ? <div className="muted">None found.</div> :
        o.runbook_issues.map((x, n) => <div key={n} className="oitem">Step {x.steps.join(", ")}: {x.issue}{x.evidence.map((q) => <Quote key={q.id} e={q} />)}</div>)}
      <h3>Decisions</h3>
      {o.decisions.map((x) => <div key={x.type} className="oitem"><strong>{x.type}</strong> {x.at}: <code>{x.action}{x.target ? ` ${x.target}` : ""}</code> · called by {calledBy(x.called_by)} · carried out by {calledBy(x.carried_out_by)}
        {x.review && <div className="warn">Incident review: {x.review}</div>}</div>)}
      <h3>Fix and disposition</h3>
      {o.outcome ? (
        <div className="oitem">{o.outcome.fix} · {o.outcome.at} · {o.outcome.by}. {o.outcome.worked ? "Worked" : "Did not work"}; recovered {o.outcome.recovered_at} ({o.outcome.recovery_minutes} min). Disposition: <strong>{o.outcome.disposition.replace(/_/g, " ")}</strong>.
          {o.outcome.follow_ups.map((f, n) => <div key={n}>Follow-up: {f.what}</div>)}</div>
      ) : <div className="muted">Not yet.</div>}
      {o.flags.length > 0 && <><h3>Flags</h3>{o.flags.map((f, n) => <div key={n} className="warn">{f}</div>)}</>}
    </div>
  );
}
