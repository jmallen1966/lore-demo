import { useEffect, useRef, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The Learn tab (#/learn): a queue of replays, each a living document worked through with an expert
// (engine/learn.py). The AI suggests for every step; the expert agrees, changes or moves on; each is recorded at once.

type Job = { state: string; error: string | null } | null;
type Item = { number: string; opened_at?: string; short_description?: string; steps: number; decided: number;
  drafted: boolean; things: number; things_placed: number; job: Job };
type TSug = { choices: Choice[]; pick: string; sure: boolean; why: string };
type Thing = { n: number; key: string; type: string; name: string; id: string; steps: string; suggestion: TSug | null;
  decision: { decision: string; by: string; at: string; on: string; pick: string } | null;
  placed: { how: string; pick: string; label: string } | null };
type Things = { made_at: string | null; rows: Thing[]; placed: number; total: number };
type Choice = { key: string; label: string };
type Row = { step: string; kind: string; says: string; about_step: string; choices: Choice[]; pick: string;
  sure: boolean; why: string; new_name: string; new_kind: string; new_on: string; fix: string; from_ids?: boolean;
  on?: string };
type Decision = Row & { decision: string; by: string; at: string; on: string };
type Step = { step: string; time: string; kind: string; text: string; suggestion: Row | null; decision: Decision | null };
type View = { incident: string; made_at: string | null; fired: { label: string | null } | null; steps: Step[]; job: Job;
  things: Things; things_job: Job };
type Msg = { role: string; text: string };

const KINDS = ["Alert", "Check", "Action", "Caveat", "Rule", "Call", "Result"];
const PLACED = ["Alert", "Check", "Action", "Rule"];
const at = (s: string) => new Date(s).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

export default function LearnScreen() {
  const q = useData<{ incidents: Item[] }>("/api/learn");
  const [open, setOpen] = useState<string | null>(null);
  const items = q.data?.incidents || [];
  return (
    <>
      <h1>Learn</h1>
      <p className="lede compact">Confirm each replay with the AI: what each thing it names is on the estate, then what each step teaches.</p>
      <ErrorNote error={q.error} />
      {open ? <Doc number={open} onBack={() => { setOpen(null); q.reload(); }} /> : (
        <table className="small"><tbody>{items.map((i) => (
          <tr key={i.number}>
            <td><strong>{i.number}</strong></td>
            <td>{i.short_description}</td>
            <td className="muted">{i.things_placed} of {i.things} things placed · {!i.drafted ? "steps not started" : i.decided === i.steps ? `all ${i.steps} steps decided` : `${i.decided} of ${i.steps} steps decided`}</td>
            <td style={{ textAlign: "right" }}><button className="btn" onClick={() => setOpen(i.number)}>Open</button></td>
          </tr>))}</tbody></table>)}
    </>
  );
}

function Doc({ number, onBack }: { number: string; onBack: () => void }) {
  const v = useData<View>(`/api/learn/${number}`, [number]);
  const [tab, setTab] = useState<"things" | "steps">("things");
  if (!v.data) return v.error ? <ErrorNote error={v.error} /> : <p className="muted">Loading…</p>;
  const th = v.data.things;
  const done = v.data.steps.filter((s) => s.decision).length;
  return (
    <div className="ld">
      <p><button className="btn" onClick={onBack}>← Queue</button> <strong style={{ marginLeft: 8 }}>{number}</strong>
        {v.data.fired?.label && <span className="muted"> · the alert is {v.data.fired.label}, found by its id</span>}</p>
      <p className="ld-tabs">
        <button className={`btn small${tab === "things" ? " primary" : ""}`} onClick={() => setTab("things")}>Things · {th.placed} of {th.total} placed</button>
        <button className={`btn small${tab === "steps" ? " primary" : ""}`} onClick={() => setTab("steps")}>Steps · {done} of {v.data.steps.length} decided</button>
      </p>
      {tab === "things" ? <ThingsDoc number={number} th={th} job={v.data.things_job} reload={v.reload} />
        : <StepsDoc number={number} v={v} />}
    </div>
  );
}

function ThingsDoc({ number, th, job, reload }: { number: string; th: Things; job: Job; reload: () => void }) {
  const [cur, setCur] = useState<string | null>(null);
  const [over, setOver] = useState<Record<string, TSug>>({});
  const [editing, setEditing] = useState<string | null>(null);
  const [talk, setTalk] = useState<Record<string, Msg[]>>({});
  const [err, setErr] = useState<unknown>(null);
  const walking = job?.state === "walking";
  useEffect(() => {
    if (!walking) return;
    const t = setInterval(reload, 3000);
    return () => clearInterval(t);
  }, [walking]);
  const rows = th.rows;
  useEffect(() => {
    if (cur === null && rows.length) { const f = rows.find((r) => !r.placed && r.suggestion); if (f) setCur(f.key); }
  }, [rows.length, th.made_at]);
  const sugOf = (r: Thing) => over[r.key] || r.suggestion;
  const next = (from: string) => {
    const i = rows.findIndex((r) => r.key === from);
    const n = [...rows.slice(i + 1), ...rows.slice(0, i)].find((r) => !r.placed && r.suggestion);
    setCur(n ? n.key : null); setEditing(null);
  };
  const decide = async (r: Thing, how: "agree" | "change", pick: string) => {
    setErr(null);
    try {
      await post(`/api/learn/${number}/things/decide`, { key: r.key, how, pick });
      const o = { ...over }; delete o[r.key]; setOver(o);
      reload(); next(r.key);
    } catch (e) { setErr(e); }
  };
  const walk = async () => {
    setErr(null);
    try { await post(`/api/learn/${number}/things/walk`); reload(); } catch (e) { setErr(e); }
  };
  const curRow = rows.find((r) => r.key === cur) || null;
  return (
    <>
      <ErrorNote error={err || job?.error} />
      {!th.made_at && !walking && <p><button className="btn primary" onClick={walk}>Walk the things with the AI</button>
        <span className="muted"> Those placed by their ids are done; the AI suggests what the rest are.</span></p>}
      {walking && <p className="muted">The AI is looking at the things…</p>}
      <div className="ld-cols">
        <div className="ld-doc">{rows.map((r) => {
          const s = sugOf(r);
          const here = r.key === cur;
          const p = r.placed;
          return (
            <div key={r.key} className={`ld-step${here ? " here" : ""}${p ? " done" : ""}`} onClick={() => setCur(r.key)}>
              <div className="ld-line"><span className="ld-k">{r.type}</span><span><strong>{r.name}</strong></span>
                {r.id && <span className="muted ld-id">{r.id.length > 48 ? r.id.slice(0, 48) + "…" : r.id}</span>}</div>
              {p ? (
                <div className="ld-ai"><span className="ok">✓</span> {p.label}
                  <span className="muted"> · {p.how === "id" ? "from its id" : `${r.decision?.decision === "agree" ? "agreed" : "changed"} by ${r.decision?.by}, ${at(r.decision!.at)}`}</span>
                  {" "}<button className="btn small" onClick={(e) => { e.stopPropagation(); setCur(r.key); setEditing(r.key); }}>change</button>
                  {editing === r.key && <PickThing r={r} s={s} onSave={(k) => decide(r, "change", k)} onCancel={() => setEditing(null)} />}
                </div>
              ) : s ? (
                <div className="ld-ai"><span className="muted">AI:</span>{" "}
                  {s.pick ? <span>{s.choices.find((c) => c.key === s.pick)?.label}</span> : <span className="warn">? which is it</span>}
                  {!s.sure && s.pick && <span className="tag">not sure</span>}
                  {s.why && <span className="muted ld-why"> · {s.why}</span>}
                  {over[r.key] && <span className="tag">changed in the chat</span>}
                  {here && (editing === r.key
                    ? <PickThing r={r} s={s} onSave={(k) => decide(r, "change", k)} onCancel={() => setEditing(null)} />
                    : <div className="ld-btns">
                        <button className="btn primary small" disabled={!s.pick}
                          onClick={(e) => { e.stopPropagation(); decide(r, over[r.key] ? "change" : "agree", s.pick); }}>Agree</button>
                        <button className="btn small" onClick={(e) => { e.stopPropagation(); setEditing(r.key); }}>Change</button>
                        <button className="btn small" onClick={(e) => { e.stopPropagation(); next(r.key); }}>Move on</button>
                      </div>)}
                </div>
              ) : null}
            </div>
          );
        })}</div>
        {curRow && (
          <Chat key={curRow.key} about={`${curRow.type} "${curRow.name}"`} msgs={talk[curRow.key] || []}
            onMsgs={(m) => setTalk({ ...talk, [curRow.key]: m })}
            ask={async (m) => {
              const r = await post<{ reply: string; suggestion: TSug | null }>(`/api/learn/${number}/things/chat`,
                { key: curRow.key, suggestion: sugOf(curRow), messages: m });
              if (r.suggestion) setOver({ ...over, [curRow.key]: r.suggestion });
              return r.reply;
            }} />)}
      </div>
    </>
  );
}

function PickThing({ r, s, onSave, onCancel }: { r: Thing; s: TSug | null; onSave: (k: string) => void; onCancel: () => void }) {
  const opts = [...(s?.choices || [])];
  if (r.placed && !opts.some((c) => c.key === r.placed!.pick)) opts.unshift({ key: r.placed.pick, label: r.placed.label });
  for (const [k, l] of [["new", "new on the estate"], ["none", "not on the estate"]])
    if (!opts.some((c) => c.key === k)) opts.push({ key: k, label: l });
  const [pick, setPick] = useState(r.placed?.pick || s?.pick || "");
  return (
    <div className="ld-change" onClick={(e) => e.stopPropagation()}>
      <div className="ld-opts">{opts.map((c) => (
        <label key={c.key}><input type="radio" name={`th-${r.key}`} checked={pick === c.key} onChange={() => setPick(c.key)} /> {c.label || c.key}</label>))}
        <span className="muted">For something else, say it in the chat.</span></div>
      <div className="ld-btns"><button className="btn primary small" disabled={!pick} onClick={() => onSave(pick)}>Record</button>
        <button className="btn small" onClick={onCancel}>Cancel</button></div>
    </div>
  );
}

function StepsDoc({ number, v }: { number: string; v: ReturnType<typeof useData<View>> }) {
  const [cur, setCur] = useState<string | null>(null);
  const [over, setOver] = useState<Record<string, Row>>({});          // suggestions changed through the chat
  const [editing, setEditing] = useState<string | null>(null);
  const [talk, setTalk] = useState<Record<string, Msg[]>>({});
  const [err, setErr] = useState<unknown>(null);
  const walking = v.data?.job?.state === "walking";
  useEffect(() => {
    if (!walking) return;
    const t = setInterval(v.reload, 3000);
    return () => clearInterval(t);
  }, [walking]);
  const steps = v.data?.steps || [];
  useEffect(() => {
    if (cur === null && steps.length) setCur((steps.find((s) => !s.decision) || steps[0]).step);
  }, [steps.length]);
  if (!v.data) return null;
  const rowOf = (s: Step) => over[s.step] || s.suggestion;
  const next = (from: string) => {
    const i = steps.findIndex((s) => s.step === from);
    const n = [...steps.slice(i + 1), ...steps.slice(0, i)].find((s) => !s.decision);
    setCur(n ? n.step : null); setEditing(null);
  };
  const decide = async (s: Step, how: "agree" | "change", row: Row) => {
    setErr(null);
    try {
      await post(`/api/learn/${number}/decide`, { step: s.step, how, row });
      const o = { ...over }; delete o[s.step]; setOver(o);
      v.reload(); next(s.step);
    } catch (e) { setErr(e); }
  };
  const walk = async () => {
    setErr(null);
    try { await post(`/api/learn/${number}/walk`); v.reload(); } catch (e) { setErr(e); }
  };
  const curStep = steps.find((s) => s.step === cur) || null;

  return (
    <>
      <ErrorNote error={err || v.data.job?.error} />
      {!v.data.made_at && !walking && <p><button className="btn primary" onClick={walk}>Walk the steps with the AI</button>
        <span className="muted"> The AI suggests, for every step, what it teaches and where it goes, using the things placed.</span></p>}
      {walking && <p className="muted">The AI is walking the steps…</p>}
      <div className="ld-cols">
        <div className="ld-doc">{steps.map((s) => {
          const r = rowOf(s);
          const d = s.decision;
          const here = s.step === cur;
          return (
            <div key={s.step} className={`ld-step${here ? " here" : ""}${d ? " done" : ""}`} onClick={() => setCur(s.step)}>
              <div className="ld-line"><span className="ld-n">{s.step}</span><span className="ld-t">{s.time}</span>
                <span className="ld-k">{d?.kind || s.kind}</span>
                <span>{d?.fix ? <>{d.fix} <span className="muted ld-was">was: {s.text}</span></> : s.text}</span></div>
              {d ? (
                <div className="ld-ai"><span className="ok">✓</span> {d.says && <>{d.says} · </>}<span className="muted">{d.on !== "nothing" ? `on ${d.on}` : "nothing to place"}</span>
                  <span className="muted"> · {d.decision === "agree" ? "agreed" : "changed"} by {d.by}, {at(d.at)}</span>
                  {" "}<button className="btn small" onClick={(e) => { e.stopPropagation(); setCur(s.step); setEditing(s.step); }}>change</button>
                  {editing === s.step && <Change s={s} row={{ ...(r || d), ...d }} onSave={(row) => decide(s, "change", row)} onCancel={() => setEditing(null)} />}
                </div>
              ) : r ? (
                <div className="ld-ai">
                  <span className="muted">AI:</span> {r.fix && <span className="warn">fix the step: {r.fix} · </span>}
                  {r.says && <>{r.says} · </>}
                  {PLACED.includes(r.kind) ? (r.pick ? <span>on {r.choices.find((c) => c.key === r.pick)?.label || r.on}{r.from_ids && <span className="tag">from ids</span>}</span>
                    : <span className="warn">? where does it go</span>)
                    : r.kind === "Caveat" ? <span>on the action at step {r.about_step}</span> : <span className="muted">nothing to place</span>}
                  {r.why && <span className="muted ld-why"> · {r.why}</span>}
                  {over[s.step] && <span className="tag">changed in the chat</span>}
                  {here && (editing === s.step
                    ? <Change s={s} row={r} onSave={(row) => decide(s, "change", row)} onCancel={() => setEditing(null)} />
                    : <div className="ld-btns">
                        <button className="btn primary small" disabled={PLACED.includes(r.kind) && !r.pick}
                          onClick={(e) => { e.stopPropagation(); decide(s, over[s.step] ? "change" : "agree", r); }}>Agree</button>
                        <button className="btn small" onClick={(e) => { e.stopPropagation(); setEditing(s.step); }}>Change</button>
                        <button className="btn small" onClick={(e) => { e.stopPropagation(); next(s.step); }}>Move on</button>
                      </div>)}
                </div>
              ) : null}
            </div>
          );
        })}</div>
        {curStep && rowOf(curStep) && (
          <Chat key={curStep.step} about={`step ${curStep.step}`} msgs={talk[curStep.step] || []}
            onMsgs={(m) => setTalk({ ...talk, [curStep.step]: m })}
            ask={async (m) => {
              const r = await post<{ reply: string; row: Row | null }>(`/api/learn/${number}/chat`,
                { step: curStep.step, row: rowOf(curStep), messages: m });
              if (r.row) setOver({ ...over, [curStep.step]: r.row });
              return r.reply;
            }} />)}
      </div>
    </>
  );
}

function Change({ s, row, onSave, onCancel }: { s: Step; row: Row; onSave: (r: Row) => void; onCancel: () => void }) {
  const [r, setR] = useState<Row>({ ...row, fix: row.fix || "" });
  const keys = [...r.choices.map((c) => c.key), ...(r.choices.some((c) => c.key === "none") ? [] : ["none"])];
  const lab = (k: string) => k === "none" ? "none" : r.choices.find((c) => c.key === k)?.label || k;
  return (
    <div className="ld-change" onClick={(e) => e.stopPropagation()}>
      <label>Kind <select value={r.kind} onChange={(e) => setR({ ...r, kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
      <label>What it teaches <input value={r.says} onChange={(e) => setR({ ...r, says: e.target.value })} /></label>
      {(r.kind === "Caveat" || r.kind === "Rule") && <label>About step <input value={r.about_step} onChange={(e) => setR({ ...r, about_step: e.target.value })} style={{ width: 60 }} /></label>}
      {PLACED.includes(r.kind) && <div className="ld-opts">{keys.map((k) => (
        <label key={k}><input type="radio" name={`opt-${s.step}`} checked={r.pick === k} onChange={() => setR({ ...r, pick: k })} /> {lab(k)}</label>))}
        <span className="muted">For somewhere else, say it in the chat.</span></div>}
      <label>The step, corrected <input value={r.fix} placeholder={s.text} onChange={(e) => setR({ ...r, fix: e.target.value })} /></label>
      <div className="ld-btns"><button className="btn primary small" disabled={PLACED.includes(r.kind) && !r.pick} onClick={() => onSave(r)}>Record</button>
        <button className="btn small" onClick={onCancel}>Cancel</button></div>
    </div>
  );
}

function Chat({ about, msgs, onMsgs, ask }: { about: string; msgs: Msg[]; onMsgs: (m: Msg[]) => void;
  ask: (m: Msg[]) => Promise<string> }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs.length]);
  const send = async () => {
    if (!text.trim()) return;
    const m = [...msgs, { role: "expert", text: text.trim() }];
    onMsgs(m); setText(""); setBusy(true); setErr(null);
    try { onMsgs([...m, { role: "AI", text: await ask(m) }]); } catch (e) { setErr(e); }
    setBusy(false);
  };
  return (
    <div className="ld-chat">
      <div className="muted">About {about}</div>
      <div className="ld-msgs">{msgs.length === 0 && <p className="muted">Say what it is, correct it, or add what the records don't say.</p>}
        {msgs.map((m, i) => <p key={i} className={m.role === "AI" ? "ld-ai-msg" : "ld-me"}><strong>{m.role === "AI" ? "AI" : "You"}:</strong> {m.text}</p>)}
        {busy && <p className="muted">…</p>}<div ref={end} /></div>
      <ErrorNote error={err} />
      <textarea rows={3} value={text} disabled={busy} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
      <button className="btn small" disabled={busy || !text.trim()} onClick={send}>Send</button>
    </div>
  );
}
