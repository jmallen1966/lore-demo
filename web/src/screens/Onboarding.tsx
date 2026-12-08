import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";
import { Report, ReportView, when } from "./Estate";

// The Onboarding tab (#/onboarding): a person and the onboarding agent agree how to read one source, a step at a
// time (engine/onboarding.py). Each step opens once the one before it is agreed.

type Job = { what: string; running: boolean; error: string | null } | null;
type SourceRow = { source: string; label: string; new: boolean; about: string; onboarding: string | null; step: string | null; job: Job };
type Point = { topic: string; point: string; sources: string[]; not_from_search: string[] };
type Research = { at: string; model: string; correction: string | null; summary: string; points: Point[]; open: string[];
  found: { url: string; title: string }[] };
type Question = { question: string; why: string; assumed: string; about: string; answer: string | null };
type Draft = { at: string; model: string; adapter: string; tries: number; report: Report; questions: Question[]; note: string | null };
type State = { source: string; label: string; about: string; stamp: string; by: string | null; step: string;
  research: { versions: Research[]; agreed: boolean };
  sample: { pull: string | null; files: string[]; agreed: boolean };
  mapping: { drafts: Draft[]; agreed: boolean };
  test: { at: string; draft: number; pull: string; report: Report } | null;
  approved: { adapter: string; by: string; at: string; ok: boolean } | null };
type One = { source: string; label: string; state: State | null; pulls: { pull: string }[]; can_pull: boolean; job: Job;
  models: Record<string, string> };

export default function OnboardingScreen() {
  const list = useData<{ sources: SourceRow[] }>("/api/onboarding");
  const [pick, setPick] = useState<string>("");
  const [adding, setAdding] = useState(false);
  const rows = list.data?.sources || [];
  const source = pick || rows[0]?.source || "";
  return (
    <>
      <h1>Onboarding</h1>
      <p className="lede compact">Connect a source and agree with Lore how to read it.</p>
      <ErrorNote error={list.error} />
      <div className="controls" style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <select value={source} onChange={(e) => { setPick(e.target.value); setAdding(false); }}>
          {rows.map((r) => <option key={r.source} value={r.source}>{r.label}{r.step === "done" ? " ✓" : r.step ? " ●" : ""}</option>)}
        </select>
        <button className="btn" onClick={() => setAdding(!adding)}>+ New source</button>
      </div>
      {adding && <NewSource onAdded={(s) => { setAdding(false); setPick(s); list.reload(); }} />}
      {source && !adding && <Onboard key={source} source={source} onChange={list.reload} />}
    </>
  );
}

function NewSource({ onAdded }: { onAdded: (s: string) => void }) {
  const [label, setLabel] = useState("");
  const [about, setAbout] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const add = async () => {
    setErr(null);
    try { onAdded((await post<{ source: string }>("/api/onboarding/new", { label, about })).source); } catch (e) { setErr(e); }
  };
  return (
    <div className="nc-card"><div className="nc-body">
      <div className="nc-q">A new source: its name, and a line on what it is (the product, the API, what it holds).</div>
      <ErrorNote error={err} />
      <div className="nc-row"><input placeholder="Name, e.g. Jira Service Management" value={label} onChange={(e) => setLabel(e.target.value)} style={{ flex: 1 }} /></div>
      <div className="nc-row"><input placeholder="What it is" value={about} onChange={(e) => setAbout(e.target.value)} style={{ flex: 1 }} /></div>
      <div className="nc-row"><button className="btn primary" disabled={!label.trim()} onClick={add}>Add</button></div>
    </div></div>
  );
}

function Onboard({ source, onChange }: { source: string; onChange: () => void }) {
  const d = useData<One>(`/api/onboarding/${source}`, [source]);
  const [err, setErr] = useState<unknown>(null);
  const running = !!d.data?.job?.running;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(d.reload, 3000);
    return () => clearInterval(t);
  }, [running]);
  useEffect(() => { if (!running) onChange(); }, [running]);
  const act = async (path: string, body: unknown = {}) => {
    setErr(null);
    try { await post(`/api/onboarding/${source}/${path}`, body); } catch (e) { setErr(e); }
    d.reload();
  };
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return <p className="muted">Loading…</p>;
  const { state: st, job } = d.data;
  const busy = (what: string) => running && job?.what === what;
  const failed = job && !job.running && job.error ? <p className="warn">The last {job.what} step failed: {job.error}</p> : null;

  if (!st) return (
    <>
      <ErrorNote error={err} />{failed}
      <p>{d.data.label} hasn't been onboarded here yet.</p>
      <button className="btn primary" disabled={running} onClick={() => act("start")}>{running ? "Researching…" : "Start onboarding"}</button>
    </>
  );
  const at = ["research", "sample", "mapping", "test", "approve", "done"].indexOf(st.step);
  const r = st.research.versions[st.research.versions.length - 1];
  const draft = st.mapping.drafts[st.mapping.drafts.length - 1];

  return (
    <>
      <ErrorNote error={err} />{failed}
      <p className="muted small">Started {when(st.stamp)}{st.by ? ` by ${st.by}` : ""}.{" "}
        <button className="btn" disabled={running} onClick={() => { if (confirm("Start again from scratch? This onboarding stays in the lake.")) act("start"); }}>Start again</button></p>

      <Step n={1} title="Research" done={st.research.agreed} open={at >= 0}
        hint="How this source is usually framed, from the web. Each point cites where it came from.">
        {busy("research") ? <p className="muted">Searching and reading…</p> : r ? <ResearchView r={r} /> : <p className="muted">No research yet.</p>}
        {r && !busy("research") && <Correct label="Correct" placeholder="What's wrong or missing"
          agreed={st.research.agreed} onAgree={() => act("agree", { step: "research" })}
          onSend={(t) => act("research", { correction: t })} />}
      </Step>

      <Step n={2} title="Sample" done={st.sample.agreed} open={at >= 1}
        hint="A real pull, or the files you add.">
        {st.sample.pull ? <p>Pull of {when(st.sample.pull)}: {st.sample.files.length} files <span className="muted small">({st.sample.files.join(", ")})</span></p>
          : <p className="muted">No sample picked yet.</p>}
        <div className="nc-row">
          {d.data.can_pull && <button className="btn" onClick={() => act("sample/pull")}>Pull now</button>}
          {d.data.pulls.length > 0 && <select value="" onChange={(e) => e.target.value && act("sample/use", { pull: e.target.value })}>
            <option value="">Use an earlier pull…</option>
            {d.data.pulls.map((p) => <option key={p.pull} value={p.pull}>{when(p.pull)}</option>)}
          </select>}
          <AddFiles onFiles={(files) => act("sample/files", { files })} />
          {st.sample.pull && !st.sample.agreed && <button className="btn primary" onClick={() => act("agree", { step: "sample" })}>Agree</button>}
        </div>
      </Step>

      <Step n={3} title="Mapping" done={st.mapping.agreed} open={at >= 2}
        hint="Where each field goes in the estate, or set aside and why, and what Lore can't settle without you.">
        {busy("mapping") ? <p className="muted">Writing the mapping and testing it on the sample…</p>
          : !draft ? <button className="btn primary" onClick={() => act("mapping")}>Draft the mapping</button>
          : <MappingView key={draft.at} n={st.mapping.drafts.length} d={draft} agreed={st.mapping.agreed}
              onRedraft={(answers, note) => act("mapping", { answers, note })} onAgree={() => act("agree", { step: "mapping" })} />}
      </Step>

      <Step n={4} title="Test load" done={!!st.approved} open={at >= 3}
        hint="What maps, what doesn't, and what's left unaccounted for.">
        {st.test && <><p className="muted small">Draft {st.test.draft} on the pull of {when(st.test.pull)}, run {when(st.test.at)}.</p>
          <ReportView r={st.test.report} /></>}
        {!st.approved && <button className="btn" onClick={() => act("test")}>Run again</button>}
      </Step>

      <Step n={5} title="Approve" done={!!st.approved} open={at >= 3 && !!st.test}
        hint="The mapping is used from the next pull.">
        {st.approved ? <p>✓ Approved by {st.approved.by} {when(st.approved.at)}.{st.approved.ok ? " Its load goes into the estate at the next build."
            : <span className="warn"> The load isn't clean, so the estate won't take it until a clean one.</span>}</p>
          : <button className="btn primary" onClick={() => act("approve")}>Approve</button>}
      </Step>
    </>
  );
}

function Step({ n, title, done, open, hint, children }: { n: number; title: string; done: boolean; open: boolean; hint: string; children: React.ReactNode }) {
  return (
    <div className="nc-card" style={open ? {} : { opacity: 0.5 }}>
      <div className="nc-head" style={{ cursor: "default" }}>
        <span className="nc-dot" style={{ background: done ? "#16a34a" : open ? "#f59e0b" : "#cbd5e1" }} />
        <span className="nc-name">{n} {title}</span><span className="nc-type muted small">{hint}</span>
      </div>
      {open && <div className="nc-body">{children}</div>}
    </div>
  );
}

function ResearchView({ r }: { r: Research }) {
  const topics: Record<string, Point[]> = {};
  r.points.forEach((p) => { (topics[p.topic || "General"] = topics[p.topic || "General"] || []).push(p); });
  return (
    <div>
      <p>{r.summary}</p>
      {Object.entries(topics).map(([t, ps]) => (
        <div key={t} style={{ marginBottom: 6 }}>
          <div className="nc-q"><strong>{t}</strong></div>
          {ps.map((p, i) => (
            <div key={i} className="nc-row" style={{ alignItems: "baseline" }}>
              <span>{p.point}</span>
              <span className="muted small">{p.sources.map((u) => (
                <a key={u} href={u} target="_blank" rel="noreferrer" title={u} style={{ marginLeft: 6 }}
                  className={p.not_from_search.includes(u) ? "warn" : ""}>[{host(u)}{p.not_from_search.includes(u) ? " — not from the search" : ""}]</a>))}
                {p.sources.length === 0 && <span className="warn"> no source</span>}</span>
            </div>))}
        </div>))}
      {r.open.length > 0 && <><div className="nc-q"><strong>Not found</strong></div>
        {r.open.map((o) => <div key={o} className="nc-row muted">{o}</div>)}</>}
      <p className="muted small">{r.model}, {when(r.at)}{r.correction ? ` · after: “${r.correction}”` : ""} · {r.found.length} pages found</p>
    </div>
  );
}

function host(u: string) {
  try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; }
}

function Correct({ label, placeholder, agreed, onAgree, onSend }: { label: string; placeholder: string; agreed: boolean;
  onAgree: () => void; onSend: (t: string) => void }) {
  const [t, setT] = useState("");
  return (
    <div className="nc-row" style={{ marginTop: 6 }}>
      <input value={t} placeholder={placeholder} onChange={(e) => setT(e.target.value)} style={{ flex: 1 }} />
      <button className="btn" disabled={!t.trim()} onClick={() => { onSend(t); setT(""); }}>{label}</button>
      {agreed ? <span className="muted">✓ agreed</span> : <button className="btn primary" onClick={onAgree}>Agree</button>}
    </div>
  );
}

function AddFiles({ onFiles }: { onFiles: (f: Record<string, string>) => void }) {
  return (
    <label className="btn" style={{ cursor: "pointer" }}>Add files
      <input type="file" multiple accept=".json,application/json" style={{ display: "none" }} onChange={async (e) => {
        const out: Record<string, string> = {};
        for (const f of Array.from(e.target.files || [])) out[f.name] = await f.text();
        e.target.value = "";
        if (Object.keys(out).length) onFiles(out);
      }} />
    </label>
  );
}

function MappingView({ n, d, agreed, onRedraft, onAgree }: { n: number; d: Draft; agreed: boolean;
  onRedraft: (answers: Record<string, string>, note: string) => void; onAgree: () => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [showYaml, setShowYaml] = useState(false);
  const r = d.report;
  const any = Object.values(answers).some((a) => a.trim()) || note.trim();
  return (
    <div>
      <p>Draft {n} ({d.model}, {when(d.at)}): {r.ok ? "✓ maps the sample cleanly" : "✗ doesn't map the sample cleanly"}
        {r.why.length ? <span className="warn"> · {r.why.join(" · ")}</span> : null}{" "}
        <button className="btn" onClick={() => setShowYaml(!showYaml)}>{showYaml ? "Hide the mapping" : "See the mapping"}</button></p>
      {showYaml && <pre className="rawtext" style={{ maxHeight: 400, overflow: "auto" }}>{d.adapter}</pre>}
      {d.questions.length === 0 ? <p className="muted">No questions on this draft.</p> :
        <div className="nc-q"><strong>What Lore can't settle without you</strong></div>}
      {d.questions.map((q, i) => (
        <div key={i} style={{ margin: "6px 0 10px" }}>
          <div className="nc-q">{q.question} <span className="muted small">({q.about})</span></div>
          <div className="nc-why">Why it matters: {q.why} · The draft assumed: {q.assumed}</div>
          {q.answer ? <div className="nc-row">You answered: {q.answer}</div> : !agreed &&
            <div className="nc-row"><input style={{ flex: 1 }} placeholder="Your answer (leave empty if the assumption is right)"
              value={answers[i] || ""} onChange={(e) => setAnswers({ ...answers, [i]: e.target.value })} /></div>}
        </div>))}
      {!agreed && <>
        <div className="nc-row"><input style={{ flex: 1 }} placeholder="Anything else about this source" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <div className="nc-row" style={{ marginTop: 6 }}>
          <button className="btn" disabled={!any} onClick={() => onRedraft(answers, note)}>Redraft with my answers</button>
          <button className="btn primary" onClick={onAgree}>Agree</button></div>
      </>}
      {agreed && <p className="muted">✓ agreed</p>}
    </div>
  );
}
