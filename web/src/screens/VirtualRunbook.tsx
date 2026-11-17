import { Fragment, useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";
import { Ev, Quote, VERDICT, role } from "./walkShared";

// The virtual runbook (DESIGN.md, "The virtual runbook"): the same shape as a walk, consolidated across
// every incident on the runbook, with a count and the incidents behind every line.

type Count = { n: number; of: number; incidents: string[] };
type Judge = { mark: "supported" | "weak" | "wrong" | "not judged"; reason: string; evidence: Ev[] };
type Passes = { agreed: number; of: number };
type Range = { min: number; median: number; max: number; of: number } | null;
type Group = { key: (string | null)[]; count: Count; kpis?: string[] };
type Candidate = { type: "never" | "only_if"; rule: string; state: string; approver: string | null; support: Count;
  evidence: Ev[]; against: Count; against_evidence: Ev[]; passes?: Passes; uncertain?: boolean; judge?: Judge };
type Branch = { state: string; practice: string; label: string; count: Count; verdicts: Record<string, number>;
  uncertain: string[]; mistakes: string[]; approvals: string[]; evidence: Ev[];
  passes?: Passes; uncertain_grouping?: boolean; judge?: Judge };
type VStep = { label: string; runbook_step: number; name: string; runbook_says: string; as_practised: string; used: Count;
  verdicts: Record<string, number>; timing: Range; branches: Branch[]; guardrail_candidates: Candidate[];
  runbook_issues: { issue: string; count: Count; evidence: Ev[]; passes?: Passes; judge?: Judge }[]; uncertain: string[];
  passes?: { of: number; wording_from: number; branches_agreed: number }; judge?: Judge };
type NStep = { name: string; practice: string; state: string; after_step: number; label_kind: string; count: Count;
  members: string[]; uncertain: string[]; timing: Range; evidence: Ev[];
  passes?: Passes; uncertain_grouping?: boolean; judge?: Judge };
type Doc = {
  key: string; title: string; versions: string[]; version: number; built_at: string;
  built_by: string | { passes: string; judge: string }; passes?: number; effort: string;
  judge?: { model: string; lines: number; supported: number; weak: number; wrong: number; "not judged": number };
  prompts: Record<string, string>; incidents: number;
  built_from: { incident: string; title: string; walked_at: string; runbook_version: string;
    runs: { run: number; walked_at: string; walked_by: Record<string, string> | string; prompts: Record<string, string> }[] }[];
  history: { version: number; built_at: string; built_by: string; incidents: number; added: string[]; removed: string[];
    replaced: string[]; changes: string[]; cost_usd: number; judge?: Record<string, number> }[];
  trigger: { alerts: Group[]; signals: Group[] };
  blast_radius: { hurt: Group[]; spared: Group[]; business: { incident: string; text: string }[]; duration: Range };
  roles: Group[]; assets: Group[];
  steps: VStep[]; new_steps: NStep[]; new_step_guardrail_candidates: Candidate[];
  outcome: { dispositions: Group[]; worked: Group[]; recovery_minutes: Range; fixed_at: Group[]; fixed_by: Group[];
    failed_attempts: { incident: string; action: string; step: string | null }[];
    follow_ups: { incident: string; what: string; owner: string; ci: string }[] };
  corrections: Group[]; problems: string[]; seconds: number;
  usage_totals: { calls: number; cost_usd: number };
};
type Resp = { key: string | null; title: string | null; walks: number; building: boolean; error: string | null;
  doc: Doc | null; saved_to: string | null; model: string };

type Pick = (incident: string, step: string | null) => void;

const LABEL: Record<string, string> = { as_written: "as written", departure: "departure", not_needed: "not needed", mistake: "mistake" };

function range(r: Range, unit = "min") {
  if (!r) return "not in the walks";
  if (r.min === r.max) return `${r.min} ${unit}`;
  return `typically ${r.median} ${unit} (${r.min} to ${r.max}, ${r.of} incidents)`;
}

// A count you can open: the incidents behind it, each one a link to its walk at this step.
function N({ c, mine, step, onPick, uncertain }: { c: Count; mine: string; step?: (inc: string) => string | null; onPick: Pick; uncertain?: string[] }) {
  const [open, setOpen] = useState(false);
  const has = !!mine && c.incidents.includes(mine);
  return (
    <span className="vcount">
      <button className={`btn small ${has ? "mine" : ""}`} onClick={() => setOpen(!open)} title="The incidents behind this line">
        {c.n} of {c.of}{uncertain && uncertain.length ? `, ${uncertain.length} uncertain` : ""}
      </button>
      {open && <span className="vincs">{c.incidents.map((i) => (
        <button key={i} className={`btn small ${i === mine ? "mine" : ""} ${uncertain?.includes(i) ? "unc" : ""}`}
          onClick={() => onPick(i, step ? step(i) : null)} title="Open this incident's walk">{i}</button>
      ))}</span>}
    </span>
  );
}

// How many of the three passes formed this line; fewer than two is uncertain.
function PassTag({ p }: { p?: Passes }) {
  if (!p || p.agreed === p.of) return null;
  return <span className={`agree ${p.agreed * 2 <= p.of ? "uncertain" : ""}`}
    title="How many of the passes formed exactly this">{p.agreed * 2 <= p.of ? "uncertain: " : ""}{p.agreed} of {p.of} passes</span>;
}

// The runbook judge's mark: it reviews, it does not rewrite.
function Mark({ j }: { j?: Judge }) {
  const [open, setOpen] = useState(false);
  if (!j) return null;
  return (
    <span className="jwrap">
      <button className={`jmark ${j.mark.replace(" ", "_")}`} onClick={() => setOpen(!open)} title={j.reason}>judge: {j.mark}</button>
      {(open || j.mark === "weak" || j.mark === "wrong") && j.reason && <span className="jreason"> {j.reason}</span>}
      {open && j.evidence.map((e, n) => <Quote key={n} e={e} />)}
    </span>
  );
}

function Evidence({ ev }: { ev: Ev[] }) {
  if (!ev.length) return null;
  return <details><summary>Evidence ({ev.length})</summary>{ev.map((q, n) => <Quote key={n} e={q} />)}</details>;
}

function Candidates({ cs, mine, onPick, step }: { cs: Candidate[]; mine: string; onPick: Pick; step?: (inc: string) => string | null }) {
  return <>{cs.map((c, n) => (
    <div key={n} className={`vcand ${c.support.incidents.includes(mine) ? "mine" : ""}`}>
      <span className="gtag">guardrail candidate · {c.type === "never" ? "never" : "only if"}</span> {c.rule}
      <span className="muted"> · {c.state}{c.approver ? ` · approval: ${c.approver}` : ""}</span>{" "}
      <N c={c.support} mine={mine} onPick={onPick} step={step} />
      {c.against.n > 0 && <span className="against"> went the other way: <N c={c.against} mine={mine} onPick={onPick} step={step} /></span>}
      {" "}<PassTag p={c.passes} /> <Mark j={c.judge} />
      <Evidence ev={[...c.evidence, ...c.against_evidence]} />
    </div>
  ))}</>;
}

function GroupTable({ rows, head, mine, onPick }: { rows: Group[]; head: string[]; mine: string; onPick: Pick }) {
  return (
    <table className="small"><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}<th>Incidents</th></tr></thead>
      <tbody>{rows.map((g, n) => <tr key={n} className={g.count.incidents.includes(mine) ? "mine" : ""}>
        {head.map((h, k) => <td key={k}>{k === 0 && h === "Role" ? role(String(g.key[k])) : (h === "KPIs as worded" ? (g.kpis || []).join(" · ") : g.key[k] ?? "–")}</td>)}
        <td><N c={g.count} mine={mine} onPick={onPick} /></td></tr>)}</tbody></table>
  );
}

export default function VirtualRunbook({ incident, onPick }: { incident: string; onPick: Pick }) {
  const r = useData<Resp>(`/api/virtual${incident ? `?incident=${incident}` : ""}`, [incident]);
  const [err, setErr] = useState<unknown>(null);
  const building = !!r.data?.building;
  useEffect(() => {
    if (!building) return;
    const t = setInterval(() => r.reload(), 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [building]);
  const build = async () => {
    if (!r.data?.key) return;
    setErr(null);
    try { await post("/api/virtual/build", { key: r.data.key }); r.reload(); } catch (e) { setErr(e); }
  };
  const d = r.data?.doc || null;
  return (
    <>
      <div className="controls">
        <button className="btn primary" disabled={!r.data?.key || building || !r.data?.walks} onClick={build}>
          {building ? "Building…" : d ? "Rebuild the virtual runbook" : "Build the virtual runbook"}</button>
        <span className="tag accent">{r.data?.model}</span>
        {r.data && <span className="muted">{r.data.title ? `${r.data.title}: ${r.data.walks} incidents walked three times` : "No incident has a combined walk yet."}</span>}
        {d && r.data?.saved_to && <span className="muted">Saved to <code>{r.data.saved_to}</code></span>}
      </div>
      <ErrorNote error={r.error || err} />
      {r.data?.error && <div className="notice error">{r.data.error}</div>}
      {!d && r.data && !building && <p className="lede">Not built yet. It is built from the combined walks of every incident on this runbook.</p>}
      {d && <VDoc d={d} mine={incident} onPick={onPick} />}
    </>
  );
}

function VDoc({ d, mine, onPick }: { d: Doc; mine: string; onPick: Pick }) {
  const memberOf = (members: string[]) => (inc: string) => {
    const m = members.find((x) => x.startsWith(inc + "#"));
    return m ? `o:${m.split("#")[1]}` : null;
  };
  const byAfter: Record<number, NStep[]> = {};
  d.new_steps.forEach((s) => { (byAfter[s.after_step] = byAfter[s.after_step] || []).push(s); });
  const newStep = (s: NStep, n: number) => (
    <div key={`n${n}`} className={`ostep new ${s.count.incidents.includes(mine) ? "mine" : ""}`}>
      <div className="shead"><strong>{s.name}</strong>
        <span className="steptag">{s.label_kind === "decision not to act" ? "decision not to act: not in the runbook" : "new: not in the runbook"}</span>
        <N c={s.count} mine={mine} onPick={onPick} step={memberOf(s.members)} uncertain={s.uncertain} />
        {s.timing && <span className="muted">{range(s.timing)} after the alert</span>}
        <PassTag p={s.passes} /> <Mark j={s.judge} />
      </div>
      <div>{s.practice}{s.state && s.state !== "always" && <span className="muted"> · {s.state}</span>}</div>
      <Evidence ev={s.evidence} />
    </div>
  );
  return (
    <div className="outdoc">
      <div className="muted">{d.title} · version {d.version} · built {d.built_at.slice(0, 16).replace("T", " ")}
        {typeof d.built_by === "string" ? ` by ${d.built_by}` : ` by ${d.built_by.passes} × ${d.passes || 3} passes, judged by ${d.built_by.judge}`} (effort {d.effort})
        · {d.usage_totals.calls} model calls, about ${d.usage_totals.cost_usd.toFixed(2)} · runbook versions {d.versions.join(", ")}</div>
      {d.judge && <div className="jsummary">Runbook judge: {d.judge.lines} lines · <span className="jmark supported">supported {d.judge.supported}</span>{" "}
        <span className="jmark weak">weak {d.judge.weak}</span>{" "}<span className="jmark wrong">wrong {d.judge.wrong}</span>
        {d.judge["not judged"] > 0 && <> · not judged {d.judge["not judged"]}</>}
        <span className="muted"> · weak and wrong lines are questions for the interview</span></div>}

      <details className="block">
        <summary><strong>Built from {d.incidents} incidents,</strong> each walked three times</summary>
        <table className="small"><thead><tr><th>Incident</th><th>Title</th><th>Runs walked</th><th>Walked by</th><th>Prompts</th></tr></thead>
          <tbody>{d.built_from.map((b) => <tr key={b.incident} className={b.incident === mine ? "mine" : ""}>
            <td><button className="btn small" onClick={() => onPick(b.incident, null)}>{b.incident}</button></td><td>{b.title}</td>
            <td>{b.runs.map((x) => x.walked_at?.slice(0, 16).replace("T", " ")).join(" · ")}</td>
            <td className="muted">{b.runs[0] && (typeof b.runs[0].walked_by === "string" ? b.runs[0].walked_by : Object.values(b.runs[0].walked_by).join(", "))}</td>
            <td className="muted">{b.runs[0] && Object.entries(b.runs[0].prompts || {}).map(([k, v]) => `${k} ${v}`).join(", ")}</td></tr>)}</tbody></table>
      </details>
      <details className="block">
        <summary><strong>Build history</strong> ({d.history.length} builds)</summary>
        {d.history.slice().reverse().map((h) => <div key={h.version} className="oitem">
          <strong>v{h.version}</strong> {h.built_at.slice(0, 16).replace("T", " ")} · {h.incidents} incidents · ${h.cost_usd.toFixed(2)}
          {h.added.length > 0 && <> · added {h.added.join(", ")}</>}{h.replaced.length > 0 && <> · re-walked {h.replaced.join(", ")}</>}
          {h.removed.length > 0 && <> · removed {h.removed.join(", ")}</>}
          {h.judge && <> · judge: {h.judge.supported} supported, {h.judge.weak} weak, {h.judge.wrong} wrong</>}
          {h.changes.map((c, n) => <div key={n} className="muted">{c}</div>)}
        </div>)}
      </details>

      <h3>1. Trigger</h3>
      <GroupTable rows={d.trigger.alerts} head={["Alert", "On"]} mine={mine} onPick={onPick} />
      <GroupTable rows={d.trigger.signals} head={["Signal", "Asset", "KPIs as worded"]} mine={mine} onPick={onPick} />

      <h3>Blast radius</h3>
      <GroupTable rows={d.blast_radius.hurt} head={["Hurt"]} mine={mine} onPick={onPick} />
      <div><strong>For:</strong> {range(d.blast_radius.duration)}</div>
      <div><strong>Spared:</strong> {d.blast_radius.spared.length ? d.blast_radius.spared.map((g, n) => <Fragment key={n}><code>{g.key[0]}</code> <N c={g.count} mine={mine} onPick={onPick} /> </Fragment>) : "none recorded"}</div>
      <div><strong>Business impact stated:</strong> {d.blast_radius.business.length ? d.blast_radius.business.map((b, n) => <div key={n} className={b.incident === mine ? "mine" : ""}>{b.incident}: {b.text}</div>) : "none in the records"}</div>

      <h3>2. Roles</h3>
      <GroupTable rows={d.roles} head={["Role"]} mine={mine} onPick={onPick} />

      <h3>3. Assets</h3>
      <GroupTable rows={d.assets} head={["CI", "Type", "Catalog role"]} mine={mine} onPick={onPick} />

      <h3>4–5. Steps, in runbook order, with what the team does that the runbook does not have</h3>
      {(byAfter[0] || []).map(newStep)}
      {d.steps.map((s) => {
        const at = () => `rb:${s.runbook_step}`;
        return (
          <Fragment key={s.runbook_step}>
            <div className="ostep vstep">
              <div className="shead"><strong>{s.runbook_step}. {s.name}</strong><span className="steptag">runbook step {s.runbook_step}</span>
                {s.timing && <span className="muted">{range(s.timing)} after the alert</span>}</div>
              <div className="says">Runbook says: “{s.runbook_says}”</div>
              <div className="aspract"><strong>As practised:</strong> {s.as_practised} <Mark j={s.judge} />
                {s.passes && <span className="muted"> · {s.passes.branches_agreed} of {s.branches.length} branches formed by at least two of {s.passes.of} passes; wording from pass {s.passes.wording_from}</span>}</div>
              <div className="vverdicts">{Object.entries(s.verdicts).sort((a, b) => b[1] - a[1]).map(([v, n]) =>
                <span key={v} className={`ob ${v}`}>{VERDICT[v] || v} {n}</span>)}
                {s.uncertain.length > 0 && <span className="agree uncertain">{s.uncertain.length} uncertain</span>}</div>
              {s.branches.map((b, n) => (
                <div key={n} className={`vbranch ${b.label} ${b.count.incidents.includes(mine) ? "mine" : ""}`}>
                  <div><span className={`btag ${b.label}`}>{LABEL[b.label] || b.label}</span> <strong>{b.state}:</strong> {b.practice}{" "}
                    <N c={b.count} mine={mine} onPick={onPick} step={at} uncertain={b.uncertain} />
                    {b.approvals.length > 0 && <span className="muted"> · approval from {b.approvals.join(", ")}</span>}
                    {b.mistakes.length > 0 && b.label !== "mistake" && <span className="dl mistake"> {b.mistakes.length} called a mistake</span>}
                    {" "}<PassTag p={b.passes} /> <Mark j={b.judge} /></div>
                  <Evidence ev={b.evidence} />
                </div>
              ))}
              <Candidates cs={s.guardrail_candidates} mine={mine} onPick={onPick} step={at} />
              {s.runbook_issues.map((x, n) => <div key={n} className="oitem">Runbook issue: {x.issue} <N c={x.count} mine={mine} onPick={onPick} step={at} /> <PassTag p={x.passes} /> <Mark j={x.judge} /></div>)}
            </div>
            {(byAfter[s.runbook_step] || []).map(newStep)}
          </Fragment>
        );
      })}
      {d.new_step_guardrail_candidates.length > 0 && <>
        <h4>Guardrail candidates from what the team decided not to do</h4>
        <Candidates cs={d.new_step_guardrail_candidates} mine={mine} onPick={onPick} />
      </>}

      <h3>6. Outcome</h3>
      <div><strong>Disposition:</strong> {d.outcome.dispositions.map((g, n) => <Fragment key={n}>{String(g.key[0]).replace(/_/g, " ")} <N c={g.count} mine={mine} onPick={onPick} /> </Fragment>)}</div>
      <div><strong>Worked:</strong> {d.outcome.worked.map((g, n) => <Fragment key={n}>{g.key[0]} <N c={g.count} mine={mine} onPick={onPick} /> </Fragment>)}</div>
      <div><strong>Recovered:</strong> {range(d.outcome.recovery_minutes)} after the alert</div>
      <div><strong>Fixed at:</strong> {d.outcome.fixed_at.length ? d.outcome.fixed_at.map((g, n) => <Fragment key={n}>{g.key[0]} <N c={g.count} mine={mine} onPick={onPick} /> </Fragment>) : "not identified"}
        {d.outcome.fixed_by.map((g, n) => <Fragment key={`b${n}`}> · by {g.key[0]} <N c={g.count} mine={mine} onPick={onPick} /></Fragment>)}</div>
      {d.outcome.failed_attempts.length > 0 && <details><summary>Tried and did not work ({d.outcome.failed_attempts.length})</summary>
        {d.outcome.failed_attempts.map((f, n) => <div key={n} className={f.incident === mine ? "mine" : ""}>{f.incident}: {f.action}{f.step ? ` (${f.step})` : ""}</div>)}</details>}
      {d.outcome.follow_ups.length > 0 && <details><summary>Follow-ups ({d.outcome.follow_ups.length})</summary>
        {d.outcome.follow_ups.map((f, n) => <div key={n} className={f.incident === mine ? "mine" : ""}>{f.incident}: {f.what} · owner {role(f.owner)} · <code>{f.ci}</code></div>)}</details>}

      <h3>7. Runbook issues</h3>
      {d.steps.every((s) => !s.runbook_issues.length) ? <div className="muted">None raised.</div> :
        d.steps.flatMap((s) => s.runbook_issues.map((x, n) => <div key={`${s.runbook_step}-${n}`} className="oitem">Step {s.runbook_step}: {x.issue} <N c={x.count} mine={mine} onPick={onPick} step={() => `rb:${s.runbook_step}`} /></div>))}

      {d.corrections.length > 0 && <><h3>Corrections to the records</h3>
        {d.corrections.map((g, n) => <div key={n} className="corrline"><code>{g.key[0]}</code>: the {g.key[1]} says {g.key[2]} <N c={g.count} mine={mine} onPick={onPick} /></div>)}</>}
      {d.problems.length > 0 && <details><summary className="warn">Checks by code ({d.problems.length})</summary>{d.problems.map((p, n) => <div key={n} className="warn">{p}</div>)}</details>}
    </div>
  );
}
