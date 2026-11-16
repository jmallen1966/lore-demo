import { useEffect, useRef, useState } from "react";
import { hhmmss, post } from "../api";
import { ErrorNote, useData } from "../components";

type Entry = { id: string; at: string; source: string; who: string; text: string };
type Step = { n: number; title: string; text: string; outcome?: string; what?: string; when?: string; who?: string;
  why?: string; why_evidence?: string[]; deliberate?: string; actions?: number[]; evidence?: string[]; checks?: string[] };
type Action = { n: number; at: string; who: string; what: string; evidence: string[] };
type Walk = {
  incident: string; title?: string; status: string; stage?: string; running?: boolean; model?: string; effort?: string;
  started_at?: string; seconds?: number | null; calls?: number;
  runbook: { title: string; version: string; steps: Step[] }; entries: Entry[];
  situation?: { failing: string; deploys: string; error_rate: string;
    components: { name: string; observed: string; evidence: string[] }[];
    contradictions: { record: string; says: string; evidence_shows: string; affects_step: number; evidence: string[] }[];
    actions: Action[] } | null;
  steps: Step[];
  reconcile?: { not_in_runbook: Action[]; flagged: string[] } | null;
  decisions?: { type: string; at: string; action: string; target: string; who: string; evidence: string[]; review: string | null }[] | null;
  outcome?: { fix: string; fix_at: string; fix_who: string; worked: boolean; recovered_at: string; recovery_minutes: number;
    disposition: string; follow_ups: { what: string; evidence: string[] }[]; evidence: string[] } | null;
  problems?: string[];
};
type List = { incidents: { id: string; title: string; date: string; status: string; running: boolean }[]; model: string; effort: string };

const OUTCOME: Record<string, string> = { followed: "Followed", followed_late: "Followed late", checked_not_needed: "Checked, not needed",
  not_applicable: "Not applicable", skipped: "Skipped", done_differently: "Done differently" };

export default function WalkScreen() {
  const list = useData<List>("/api/walk");
  const [inc, setInc] = useState("INC-004");
  const w = useData<Walk>(`/api/walk/${inc}`);
  const [sel, setSel] = useState<{ key: string; ids: string[] } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const running = !!w.data?.running || w.data?.status === "running";

  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => w.reload(), 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, inc]);
  useEffect(() => setSel(null), [inc]);

  const start = async () => {
    setErr(null);
    try { await post(`/api/walk/${inc}/run`); w.reload(); list.reload(); } catch (e) { setErr(e); }
  };
  const pick = (key: string, ids: string[] = []) => setSel(sel?.key === key ? null : { key, ids });
  const d = w.data;
  const stepResult = (n: number) => d?.steps.find((s) => s.n === n);

  return (
    <>
      <h1>Runbook walk</h1>
      <div className="controls">
        <select value={inc} onChange={(e) => setInc(e.target.value)}>
          {(list.data?.incidents || []).map((i) => <option key={i.id} value={i.id}>{i.id} · {i.date} · {i.title} ({i.status})</option>)}
        </select>
        <button className="btn primary" disabled={running} onClick={start}>{running ? "Walking…" : d?.status === "done" ? "Walk it again" : "Walk it"}</button>
        <span className="tag accent">{list.data?.model} · effort {list.data?.effort}</span>
        {d && <span className="muted">
          {running ? `Now: ${d.stage}` : d.status === "done" ? `Done in ${d.seconds}s, ${d.calls} model calls` : d.status === "error" ? d.stage : "Not walked yet"}
        </span>}
      </div>
      <ErrorNote error={w.error || err} />
      {d && (
        <div className="walk">
          <div>
            {d.situation && (
              <div className="block">
                <h3>What happened</h3>
                <div><strong>Failing:</strong> {d.situation.failing}</div>
                <div><strong>Error rate:</strong> {d.situation.error_rate} · <strong>Deploys:</strong> {d.situation.deploys}</div>
                {d.situation.contradictions.map((c, n) => (
                  <div key={n} className={`wrow corr ${sel?.key === `c${n}` ? "sel" : ""}`} onClick={() => pick(`c${n}`, c.evidence)}>
                    <strong>Correction to the {c.record}:</strong> it says {c.says}; the evidence shows {c.evidence_shows}
                    {c.affects_step > 0 && <span className="muted"> · affects step {c.affects_step}</span>}
                  </div>
                ))}
              </div>
            )}
            <div className="block">
              <h3>{d.runbook.title}</h3>
              {d.runbook.steps.map((s) => {
                const r = stepResult(s.n);
                const now = running && d.stage === `step ${s.n}`;
                return (
                  <div key={s.n} className={`wrow step ${r?.outcome || (now ? "now" : "pending")} ${sel?.key === `s${s.n}` ? "sel" : ""}`}
                    onClick={() => r && pick(`s${s.n}`, [...(r.evidence || []), ...(r.why_evidence || [])])}>
                    <div className="shead"><strong>{s.n}. {s.title}</strong>
                      <span className={`ob ${r?.outcome || ""}`}>{r ? OUTCOME[r.outcome || ""] : now ? "checking…" : "–"}</span>
                      {r && r.deliberate && r.deliberate !== "not_a_deviation" && <span className={`dl ${r.deliberate}`}>{r.deliberate}</span>}
                    </div>
                    <div className="muted small">{s.text}</div>
                    {r && <div className="res">
                      <div>{r.what}{r.when ? ` · ${r.when}` : ""}{r.who ? ` · ${r.who}` : ""}</div>
                      <div className="muted">Why: {r.why || "not given"}</div>
                      {r.checks?.map((c, n) => <div key={n} className="warn">Check: {c}</div>)}
                    </div>}
                  </div>
                );
              })}
            </div>
            {d.reconcile && (
              <div className="block">
                <h3>Not in the runbook</h3>
                {d.reconcile.not_in_runbook.length === 0 && <div className="muted">Every action the team took is covered by a step.</div>}
                {d.reconcile.not_in_runbook.map((a) => (
                  <div key={a.n} className={`wrow ${sel?.key === `a${a.n}` ? "sel" : ""}`} onClick={() => pick(`a${a.n}`, a.evidence)}>
                    {a.at} · {a.who}: {a.what}</div>
                ))}
                {d.reconcile.flagged.map((f, n) => <div key={n} className="warn">Flagged: {f}</div>)}
              </div>
            )}
            {d.decisions && (
              <div className="block">
                <h3>Decisions</h3>
                {d.decisions.map((x) => (
                  <div key={x.type} className={`wrow ${sel?.key === `d${x.type}` ? "sel" : ""}`} onClick={() => pick(`d${x.type}`, x.evidence)}>
                    <strong>{x.type}</strong> {hhmmss(x.at)}: <code>{x.action}{x.target ? ` ${x.target}` : ""}</code>
                    <span className="muted"> · called by {x.who || "not clear from the record"}</span>
                    {x.review && <div className="warn">Review: {x.review}</div>}
                  </div>
                ))}
              </div>
            )}
            {d.outcome && (
              <div className={`block wrow ${sel?.key === "o" ? "sel" : ""}`} onClick={() => pick("o", d.outcome!.evidence)}>
                <h3>Fix and disposition</h3>
                <div><strong>Fix:</strong> {d.outcome.fix} · {d.outcome.fix_at} · {d.outcome.fix_who}</div>
                <div><strong>Worked:</strong> {d.outcome.worked ? "yes" : "no"} · recovered {d.outcome.recovered_at} ({d.outcome.recovery_minutes} min from the alert)</div>
                <div><strong>Disposition:</strong> {d.outcome.disposition.replace(/_/g, " ")}</div>
                {d.outcome.follow_ups.map((f, n) => <div key={n} className="muted">Follow-up: {f.what}</div>)}
              </div>
            )}
            {d.problems && d.problems.length > 0 && <div className="block">{d.problems.map((p, n) => <div key={n} className="warn">{p}</div>)}</div>}
          </div>
          <Record entries={d.entries} ids={sel?.ids || []} />
        </div>
      )}
    </>
  );
}

function Record({ entries, ids }: { entries: Entry[]; ids: string[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ids.length || !ref.current) return;
    ref.current.querySelector(".rec.hl")?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [ids]);
  const set = new Set(ids);
  return (
    <div className="evidence" ref={ref}>
      <div className="eh"><strong>The record</strong> <span className="muted">· {entries.length} entries, each with its id. Click anything on the left to highlight its evidence.</span></div>
      {entries.map((e) => (
        <div key={e.id} className={`rec ${set.has(e.id) ? "hl" : ""}`}>
          <span className="t">{e.id} {hhmmss(e.at)}</span> <span className={`srctag ${e.source}`}>{e.source}</span>
          {e.who && <span className="who"> {e.who}:</span>} {e.text}
        </div>
      ))}
    </div>
  );
}
