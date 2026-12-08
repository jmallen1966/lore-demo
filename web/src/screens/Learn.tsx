import { useEffect, useRef, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// The Learn tab (#/learn): a queue of replays, each a living document worked through with an expert
// (engine/learn.py). The AI suggests for every step; the expert agrees, changes or moves on; each is recorded at once.

type Job = { state: string; error: string | null } | null;
type Item = { number: string; opened_at?: string; short_description?: string; steps: number; decided: number;
  drafted: boolean; refs: { stage: number; names: number; count: number; to_confirm: number; to_place: number }; job: Job };
type Name = { key: string; type: string; name: string; id: string; steps?: string };
type IdRow = Name & { status: string; node: string | null; label: string | null; options: Choice[] };
type TSug = { choices: Choice[]; pick: string; sure: boolean; why: string };
type ThingV = { gkey: string; type: string; names: Name[]; joined: string[]; sure: boolean; why: string;
  agreed: { by: string; at?: string } | null; by_ids: { node: string; label: string } | null; suggestion: TSug | null;
  place: { pick: string; on: string; by: string; at: string; decision: string } | null };
type Refs = { stage: number; ids: { rows: IdRow[]; confirmed: { by: string; at: string } | null }; things: ThingV[];
  grouped: boolean; placing_made: boolean; names: number; count: number; to_confirm: number; to_place: number };
type Choice = { key: string; label: string };
type Row = { step: string; kind: string; says: string; about_step: string; choices: Choice[]; pick: string;
  sure: boolean; why: string; new_name: string; new_kind: string; new_on: string; fix: string; from_ids?: boolean;
  on?: string };
type Decision = Row & { decision: string; by: string; at: string; on: string };
type Step = { step: string; time: string; kind: string; text: string; suggestion: Row | null; decision: Decision | null };
type View = { incident: string; made_at: string | null; fired: { label: string | null } | null; steps: Step[]; job: Job;
  refs: Refs; refs_job: Job };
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
            <td className="muted">{refsLine(i.refs)} · {!i.drafted ? "steps not started" : i.decided === i.steps ? `all ${i.steps} steps decided` : `${i.decided} of ${i.steps} steps decided`}</td>
            <td style={{ textAlign: "right" }}><button className="btn" onClick={() => setOpen(i.number)}>Open</button></td>
          </tr>))}</tbody></table>)}
    </>
  );
}

function Doc({ number, onBack }: { number: string; onBack: () => void }) {
  const v = useData<View>(`/api/learn/${number}`, [number]);
  const [tab, setTab] = useState<"things" | "steps">("things");
  if (!v.data) return v.error ? <ErrorNote error={v.error} /> : <p className="muted">Loading…</p>;
  const rf = v.data.refs;
  const done = v.data.steps.filter((s) => s.decision).length;
  return (
    <div className="ld">
      <p><button className="btn" onClick={onBack}>← Queue</button> <strong style={{ marginLeft: 8 }}>{number}</strong>
        {v.data.fired?.label && <span className="muted"> · the alert is {v.data.fired.label}, found by its id</span>}</p>
      <p className="ld-tabs">
        <button className={`btn small${tab === "things" ? " primary" : ""}`} onClick={() => setTab("things")}>Things · {refsLine(rf)}</button>
        <button className={`btn small${tab === "steps" ? " primary" : ""}`} onClick={() => setTab("steps")}>Steps · {done} of {v.data.steps.length} decided</button>
      </p>
      {tab === "things" ? <RefsDoc number={number} rf={rf} job={v.data.refs_job} reload={v.reload} />
        : <StepsDoc number={number} v={v} />}
    </div>
  );
}

const refsLine = (r: { stage: number; names: number; count: number; to_confirm: number; to_place: number }) =>
  r.stage === 1 ? "1 ids to check" : r.stage === 2 ? `2 ${r.to_confirm} of ${r.count} things to confirm`
    : r.stage === 3 ? `3 ${r.to_place} things to place` : `${r.count} things from ${r.names} names, done`;
const STAGES = ["Ids to graph", "Names to things", "Things to the graph"];

function RefsDoc({ number, rf, job, reload }: { number: string; rf: Refs; job: Job; reload: () => void }) {
  const [err, setErr] = useState<unknown>(null);
  const working = job?.state === "walking";
  const needsAi = (rf.stage === 2 && !rf.grouped) || (rf.stage === 3 && !rf.placing_made);
  useEffect(() => {                       // the AI works a step as soon as it opens
    if (needsAi && !working && !job?.error) post(`/api/learn/${number}/refs/walk`).then(reload).catch(setErr);
  }, [rf.stage, needsAi]);
  useEffect(() => {
    if (!working) return;
    const t = setInterval(reload, 3000);
    return () => clearInterval(t);
  }, [working]);
  const act = async (path: string, body: object) => {
    setErr(null);
    try { await post(`/api/learn/${number}/refs/${path}`, body); reload(); } catch (e) { setErr(e); }
  };
  return (
    <>
      <p className="ld-stages">{STAGES.map((s, i) => (
        <span key={s} className={rf.stage === i + 1 ? "here" : rf.stage > i + 1 ? "done" : "muted"}>
          {i + 1} {s}{rf.stage > i + 1 ? " ✓" : ""}{i < 2 ? " · " : ""}</span>))}
        {rf.stage === 4 && <span className="muted"> · now the steps</span>}</p>
      <ErrorNote error={err || job?.error} />
      {working && <p className="muted">The AI is working on step {rf.stage}…</p>}
      {rf.stage === 1 && <IdsStep rf={rf} onConfirm={(picks) => act("ids", { picks })} />}
      {rf.stage === 2 && rf.grouped && <GroupsStep number={number} rf={rf} act={act} />}
      {rf.stage >= 3 && rf.placing_made && <PlaceStep number={number} rf={rf} act={act} />}
      {rf.stage === 4 && !rf.placing_made && <PlaceStep number={number} rf={rf} act={act} />}
    </>
  );
}

function IdsStep({ rf, onConfirm }: { rf: Refs; onConfirm: (picks: Record<string, string>) => void }) {
  const rows = rf.ids.rows;
  const [picks, setPicks] = useState<Record<string, string>>({});
  const odd = rows.filter((r) => r.status !== "found");
  const ok = rows.filter((r) => r.status === "found");
  const [open, setOpen] = useState(false);
  const ready = odd.filter((r) => r.status === "several").every((r) => picks[r.key]);
  return (
    <div className="ld-doc">
      <p className="muted">Each name's ids, looked up on the graph. {rf.names - rows.length} names have no ids; they come in step 2.</p>
      {odd.map((r) => (
        <div key={r.key} className="ld-step here">
          <div className="ld-line"><span className="ld-k">{r.type}</span><strong>{r.name}</strong><span className="muted ld-id">{r.id}</span></div>
          {r.status === "missing" ? <div className="ld-ai"><span className="warn">not on the graph</span> <span className="muted">· it goes on as a name in step 2</span></div>
            : <div className="ld-ai"><span className="warn">its ids hit several things:</span>
                <div className="ld-opts">{[...r.options, { key: "none", label: "none of them" }].map((o) => (
                  <label key={o.key}><input type="radio" name={`id-${r.key}`} checked={picks[r.key] === o.key}
                    onChange={() => setPicks({ ...picks, [r.key]: o.key })} /> {o.label}</label>))}</div></div>}
        </div>))}
      <p><button className="btn small" onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} Found ({ok.length})</button></p>
      {open && ok.map((r) => (
        <div key={r.key} className="ld-step done"><div className="ld-line"><span className="ld-k">{r.type}</span><strong>{r.name}</strong>
          <span className="muted ld-id">{r.id}</span></div><div className="ld-ai"><span className="ok">✓</span> {r.label}</div></div>))}
      <p><button className="btn primary" disabled={!ready} onClick={() => onConfirm(picks)}>These are right</button>
        <span className="muted"> {odd.length ? `${odd.length} to look at` : `all ${ok.length} found`}</span></p>
    </div>
  );
}

const names = (t: ThingV) => t.names.map((n) => n.name).join(" · ");

function GroupsStep({ number, rf, act }: { number: string; rf: Refs; act: (p: string, b: object) => void }) {
  const todo = rf.things.filter((t) => !t.agreed);
  const done = rf.things.filter((t) => t.agreed);
  const [cur, setCur] = useState<string | null>(todo[0]?.gkey || null);
  const [moving, setMoving] = useState<string[]>([]);
  const [to, setTo] = useState("new");
  const [open, setOpen] = useState(false);
  const [talk, setTalk] = useState<Record<string, Msg[]>>({});
  useEffect(() => { if (!todo.some((t) => t.gkey === cur)) setCur(todo[0]?.gkey || null); setMoving([]); }, [rf.to_confirm, rf.count]);
  const curT = rf.things.find((t) => t.gkey === cur);
  const row = (t: ThingV, here: boolean) => (
    <div key={t.gkey} className={`ld-step${here ? " here" : ""}${t.agreed ? " done" : ""}`} onClick={() => { setCur(t.gkey); setMoving([]); }}>
      <div className="ld-line"><span className="ld-k">{t.type}</span>
        {here ? <span>{t.names.map((n) => (
          <label key={n.key} className="ld-name"><input type="checkbox" checked={moving.includes(n.key)} onClick={(e) => e.stopPropagation()}
            onChange={() => setMoving(moving.includes(n.key) ? moving.filter((k) => k !== n.key) : [...moving, n.key])} /> {n.name}</label>))}</span>
          : <strong>{names(t)}</strong>}</div>
      <div className="ld-ai">{t.by_ids && <><span className="ok">✓</span> {t.by_ids.label} <span className="muted">· from ids</span> </>}
        {t.agreed ? <span className="muted">{t.agreed.by === "ids" ? "the same thing by their ids" : `confirmed by ${t.agreed.by}`}</span>
          : <><span className="muted">AI:</span> {t.names.length > 1 ? "one thing" : "a thing of its own"}{!t.sure && <span className="tag">not sure</span>}
            {t.why && <span className="muted ld-why"> · {t.why}</span>}</>}
        {here && !t.agreed && (moving.length ? (
          <div className="ld-btns" onClick={(e) => e.stopPropagation()}>Move {moving.length} to{" "}
            <select value={to} onChange={(e) => setTo(e.target.value)}>
              <option value="new">a thing of its own</option>
              {rf.things.filter((x) => x.gkey !== t.gkey).map((x) => <option key={x.gkey} value={x.gkey}>{x.type}: {names(x)}</option>)}
            </select>{" "}
            <button className="btn primary small" onClick={() => act("move", { keys: moving, to })}>Move</button>
            <button className="btn small" onClick={() => setMoving([])}>Cancel</button></div>
        ) : (
          <div className="ld-btns">
            <button className="btn primary small" onClick={(e) => { e.stopPropagation(); act("agree", { gkey: t.gkey }); }}>Agree</button>
            <span className="muted"> or tick names to move them </span>
            <button className="btn small" onClick={(e) => { e.stopPropagation(); const i = todo.indexOf(t); setCur(todo[(i + 1) % todo.length]?.gkey || null); }}>Move on</button>
          </div>))}
      </div>
    </div>);
  return (
    <div className="ld-cols">
      <div className="ld-doc">
        <p className="muted">The {rf.names} names as {rf.count} things. Confirm each, or move a name to another thing or off on its own.</p>
        {todo.map((t) => row(t, t.gkey === cur))}
        <p><button className="btn small" onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} Confirmed ({done.length})</button>
          {!open && <span className="muted"> {done.slice(0, 6).map(names).join(" · ")}{done.length > 6 ? " …" : ""}</span>}</p>
        {open && done.map((t) => row(t, false))}
      </div>
      {curT && <Chat key={curT.gkey} about={`${curT.type} "${curT.names[0].name}"`} msgs={talk[curT.gkey] || []}
        onMsgs={(m) => setTalk({ ...talk, [curT.gkey]: m })}
        ask={async (m) => (await post<{ reply: string }>(`/api/learn/${number}/refs/chat`, { gkey: curT.gkey, suggestion: null, messages: m })).reply} />}
    </div>
  );
}

function PlaceStep({ number, rf, act }: { number: string; rf: Refs; act: (p: string, b: object) => void }) {
  const todo = rf.things.filter((t) => !t.by_ids && !t.place);
  const done = rf.things.filter((t) => t.by_ids || t.place);
  const [cur, setCur] = useState<string | null>(todo[0]?.gkey || null);
  const [over, setOver] = useState<Record<string, TSug>>({});
  const [editing, setEditing] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [talk, setTalk] = useState<Record<string, Msg[]>>({});
  useEffect(() => { if (!todo.some((t) => t.gkey === cur)) setCur(todo[0]?.gkey || null); setEditing(null); }, [rf.to_place]);
  const sugOf = (t: ThingV) => over[t.gkey] || t.suggestion;
  const place = (t: ThingV, how: string, pick: string) => {
    const o = { ...over }; delete o[t.gkey]; setOver(o);
    act("place", { gkey: t.gkey, how, pick });
  };
  const curT = rf.things.find((t) => t.gkey === cur);
  const row = (t: ThingV, here: boolean) => {
    const s = sugOf(t);
    return (
      <div key={t.gkey} className={`ld-step${here ? " here" : ""}${t.by_ids || t.place ? " done" : ""}`} onClick={() => setCur(t.gkey)}>
        <div className="ld-line"><span className="ld-k">{t.type}</span><strong>{names(t)}</strong></div>
        <div className="ld-ai">
          {t.by_ids ? <><span className="ok">✓</span> {t.by_ids.label} <span className="muted">· from ids</span></>
            : t.place ? <><span className="ok">✓</span> {t.place.on} <span className="muted">· {t.place.decision === "agree" ? "agreed" : "changed"} by {t.place.by}</span>{" "}
                <button className="btn small" onClick={(e) => { e.stopPropagation(); setCur(t.gkey); setEditing(t.gkey); }}>change</button></>
            : s ? <><span className="muted">AI:</span> {s.pick ? s.choices.find((c) => c.key === s.pick)?.label : <span className="warn">? which is it</span>}
                {!s.sure && s.pick && <span className="tag">not sure</span>}{s.why && <span className="muted ld-why"> · {s.why}</span>}
                {over[t.gkey] && <span className="tag">changed in the chat</span>}</> : null}
          {(here || editing === t.gkey) && !t.by_ids && (editing === t.gkey
            ? <PickPlace t={t} s={s} onSave={(k) => place(t, "change", k)} onCancel={() => setEditing(null)} />
            : !t.place && <div className="ld-btns">
                <button className="btn primary small" disabled={!s?.pick} onClick={(e) => { e.stopPropagation(); place(t, over[t.gkey] ? "change" : "agree", s!.pick); }}>Agree</button>
                <button className="btn small" onClick={(e) => { e.stopPropagation(); setEditing(t.gkey); }}>Change</button>
                <button className="btn small" onClick={(e) => { e.stopPropagation(); const i = todo.indexOf(t); setCur(todo[(i + 1) % todo.length]?.gkey || null); }}>Move on</button>
              </div>)}
        </div>
      </div>);
  };
  return (
    <div className="ld-cols">
      <div className="ld-doc">
        <p className="muted">{todo.length ? "Where each thing its ids didn't place goes on the graph." : "Every thing is placed. Now the steps."}</p>
        {todo.map((t) => row(t, t.gkey === cur))}
        <p><button className="btn small" onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} Placed ({done.length})</button>
          {!open && <span className="muted"> {done.slice(0, 6).map((t) => t.names[0].name).join(" · ")}{done.length > 6 ? " …" : ""}</span>}</p>
        {open && done.map((t) => row(t, false))}
      </div>
      {curT && !curT.by_ids && <Chat key={curT.gkey} about={`${curT.type} "${curT.names[0].name}"`} msgs={talk[curT.gkey] || []}
        onMsgs={(m) => setTalk({ ...talk, [curT.gkey]: m })}
        ask={async (m) => {
          const r = await post<{ reply: string; suggestion: TSug | null }>(`/api/learn/${number}/refs/chat`,
            { gkey: curT.gkey, suggestion: sugOf(curT), messages: m });
          if (r.suggestion) setOver({ ...over, [curT.gkey]: r.suggestion });
          return r.reply;
        }} />}
    </div>
  );
}

function PickPlace({ t, s, onSave, onCancel }: { t: ThingV; s: TSug | null; onSave: (k: string) => void; onCancel: () => void }) {
  const opts = [...(s?.choices || [])];
  if (t.place && !opts.some((c) => c.key === t.place!.pick)) opts.unshift({ key: t.place.pick, label: t.place.on });
  for (const [k, l] of [["new", "new on the estate"], ["none", "not on the estate"]])
    if (!opts.some((c) => c.key === k)) opts.push({ key: k, label: l });
  const [pick, setPick] = useState(t.place?.pick || s?.pick || "");
  return (
    <div className="ld-change" onClick={(e) => e.stopPropagation()}>
      <div className="ld-opts">{opts.map((c) => (
        <label key={c.key}><input type="radio" name={`pl-${t.gkey}`} checked={pick === c.key} onChange={() => setPick(c.key)} /> {c.label || c.key}</label>))}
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
