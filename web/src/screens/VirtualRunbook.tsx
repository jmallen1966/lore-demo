import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote, Started, useData } from "../components";
import type { Route } from "../main";
import { ArtefactViewer } from "./ArtefactViewer";
import { STEPS as LORE_STEPS } from "./HowItWorks";
import { Md, when } from "./Md";

// The Connect and Capture tabs (DESIGN.md, "The catalogue"; "The virtual runbook", "On screen").
// Connect (#/connect; #/playbooks, #/runbook and #/types open it too): the live likeness slider regroups every
// incident (code, no model; nothing is saved) into a table of groups; choosing one captures it.
// Capture (#/capture/<id>, a page under Connect): one type, its incidents and the one button that writes its playbook (the summaries, the
// brief, the guardrails, the playbook and the audit, as one run, again only where something changed), and its
// runbook one artefact at a time (ArtefactViewer).

type Row = { id: string; name: string; label: string; sentence: string | null; count: number; selected: number;
  new: number; builds: number; shared: number; likeness: number };
type Inc = { number: string; opened_at: string; short_description: string; statement: string | null; folder: string };
// The base incident recommended by code (catalogue.shortlist): ranked complete, then typical start, then recent.
type Ranked = { incident: string; opened_at: string | null; sources: number; replayed: boolean; close_notes: boolean;
  stated_reasons: number; closeness: number | null; acts: number; narrative: string | null };
type Shortlist = { ranked: Ranked[]; shortlist: string[]; recommended: string | null };
type Expert = { name: string; title: string };

// One line of what made an incident rank where it did, in plain words.
const criteria = (r: Ranked) => [`${r.sources} of 4 sources`, r.close_notes ? "close notes" : "no close notes",
  `${r.stated_reasons} stated reason${r.stated_reasons === 1 ? "" : "s"}`,
  r.closeness === null ? null : `closeness ${r.closeness.toFixed(2)}`, r.opened_at ? `opened ${when(r.opened_at).slice(0, 10)}` : null]
  .filter(Boolean).join(" · ");
type Catalogue = { types: Row[]; unplaced: string[]; likeness: number; incidents: number;
  graph: { reachable: boolean; indexed?: number; error?: string }; unplaced_details: Record<string, Inc> };
type Proposal = { members: string[]; count: number; typical: string; scores: Record<string, number>;
  is?: { id: string; label: string } | null; overlaps?: { id: string; label: string; shared: number }[] };
type Found = { likeness: number; proposals: Proposal[]; alone?: string[]; of?: string; incidents: Record<string, Inc> };
type Fresh = { up_to_date: boolean; why: string };
type Job = { running: boolean; group: string | null; stage: string | null; error: string | null;
  result: { group: string; brief: string; brief_new: boolean; up_to_date: boolean; build: string; summarized: string[] } | null };
type RunbookData = { job: Job; fresh: Fresh | null };
type TypeDetail = { group: { id: string; label: string; sentence: string; folder: string; name: string; members: string[];
    selected: string[]; threshold: number; base?: { incident: string; chosen_by: string; chosen_at: string } };
  suggestions: { number: string; similarity: number }[]; scores: Record<string, number>; built: string[];
  shared: Record<string, string[]>; others: { id: string; label: string }[]; incidents: Record<string, Inc> };

// The flow's steps, and which one a progress message belongs to.
const STEPS = ["Saving the type", "Summarizing incidents", "Writing the brief", "Drafting guardrails", "Writing the playbook", "Auditing"];
const stepOf = (stage: string | null) => !stage ? -1 : stage.startsWith("saving") ? 0 : stage.startsWith("summarizing") ? 1
  : /brief|merging/.test(stage) ? 2 : stage.includes("gates") ? 3 : stage.includes("procedure") && stage.startsWith("writing") ? 4
  : stage.startsWith("auditing") ? 5 : -1;

function Progress({ job }: { job: Job }) {
  const at = stepOf(job.stage);
  return (
    <div className="vrprogress">
      {STEPS.map((s, i) => <span key={s} className={i < at ? "done" : i === at ? "now" : ""}>{s}{i === at && job.stage?.includes(" of ") ? ` (${job.stage.split(": ")[1]})` : ""}</span>)}
    </div>
  );
}

function Likeness({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  return (
    <span className="vrlike">
      <label>How alike</label>
      <span className="muted">broader</span>
      {/* 0.6 to 0.95: below it every incident is one group, above it each stands alone */}
      <input type="range" min={0.6} max={0.95} step={0.01} value={Math.min(0.95, Math.max(0.6, value))}
        onChange={(e) => onChange(Number(e.target.value))} />
      <span className="muted">tighter</span>
      <strong>{value.toFixed(2)}</strong>
    </span>
  );
}

// Groups of incidents, as found at a likeness: each one's size, how its most typical incident started and its
// incidents, and one action: Open a group that is already a type, or make it one (`acceptLabel`). A row can be chosen
// (`onSelect`), to show its runbook below.
function Proposals({ found, onAccept, onOpen, onSelect, selected, acceptLabel = "Accept as a type", rowOnly = false, busy }: {
  found: Found; onAccept: (p: Proposal) => void; onOpen?: (id: string) => void; onSelect?: (p: Proposal) => void;
  selected?: string; acceptLabel?: string; rowOnly?: boolean; busy: boolean }) {
  // An incident like no other at this likeness is a group of its own, a row like any other.
  const ones: Proposal[] = (found.alone || []).map((n) => ({ members: [n], count: 1, typical: n, scores: { [n]: 1 } } as Proposal));
  const rows = [...found.proposals, ...ones];
  if (!rows.length) return <p className="muted">No groups at this likeness.</p>;
  return (
    <table className="small grouptable trtable">
      <thead><tr><th className="num">Incidents</th><th>The most typical one</th><th>Incidents</th><th></th></tr></thead>
      <tbody>{rows.map((p) => {
        const key = p.members.join();
        return (
          <tr key={key} className={onSelect ? "trpick" + (selected === key ? " on" : "") : ""} onClick={() => onSelect?.(p)}>
            <td className="num">{p.count}</td>
            <td className="stmt">{p.is && <div><strong>{p.is.label}</strong></div>}
              <Started inc={found.incidents[p.typical]} /></td>
            <td><div className="vrchips">{p.members.map((m) => <span key={m} className="vrchip" title={found.incidents[m]?.short_description}>{m}</span>)}</div></td>
            {rowOnly ? <td className="vrgo" aria-hidden="true">›</td> : <td onClick={(e) => e.stopPropagation()}>{p.is
              ? (onOpen ? <button className="btn small" onClick={() => onOpen(p.is!.id)}>Open</button> : <span className="muted">a type</span>)
              : <>{p.overlaps && p.overlaps.length > 0 && <div className="muted">shares {p.overlaps.map((o) => `${o.shared} with ${o.label}`).join("; ")}</div>}
                <button className="btn small" disabled={busy} onClick={() => onAccept(p)}>{acceptLabel}</button></>}</td>}
          </tr>);
      })}
      </tbody>
    </table>
  );
}

const go = (hash: string) => { window.location.hash = hash; };

// The Connect tab: the live slider and the groups table. Choosing a group's row opens its Capture page; a group not
// yet a type opens unsaved, and is saved only when it is captured.
export function ConnectScreen() {
  const cat = useData<Catalogue>("/api/catalogue", []);
  const [likeness, setLikeness] = useState<number | null>(null);
  const [found, setFound] = useState<Found | null>(null);
  const [err, setErr] = useState<unknown>(null);
  useEffect(() => { if (cat.data && likeness === null) setLikeness(cat.data.likeness); }, [cat.data, likeness]);
  // The slider is live: every incident is regrouped as it moves (code, no model call; nothing is saved).
  useEffect(() => {
    if (likeness === null) return;
    let alive = true;
    const t = setTimeout(() => {
      post<Found>("/api/catalogue/find", { likeness, everything: true })
        .then((f) => { if (alive) { setFound(f); setErr(null); } })
        .catch((e) => { if (alive) { setFound(null); setErr(e); } });      // never leave the last answer showing
    }, 200);
    return () => { alive = false; clearTimeout(t); };
  }, [likeness]);
  const c = cat.data;
  // A group not yet a type opens unsaved; it is saved only when its playbook is written.
  const capture = (p: Proposal) =>
    go(`#/capture/new?likeness=${found!.likeness}&members=${encodeURIComponent(p.members.join(","))}`);
  return (
    <>
      <h1>Connect and capture</h1>
      <p className="lede compact">{LORE_STEPS[1].line} {LORE_STEPS[2].line}</p>
      <ErrorNote error={err || cat.error} />
      <section className="vrstage">
        <div className="controls">
          {likeness !== null && <Likeness value={likeness} onChange={setLikeness} />}
          {found && <span className="muted">{found.proposals.length} group{found.proposals.length === 1 ? "" : "s"}
            {found.alone && found.alone.length > 0 && <> · {found.alone.length} on {found.alone.length === 1 ? "its" : "their"} own</>}</span>}
          {c && c.types.length > 0 && <select className="groupsel" value="" onChange={(e) => e.target.value && go(`#/capture/${e.target.value}`)}>
            <option value="">Your types…</option>
            {c.types.map((x) => <option key={x.id} value={x.id}>{x.label} ({x.count}){x.builds ? "" : " · no playbook yet"}</option>)}
          </select>}
        </div>
        {found && <>
          <Proposals found={found} busy={false} rowOnly onOpen={(id) => go(`#/capture/${id}`)} onAccept={capture}
            onSelect={(p) => (p.is ? go(`#/capture/${p.is.id}`) : capture(p))} />
        </>}
      </section>
    </>
  );
}

// Capture, a page under Connect (#/capture/<id>): one type. Its name, with a menu for renaming, merging, splitting and the catalogue's upkeep; a bar
// with its incidents and the one button, Capture (or Up to date, with Capture again), and the run's progress;
// its incidents, folded until opened, to change which are included; and its runbook, one artefact at a time. With no
// type named, Connect.
export function CaptureScreen({ route }: { route: Route }) {
  const gid = route.rest[0] || route.params.get("group") || "";
  if (gid === "new") return <NewCapturePage members={(route.params.get("members") || "").split(",").filter(Boolean)}
    likeness={Number(route.params.get("likeness") || "0.5")} />;
  return gid ? <CapturePage key={gid} gid={gid} /> : <ConnectScreen />;
}

// A group found on Connect that is not a type yet: its incidents, ticked, and Capture, which saves it as a
// type (the model names it) and starts its playbook, then moves to its page. Nothing is saved until then.
function NewCapturePage({ members, likeness }: { members: string[]; likeness: number }) {
  const { data, error } = useData<{ incidents: Record<string, Inc>; scores: Record<string, number> }>(
    members.length ? `/api/catalogue/incidents?numbers=${encodeURIComponent(members.join(","))}` : null, [members.join()]);
  const [ticked, setTicked] = useState<Set<string>>(new Set(members));
  const [showIncidents, setShowIncidents] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const short = useData<Shortlist>(members.length ? `/api/catalogue/shortlist?numbers=${encodeURIComponent(members.join(","))}` : null,
    [members.join()]);
  const people = useData<{ experts: Expert[] }>("/api/experts", []);
  const [base, setBase] = useState("");
  const [who, setWho] = useState(-1);                 // the expert choosing the base
  useEffect(() => { if (short.data && !base) setBase(short.data.recommended || ""); }, [short.data]);
  if (!members.length) return <><a href="#/connect">← All groups</a><p className="muted">Choose a group on Connect.</p></>;
  const flip = (n: string) => setTicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const picked = members.filter((n) => ticked.has(n));
  const typical = data ? [...members].sort((a, b) => (data.scores[b] ?? 0) - (data.scores[a] ?? 0))[0] : undefined;
  const me = people.data?.experts[who];
  const save = async () => {                         // the group, its base and who chose it; nothing is run
    if (!me) return;
    setErr(null); setBusy(true);
    try {
      const t = await post<{ id: string }>("/api/catalogue/accept",
        { members, likeness, base, chosen_by: `${me.name}, ${me.title}`, selected: picked });
      go(`#/capture/${t.id}`);
    } catch (e) { setErr(e); setBusy(false); }
  };
  const rows = short.data?.ranked || [];
  const listed = rows.filter((r) => short.data!.shortlist.includes(r.incident));
  const others = rows.filter((r) => !short.data!.shortlist.includes(r.incident) && ticked.has(r.incident));
  return (
    <>
      <a href="#/connect">← All groups</a>
      <ErrorNote error={err || error} />
      <div className="vrtypehead"><h1 className="vrtitle">A new group</h1></div>
      <div className="vrbar">
        <span><strong>{picked.length}</strong> incident{picked.length === 1 ? "" : "s"} · base <strong>{base || "none"}</strong></span>
        <select value={who} onChange={(e) => setWho(Number(e.target.value))} aria-label="Who is choosing">
          <option value={-1}>Chosen by…</option>
          {(people.data?.experts || []).map((p, i) => <option key={i} value={i}>{p.name}, {p.title}</option>)}
        </select>
        <button className="btn primary" disabled={busy || !picked.length || !base || !ticked.has(base) || !me} onClick={save}>
          {busy ? "Saving…" : "Save the group"}</button>
        <span className="muted">Saves the group, its base and who chose it.</span>
      </div>
      {data && typical && <div className="groupsentence"><Started inc={data.incidents[typical]} /></div>}
      <h3>Choose the base incident</h3>
      <p className="muted compact">The runbook is built from one incident, then checked against the rest. Lore
        recommends the most complete, most typical and most recent; the expert chooses.</p>
      <ErrorNote error={short.error || people.error} />
      {!short.data ? <p className="muted">Loading…</p> : <div className="basepick">
        {listed.map((r, i) => (
          <label key={r.incident} className={"basecard" + (base === r.incident ? " on" : "") + (ticked.has(r.incident) ? "" : " off")}>
            <div className="basehead">
              <input type="radio" name="base" checked={base === r.incident} disabled={!ticked.has(r.incident)}
                onChange={() => setBase(r.incident)} />
              <strong>{r.incident}</strong>{i === 0 && <span className="vrlabel approved">Recommended</span>}
              <span className="muted">{criteria(r)}</span>
            </div>
            {r.narrative ? <Md text={r.narrative} /> : <p className="muted">Not replayed yet.</p>}
          </label>))}
        {others.length > 0 && <div className="controls">
          <span className="muted">Or another incident:</span>
          <select value={others.some((r) => r.incident === base) ? base : ""} onChange={(e) => e.target.value && setBase(e.target.value)}>
            <option value="">Choose…</option>
            {others.map((r) => <option key={r.incident} value={r.incident}>{r.incident} · {criteria(r)}</option>)}
          </select>
        </div>}
      </div>}
      <div className="controls">
        <button className="btn small" onClick={() => setShowIncidents(!showIncidents)}>{showIncidents ? "Hide the incidents" : "Show the incidents"}</button>
      </div>
      {showIncidents && data && <table className="small grouptable">
        <thead><tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th>
          <th className="num" title="How close the incident is to the group's centre">Closeness</th></tr></thead>
        <tbody>{members.map((n) => {
          const i = data.incidents[n];
          return (
            <tr key={n}>
              <td><input type="checkbox" checked={ticked.has(n)} onChange={() => flip(n)} /></td>
              <td><a href={`#/lake?prefix=${encodeURIComponent(i?.folder || `incidents/${n}/`)}`}>{n}</a></td>
              <td>{i?.opened_at && when(i.opened_at)}</td><td>{i?.short_description}</td>
              <td className="num">{data.scores[n] === undefined ? "–" : data.scores[n].toFixed(2)}</td>
            </tr>);
        })}</tbody>
      </table>}
    </>
  );
}

// The group's runbook (runbook.json, shown as people read it): its base incident genericized when the group was saved. Shown while it
// is being written, then as the human runbook, with what was left out of the base for a person to confirm.
type RunbookStatus = { running: boolean; error: string | null; base: string | null; made_at: string | null; model: string | null;
  checks: { steps: number; left_out: number[]; names_left: string[]; clock_times: string[] } | null; text: string | null };

function GroupRunbook({ gid }: { gid: string }) {
  const [st, setSt] = useState<RunbookStatus | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const load = async () => { try { setSt(await get<RunbookStatus>(`/api/catalogue/${encodeURIComponent(gid)}/runbook`)); } catch (e) { setErr(e); } };
  useEffect(() => { load(); }, [gid]);
  useEffect(() => {
    if (!st?.running) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [st?.running]);
  const again = async () => { setErr(null); try { setSt(await post<RunbookStatus>(`/api/catalogue/${encodeURIComponent(gid)}/runbook`)); } catch (e) { setErr(e); } };
  if (!st) return <ErrorNote error={err} />;
  return (
    <section className="grouprunbook">
      <h3>Runbook</h3>
      <ErrorNote error={err} />
      {st.running ? <p className="muted">Writing the runbook from the base incident… (a minute or two)</p>
        : st.error ? <p className="warn">The runbook was not written: {st.error} <button className="btn small" onClick={again}>Write it again</button></p>
        : !st.text ? <p className="muted">No runbook yet. <button className="btn small" onClick={again}>Write it from the base</button></p>
        : <>
          <p className="muted">From base incident {st.base}{st.made_at ? `, written ${when(st.made_at)}` : ""} by {st.model}
            {st.checks && <> · {st.checks.steps} steps · {st.checks.left_out.length} acts of the base left out
              {st.checks.names_left.length > 0 && <span className="warn"> · names left: {st.checks.names_left.join(", ")}</span>}</>}</p>
          <Md text={st.text} />
          {st.checks && st.checks.left_out.length > 0 && <p className="muted">Left out of the base (chatter and bookkeeping, to confirm):{" "}
            {st.checks.left_out.map((n) => `#${n}`).join(", ")}</p>}
        </>}
    </section>
  );
}

function CapturePage({ gid }: { gid: string }) {
  const [tick, setTick] = useState(0);
  const cat = useData<Catalogue>("/api/catalogue", [tick]);
  const { data, error } = useData<TypeDetail>(`/api/runbook/${encodeURIComponent(gid)}/group`, [tick]);
  const [run, setRun] = useState<RunbookData | null>(null);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [showIncidents, setShowIncidents] = useState(false);
  const [menu, setMenu] = useState(false);
  const [doing, setDoing] = useState<"" | "rename" | "merge" | "split">("");
  const [naming, setNaming] = useState("");
  const [into, setInto] = useState("");
  const [splitAt, setSplitAt] = useState(0.6);
  const [parts, setParts] = useState<Found | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const loadRun = async () => {
    try { setRun(await get<RunbookData>(`/api/runbook?group=${encodeURIComponent(gid)}`)); } catch (e) { setErr(e); }
  };
  useEffect(() => { loadRun(); }, [tick]);
  useEffect(() => { if (data) setTicked(new Set(data.group.selected)); }, [data]);
  const running = !!run?.job.running;
  const wasRunning = useRef(false);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(loadRun, 2500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  useEffect(() => {   // when the run ends, refresh the type and its runbook
    if (wasRunning.current && !running) setTick((t) => t + 1);
    wasRunning.current = running;
  }, [running]);
  const refresh = () => setTick((t) => t + 1);
  const act = async (fn: () => Promise<unknown>, after?: () => void) => {
    setErr(null); setBusy(true);
    try { await fn(); after?.(); } catch (e) { setErr(e); }
    setBusy(false);
  };
  const exists = cat.data?.types.some((t) => t.id === gid);
  if (error || (cat.data && !exists)) return <>
    <a href="#/connect">← All groups</a>
    {error ? <ErrorNote error={error} /> : <p className="muted">No such type (it may have been merged or split).</p>}
  </>;
  if (!data) return <p className="muted">Loading…</p>;
  const g = data.group;
  const rows = [...g.members.map((n) => ({ n, isNew: false })), ...data.suggestions.map((s) => ({ n: s.number, isNew: true }))];
  const built = new Set(data.built);
  const was = new Set(g.selected);
  const changed = ticked.size !== was.size || [...ticked].some((n) => !was.has(n));
  const newCount = [...ticked].filter((n) => !built.has(n)).length;
  const flip = (n: string) => setTicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const picked = rows.map((r) => r.n).filter((n) => ticked.has(n));
  const score = (n: string) => data.scores[n] ?? data.suggestions.find((s) => s.number === n)?.similarity;
  const fresh = run?.fresh;
  const job = run?.job;
  const mine = !!(job && (job.running || job.result || job.error) && job.group === gid);
  const write = (rebuild = false) => act(async () => { await post("/api/runbook/flow", { group: gid, selected: picked, rebuild }); await loadRun(); });
  const pick = (d: typeof doing) => { setMenu(false); setDoing(d); setParts(null); if (d === "rename") setNaming(g.label);
    if (d === "split") setSplitAt(Math.min(1, Math.round((g.threshold + 0.1) * 20) / 20)); };

  return (
    <>
      <a href="#/connect">← All groups</a>
      <ErrorNote error={err} />
      <div className="vrtypehead">
        <h1 className="vrtitle">{g.label}</h1>
        <span className="vrmenuwrap">
          <button className="btn small" aria-expanded={menu} aria-label="More" onClick={() => setMenu(!menu)}>⋯</button>
          {menu && <div className="vrmenu" role="menu">
            <button role="menuitem" onClick={() => pick("rename")}>Rename</button>
            {data.others.length > 0 && <button role="menuitem" onClick={() => pick("merge")}>Merge another type into this one</button>}
            <button role="menuitem" onClick={() => pick("split")}>Split</button>
            <button role="menuitem" disabled={busy} onClick={() => { setMenu(false); act(() => post("/api/catalogue/place"), refresh); }}>Place incidents in types</button>
            <button role="menuitem" disabled={busy || !cat.data?.graph.reachable} onClick={() => { setMenu(false); act(() => post("/api/catalogue/rebuild-index"), refresh); }}>Rebuild index</button>
          </div>}
        </span>
        <a className="muted" href={`#/lake?prefix=${encodeURIComponent(g.folder)}`}>its folder</a>
        {data.built.length > 0 && <a className="btn small" href={`#/experts/${gid}`}>Ask the experts</a>}
      </div>
      {g.sentence && <p className="groupsentence">{g.sentence}</p>}
      {g.base && <p className="muted">Base incident <strong>{g.base.incident}</strong>, chosen by {g.base.chosen_by} on {when(g.base.chosen_at).slice(0, 10)}</p>}
      {g.base && <GroupRunbook gid={gid} />}

      {doing === "rename" && <div className="controls">
        <input className="vrname" value={naming} onChange={(e) => setNaming(e.target.value)} autoFocus />
        <button className="btn small" disabled={busy || !naming.trim()} onClick={() => act(
          () => post(`/api/catalogue/${encodeURIComponent(gid)}/rename`, { label: naming }), () => { setDoing(""); refresh(); })}>Save</button>
        <button className="btn small" onClick={() => setDoing("")}>Cancel</button>
      </div>}
      {doing === "merge" && <div className="controls">
        <select value={into} onChange={(e) => setInto(e.target.value)}>
          <option value="">Merge which type into this one?</option>
          {data.others.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        <button className="btn small" disabled={busy || !into} onClick={() => act(
          () => post("/api/catalogue/merge", { into: gid, other: into }), () => { setInto(""); setDoing(""); refresh(); })}>Merge</button>
        <button className="btn small" onClick={() => setDoing("")}>Cancel</button>
      </div>}
      {doing === "split" && <>
        <div className="controls">
          <Likeness value={splitAt} onChange={setSplitAt} />
          <button className="btn small" disabled={busy} onClick={() => act(async () =>
            setParts(await post<Found>(`/api/catalogue/${encodeURIComponent(gid)}/split`, { likeness: splitAt })))}>Find the types inside</button>
          <button className="btn small" onClick={() => { setDoing(""); setParts(null); }}>Cancel</button>
        </div>
        {parts && <Proposals found={parts} busy={busy} onAccept={(p) => act(
          () => post("/api/catalogue/accept", { members: p.members, likeness: parts.likeness, split_from: gid }),
          () => { setParts(null); setDoing(""); refresh(); })} />}
      </>}

      <div className="vrbar">
        <span><strong>{ticked.size}</strong> incident{ticked.size === 1 ? "" : "s"}{newCount > 0 && <> · <span className="vrnewcount">{newCount} new</span></>}</span>
        {!changed && fresh?.up_to_date ? <>
          <span className="vruptodate">Up to date</span>
          <button className="btn small" disabled={running} onClick={() => write(true)}>Capture again</button>
        </> : <>
          <button className="btn primary" disabled={running || !ticked.size} onClick={() => write()}>Capture</button>
          <span className="muted">{changed ? "the incidents have changed" : fresh?.why}</span>
        </>}
        {running && !mine && <span className="muted">another playbook is being written</span>}
      </div>
      {mine && job && (job.running ? <Progress job={job} />
        : job.error ? <div className="warn">{job.error}</div>
        : job.result && <div className="vrdone">{job.result.up_to_date
          ? <>Already up to date: nothing was written.</>
          : <>Written {job.result.build}{job.result.brief_new ? ", with a new brief" : ", from the same brief"}
            {job.result.summarized.length > 0 && <>; {job.result.summarized.length} incident{job.result.summarized.length === 1 ? "" : "s"} summarized</>}.</>}</div>)}

      <div className="controls">
        <button className="btn small" onClick={() => setShowIncidents(!showIncidents)}>{showIncidents ? "Hide the incidents" : "Show the incidents"}</button>
        <span className="muted">{g.members.length} in the type{data.suggestions.length > 0 && <> · {data.suggestions.length} could join</>}</span>
      </div>
      {showIncidents && <table className="small grouptable">
        <thead><tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th>
          <th className="num" title="How close the incident is to the type's centre">Closeness</th><th>Last playbook</th><th>Also in</th></tr></thead>
        <tbody>{rows.map(({ n, isNew }) => {
          const i = data.incidents[n];
          const sc = score(n);
          return (
            <tr key={n} className={isNew || !built.has(n) ? "vrnew" : ""}>
              <td><input type="checkbox" checked={ticked.has(n)} onChange={() => flip(n)} /></td>
              <td><a href={`#/lake?prefix=${encodeURIComponent(i?.folder || `incidents/${n}/`)}`}>{n}</a></td>
              <td>{i?.opened_at && when(i.opened_at)}</td><td>{i?.short_description}</td>
              <td className="num">{sc === undefined ? "–" : sc.toFixed(2)}</td>
              <td>{built.has(n) ? <span className="muted">in it</span> : <span className="vrnewtag">{isNew ? "could join" : "new"}</span>}</td>
              <td className="muted">{(data.shared[n] || []).join(", ")}</td>
            </tr>);
        })}</tbody>
      </table>}

      <section className="vrstage">
        <ArtefactViewer gid={gid} tick={tick} />
      </section>
    </>
  );
}
