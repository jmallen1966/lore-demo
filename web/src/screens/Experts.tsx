import { useEffect, useRef, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";
import type { Route } from "../main";
import { ArtefactViewer, type Focus } from "./ArtefactViewer";
import { STEPS } from "./HowItWorks";

// The Ask the experts tab (#/experts, step 4): an expert interview for one type. The document on the left, always the
// one being talked about, with buttons to switch to any other; the conversation on the right. A proposed change shows
// in place in the document, and the interviewer asks whether it is right: saying yes keeps that edit, it does not
// approve the document. Starting puts the guardrails and the playbook In review; at the end the expert approves them,
// or the interview pauses and resumes later (DESIGN.md, "The expert interview").

type Line = { who: "expert" | "interviewer"; text: string };
type Proposal = { artefact: string; identifier: string; now: string; proposed: string; reason: string };
type View = { id: string; expert: { name: string; role: string }; from: string; build: string;
  state: "open" | "paused" | "approved"; changes: (Proposal & { build: string })[]; conversation: Line[];
  focus: Omit<Focus, "n" | "change"> | null; pending: Proposal | null };
const NAME: Record<string, string> = { guardrails: "guardrails", playbook: "playbook" };
type Row = { id: string; label: string; sentence: string | null; count: number; builds: number };

const go = (hash: string) => { window.location.hash = hash; };

function TypeList() {
  const { data, error } = useData<{ types: Row[] }>("/api/catalogue", []);
  const ready = (data?.types || []).filter((t) => t.builds > 0);
  return (
    <>
      <h1>Ask the experts</h1>
      <p className="lede compact">{STEPS[3].line}</p>
      <ErrorNote error={error} />
      {data && (ready.length === 0 ? <p className="muted">No type has a playbook yet. Capture one on <a href="#/connect">Connect and capture</a>.</p> :
        <table className="small trtable">
          <thead><tr><th>Type</th><th className="num">Incidents</th><th className="num">Versions</th><th></th></tr></thead>
          <tbody>{ready.map((t) => (
            <tr key={t.id} className="trpick" onClick={() => go(`#/experts/${t.id}`)}>
              <td><strong>{t.label}</strong>{t.sentence && <div className="muted">{t.sentence}</div>}</td>
              <td className="num">{t.count}</td><td className="num">{t.builds}</td><td className="vrgo">›</td>
            </tr>))}</tbody>
        </table>)}
    </>
  );
}

function Interview({ gid }: { gid: string }) {
  const { data, error } = useData<{ current: View | null }>(`/api/interview/${encodeURIComponent(gid)}`, [gid]);
  const types = useData<{ types: Row[] }>("/api/catalogue", []);
  const [v, setV] = useState<View | null>(null);
  const people = useData<{ experts: { name: string; title: string }[] }>("/api/experts", []);
  const [who, setWho] = useState(-1);                // the expert picked from the list
  const me = people.data?.experts[who];
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [turn, setTurn] = useState(0);
  const [fixing, setFixing] = useState(false);       // the expert pressed Change it and is typing what it should say
  const end = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const take = (r: View | null) => { setV(r); setTurn((n) => n + 1); setFixing(false); };
  useEffect(() => { if (data) take(data.current); }, [data]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [v?.conversation.length, busy]);
  const label = types.data?.types.find((t) => t.id === gid)?.label;
  const proposal = v && v.state !== "approved" ? v.pending : null;
  const focus: Focus = { part: "playbook", ...(v?.focus || {}), build: v?.focus?.build || v?.build,
    change: proposal ? { now: proposal.now, proposed: proposal.proposed } : null, n: turn };
  if (proposal) Object.assign(focus, { part: proposal.artefact, identifier: proposal.identifier, mark: null });
  const act = async (fn: () => Promise<View>) => {
    setErr(null); setBusy(true);
    try { take(await fn()); } catch (e) { setErr(e); }
    setBusy(false);
  };
  const send = (t: string) => {
    if (!v || !t.trim()) return;
    setText("");
    setV({ ...v, conversation: [...v.conversation, { who: "expert", text: t }] });
    act(() => post<View>(`/api/interview/${encodeURIComponent(gid)}/${v.id}/say`, { text: fixing ? `Change it: ${t}` : t }));
  };
  const state = v?.state === "approved" ? "Approved" : v ? "In review" : "Draft";
  return (
    <>
      <a href="#/experts">← All types</a>
      <div className="vrtypehead">
        <h1 className="vrtitle">{label || "Ask the experts"}</h1>
        <span className={"vrlabel " + (v?.state === "approved" ? "approved" : v ? "in_review" : "draft")}>{state}</span>
      </div>
      <ErrorNote error={err || error} />
      <div className="xpgrid">
        <div className="xpside">
          <ArtefactViewer gid={gid} tick={v?.changes.length || 0} focus={v ? focus : undefined} pinned />
        </div>
        <div className="xpchat">
          {!data ? <p className="muted">Loading…</p> : !v ? <div className="xpstart">
            <p>An interviewer will walk you through what the records left out, one question at a time, and change the
              guardrails and the playbook as you confirm. Starting puts them In review.</p>
            <div className="controls">
              <select value={who} onChange={(e) => setWho(Number(e.target.value))} aria-label="Who you are">
                <option value={-1}>Who are you?</option>
                {(people.data?.experts || []).map((p, i) => <option key={i} value={i}>{p.name}, {p.title}</option>)}
              </select>
              <button className="btn primary" disabled={busy || !me}
                onClick={() => me && act(() => post<View>(`/api/interview/${encodeURIComponent(gid)}/start`, { name: me.name, role: me.title }))}>
                {busy ? "Starting…" : "Start the interview"}</button>
            </div>
          </div> : <>
            <div className="xplog">
              {v.conversation.map((l, i) => <div key={i} className={"xpmsg " + l.who}><span className="xpwho">{l.who === "expert" ? v.expert.name : "Interviewer"}</span>{l.text}</div>)}
              {proposal && <div className="xpprop">
                <div className="dlvsub">A change to the {NAME[proposal.artefact] || proposal.artefact}, shown on the left</div>
                <div className="muted">{proposal.reason}</div>
              </div>}
              {busy && <div className="xpmsg interviewer muted">…</div>}
              <div ref={end} />
            </div>
            {v.state === "approved" ? <p className="vrdone">Approved by {v.expert.name}. {v.changes.length} change{v.changes.length === 1 ? "" : "s"} made in this interview.</p> : <>
              {proposal && !fixing && <div className="controls">
                <button className="btn primary" disabled={busy} onClick={() => send("Yes, that's right.")}>Yes, that's right</button>
                <button className="btn" disabled={busy} onClick={() => { setFixing(true); setTimeout(() => box.current?.focus()); }}>Change it</button>
              </div>}
              <div className="xpinput">
                <textarea ref={box} rows={3} value={text} disabled={busy}
                  placeholder={fixing ? "What should it say?" : "Your answer…"}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }} />
                <div className="controls">
                  <button className="btn primary" disabled={busy || !text.trim()} onClick={() => send(text)}>Send</button>
                  <button className="btn small" disabled={busy} onClick={() => act(() => post<View>(`/api/interview/${encodeURIComponent(gid)}/${v.id}/pause`))}>Stop for now</button>
                  {v.state === "paused" && <span className="muted">Paused: send a message to carry on.</span>}
                  <span className="muted">{v.changes.length} change{v.changes.length === 1 ? "" : "s"} saved</span>
                </div>
              </div>
            </>}
          </>}
        </div>
      </div>
    </>
  );
}

export default function ExpertsScreen({ route }: { route: Route }) {
  const gid = route.rest[0] || "";
  return gid ? <Interview key={gid} gid={gid} /> : <TypeList />;
}
