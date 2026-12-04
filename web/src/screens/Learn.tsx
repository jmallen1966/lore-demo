import { useEffect, useRef, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The Learn tab (#/learn): a queue of replays, each a living document worked through with an expert
// (engine/learn.py). The AI suggests for every step; the expert agrees, changes or moves on; each is recorded at once.

type Job = { state: string; error: string | null } | null;
type Item = { number: string; opened_at?: string; short_description?: string; steps: number; decided: number;
  drafted: boolean; job: Job };
type Choice = { key: string; label: string };
type Row = { step: string; kind: string; says: string; about_step: string; choices: Choice[]; pick: string;
  sure: boolean; why: string; new_name: string; new_kind: string; new_on: string; fix: string; from_ids?: boolean;
  on?: string };
type Decision = Row & { decision: string; by: string; at: string; on: string };
type Step = { step: string; time: string; kind: string; text: string; suggestion: Row | null; decision: Decision | null };
type View = { incident: string; made_at: string | null; fired: { label: string | null } | null; steps: Step[]; job: Job };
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
      <p className="lede compact">Confirm each replay with the AI and place its steps on the estate, step by step.</p>
      <ErrorNote error={q.error} />
      {open ? <Doc number={open} onBack={() => { setOpen(null); q.reload(); }} /> : (
        <table className="small"><tbody>{items.map((i) => (
          <tr key={i.number}>
            <td><strong>{i.number}</strong></td>
            <td>{i.short_description}</td>
            <td className="muted">{!i.drafted ? "not started" : i.decided === i.steps ? `all ${i.steps} steps decided` : `${i.decided} of ${i.steps} decided`}</td>
            <td style={{ textAlign: "right" }}><button className="btn" onClick={() => setOpen(i.number)}>Open</button></td>
          </tr>))}</tbody></table>)}
    </>
  );
}

function Doc({ number, onBack }: { number: string; onBack: () => void }) {
  const v = useData<View>(`/api/learn/${number}`, [number]);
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
  if (!v.data) return v.error ? <ErrorNote error={v.error} /> : <p className="muted">Loading…</p>;
  const done = steps.filter((s) => s.decision).length;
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
    <div className="ld">
      <p><button className="btn" onClick={onBack}>← Queue</button> <strong style={{ marginLeft: 8 }}>{number}</strong>
        <span className="muted"> · {done} of {steps.length} decided
          {v.data.fired?.label && <> · the alert is {v.data.fired.label}, found by its id</>}</span></p>
      <ErrorNote error={err || v.data.job?.error} />
      {!v.data.made_at && !walking && <p><button className="btn primary" onClick={walk}>Walk it with the AI</button>
        <span className="muted"> The AI suggests, for every step, what it teaches and where it goes.</span></p>}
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
          <Chat key={curStep.step} number={number} s={curStep} row={rowOf(curStep)!} msgs={talk[curStep.step] || []}
            onMsgs={(m) => setTalk({ ...talk, [curStep.step]: m })}
            onRow={(row) => setOver({ ...over, [curStep.step]: row })} />)}
      </div>
    </div>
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

function Chat({ number, s, row, msgs, onMsgs, onRow }: { number: string; s: Step; row: Row; msgs: Msg[];
  onMsgs: (m: Msg[]) => void; onRow: (r: Row) => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs.length]);
  const send = async () => {
    if (!text.trim()) return;
    const m = [...msgs, { role: "expert", text: text.trim() }];
    onMsgs(m); setText(""); setBusy(true); setErr(null);
    try {
      const r = await post<{ reply: string; row: Row | null }>(`/api/learn/${number}/chat`, { step: s.step, row, messages: m });
      onMsgs([...m, { role: "AI", text: r.reply }]);
      if (r.row) onRow(r.row);
    } catch (e) { setErr(e); }
    setBusy(false);
  };
  return (
    <div className="ld-chat">
      <div className="muted">About step {s.step}</div>
      <div className="ld-msgs">{msgs.length === 0 && <p className="muted">Correct the step, say where it goes, or add what the records don't say.</p>}
        {msgs.map((m, i) => <p key={i} className={m.role === "AI" ? "ld-ai-msg" : "ld-me"}><strong>{m.role === "AI" ? "AI" : "You"}:</strong> {m.text}</p>)}
        {busy && <p className="muted">…</p>}<div ref={end} /></div>
      <ErrorNote error={err} />
      <textarea rows={3} value={text} disabled={busy} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
      <button className="btn small" disabled={busy || !text.trim()} onClick={send}>Send</button>
    </div>
  );
}


