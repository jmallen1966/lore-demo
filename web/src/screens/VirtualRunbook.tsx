import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote, useData } from "../components";
import type { Route } from "../main";
import { when } from "./Md";

// The Virtual runbook tab (#/runbook; #/types opens it too). At the top, the incident-type catalogue: every kind of
// incident Lore has found, one row each, with its incidents, how many are new since its last build, its builds and
// how many incidents it shares with other types. Lore finds new types among the incidents no type holds (code, no
// model; a person accepts each), and places incidents in every type they are close to. Opening a type shows its
// incidents; from there a person renames it, merges another type into it, splits it, and builds its virtual
// runbook: one run that writes the summaries, the brief, the guardrails, the playbook and the audit, again only
// where something changed. (The viewer for the builds is set aside while this is settled; it is in commit 1a91ef4.)

type Row = { id: string; name: string; label: string; sentence: string | null; count: number; selected: number;
  new: number; builds: number; shared: number; likeness: number };
type Inc = { number: string; opened_at: string; short_description: string; statement: string | null; folder: string };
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
    selected: string[]; threshold: number };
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
      <input type="range" min={0} max={1} step={0.05} value={value} onChange={(e) => onChange(Number(e.target.value))} />
      <span className="muted">tighter</span>
      <strong>{value.toFixed(2)}</strong>
    </span>
  );
}

// Proposed types, each accepted by a person: its size, its most typical incident's statement and its incidents.
function Proposals({ found, onAccept, onOpen, busy }: { found: Found; onAccept: (p: Proposal) => void;
  onOpen?: (id: string) => void; busy: boolean }) {
  if (!found.proposals.length) return <p className="muted">No groups at this likeness.</p>;
  return (
    <table className="small grouptable">
      <thead><tr><th className="num">Incidents</th><th>How the most typical one started</th><th>Incidents</th><th></th></tr></thead>
      <tbody>{found.proposals.map((p) => (
        <tr key={p.members.join()}>
          <td className="num">{p.count}</td>
          <td className="stmt">{found.incidents[p.typical]?.statement || found.incidents[p.typical]?.short_description}</td>
          <td className="vrchips">{p.members.map((m) => <span key={m} className="vrchip" title={found.incidents[m]?.short_description}>{m}</span>)}</td>
          <td>{p.is
            ? <span className="vrmatch">This is <strong>{p.is.label}</strong>{onOpen && <> <button className="btn small" onClick={() => onOpen(p.is!.id)}>Open</button></>}</span>
            : <>{p.overlaps && p.overlaps.length > 0 && <div className="muted">shares {p.overlaps.map((o) => `${o.shared} with ${o.label}`).join("; ")}</div>}
              <button className="btn small" disabled={busy} onClick={() => onAccept(p)}>Accept as a type</button></>}</td>
        </tr>))}</tbody>
    </table>
  );
}

// One type, opened: rename, merge, split; its incidents (closeness, in the newest build or new, other types it is
// also in) and those that could join; and the one button that builds its virtual runbook.
function TypePanel({ gid, fresh, running, tick, onStart, onChanged }: { gid: string; fresh: Fresh | null; running: boolean;
  tick: number; onStart: (s: { group: string; selected: string[]; rebuild?: boolean }) => void; onChanged: () => void }) {
  const { data, error, reload } = useData<TypeDetail>(`/api/runbook/${encodeURIComponent(gid)}/group`, [gid, tick]);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [naming, setNaming] = useState<string | null>(null);
  const [into, setInto] = useState("");
  const [splitAt, setSplitAt] = useState<number | null>(null);
  const [parts, setParts] = useState<Found | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setTicked(new Set(data.group.selected)); }, [data]);
  useEffect(() => { setNaming(null); setInto(""); setSplitAt(null); setParts(null); }, [gid]);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <p className="muted">Loading…</p>;
  const g = data.group;
  const act = async (fn: () => Promise<unknown>, after?: () => void) => {
    setErr(null); setBusy(true);
    try { await fn(); after?.(); } catch (e) { setErr(e); }
    setBusy(false);
  };
  const rows = [...g.members.map((n) => ({ n, isNew: false })), ...data.suggestions.map((s) => ({ n: s.number, isNew: true }))];
  const was = new Set(g.selected);
  const changed = ticked.size !== was.size || [...ticked].some((n) => !was.has(n));
  const flip = (n: string) => setTicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const picked = rows.map((r) => r.n).filter((n) => ticked.has(n));
  const built = new Set(data.built);
  const score = (n: string) => data.scores[n] ?? data.suggestions.find((s) => s.number === n)?.similarity;
  return (
    <div className="vrtype">
      <ErrorNote error={err} />
      <div className="vrtypehead">
        {naming === null ? <>
          <h2 className="vrh">{g.label}</h2>
          <button className="btn small" onClick={() => setNaming(g.label)}>Rename</button>
        </> : <>
          <input className="vrname" value={naming} onChange={(e) => setNaming(e.target.value)} autoFocus />
          <button className="btn small" disabled={busy || !naming.trim()} onClick={() => act(
            () => post(`/api/catalogue/${encodeURIComponent(gid)}/rename`, { label: naming }), () => { setNaming(null); reload(); onChanged(); })}>Save</button>
          <button className="btn small" onClick={() => setNaming(null)}>Cancel</button>
        </>}
        <a href={`#/lake?prefix=${encodeURIComponent(g.folder)}`}>its folder</a>
      </div>
      {g.sentence && <p className="groupsentence">{g.sentence}</p>}

      <div className="controls">
        {data.others.length > 0 && <>
          <select value={into} onChange={(e) => setInto(e.target.value)}>
            <option value="">Merge another type into this one…</option>
            {data.others.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
          </select>
          <button className="btn small" disabled={busy || !into} onClick={() => act(
            () => post("/api/catalogue/merge", { into: gid, other: into }), () => { setInto(""); reload(); onChanged(); })}>Merge</button>
        </>}
        {splitAt === null
          ? <button className="btn small" onClick={() => setSplitAt(Math.min(1, Math.round((g.threshold + 0.1) * 20) / 20))}>Split…</button>
          : <>
            <Likeness value={splitAt} onChange={setSplitAt} />
            <button className="btn small" disabled={busy} onClick={() => act(async () =>
              setParts(await post<Found>(`/api/catalogue/${encodeURIComponent(gid)}/split`, { likeness: splitAt })))}>Find the types inside</button>
            <button className="btn small" onClick={() => { setSplitAt(null); setParts(null); }}>Cancel</button>
          </>}
      </div>
      {parts && <Proposals found={parts} busy={busy} onAccept={(p) => act(
        () => post("/api/catalogue/accept", { members: p.members, likeness: parts.likeness, split_from: gid }),
        () => { setParts(null); setSplitAt(null); reload(); onChanged(); })} />}

      <table className="small grouptable">
        <thead>
          <tr className="tablebar"><th colSpan={7}>
            <div className="controls">
              <span>{ticked.size} of {rows.length} incident{rows.length === 1 ? "" : "s"} in the runbook</span>
              {!changed && fresh?.up_to_date ? <>
                <span className="vruptodate">Up to date</span>
                <span className="muted">{fresh.why}</span>
                <button className="btn small" disabled={running} onClick={() => onStart({ group: gid, selected: picked, rebuild: true })}>Rebuild anyway</button>
              </> : <>
                <button className="btn primary" disabled={running || !ticked.size} onClick={() => onStart({ group: gid, selected: picked })}>
                  Build virtual runbook ({ticked.size})</button>
                <span className="muted">{changed ? "the incidents have changed" : fresh?.why}</span>
              </>}
              {running && <span className="muted">a build is running</span>}
            </div>
          </th></tr>
          <tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th>
            <th className="num" title="How close the incident is to the type's centre">Closeness</th><th>Newest build</th><th>Also in</th></tr>
        </thead>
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
      </table>
    </div>
  );
}

export default function VirtualRunbookScreen({ route }: { route: Route }) {
  const [open, setOpen] = useState(route.params.get("group") || "");   // the type opened
  const [tick, setTick] = useState(0);
  const cat = useData<Catalogue>("/api/catalogue", [tick]);
  const [likeness, setLikeness] = useState<number | null>(null);
  const [found, setFound] = useState<Found | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [run, setRun] = useState<RunbookData | null>(null);
  const cur = useRef(open);
  const loadRun = async () => {
    const id = cur.current;
    try {
      const d = await get<RunbookData>(`/api/runbook${id ? `?group=${encodeURIComponent(id)}` : ""}`);
      if (id === cur.current) setRun(d);
    } catch (e) { setErr(e); }
  };
  useEffect(() => { cur.current = open; loadRun(); }, [open, tick]);
  useEffect(() => { if (cat.data && likeness === null) setLikeness(cat.data.likeness); }, [cat.data, likeness]);
  // The slider is live: every incident is regrouped as it moves (code, no model call; nothing is saved).
  useEffect(() => {
    if (likeness === null) return;
    let alive = true;
    const t = setTimeout(() => {
      post<Found>("/api/catalogue/find", { likeness, everything: true }).then((f) => alive && setFound(f)).catch((e) => alive && setErr(e));
    }, 200);
    return () => { alive = false; clearTimeout(t); };
  }, [likeness, tick]);
  const running = !!run?.job.running;
  const wasRunning = useRef(false);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(loadRun, 2500);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  useEffect(() => {   // when the build ends, refresh the catalogue and the type
    if (wasRunning.current && !running) setTick((t) => t + 1);
    wasRunning.current = running;
  }, [running]);

  const act = async (name: string, fn: () => Promise<unknown>) => {
    setErr(null); setBusy(name);
    try { await fn(); } catch (e) { setErr(e); }
    setBusy(null);
  };
  const start = (s: { group: string; selected: string[]; rebuild?: boolean }) => act("build", async () => {
    await post("/api/runbook/flow", s);
    await loadRun();
  });
  const refresh = () => setTick((t) => t + 1);
  const c = cat.data;
  const job = run?.job;
  const mine = !!(job && (job.running || job.result || job.error) && job.group === open);

  return (
    <>
      <h1>Virtual runbook</h1>
      <p className="lede compact">Every kind of incident Lore has found in your history. Open a type to review its incidents
        and build its virtual runbook.</p>
      <ErrorNote error={err || cat.error} />

      <section className="vrstage">
        <div className="controls">
          <h2 className="vrh">Incident types</h2>
          {c && <span className="muted">{c.incidents} incidents · {c.types.length} type{c.types.length === 1 ? "" : "s"} ·{" "}
            {c.unplaced.length} not in a type</span>}
          <button className="btn small" disabled={!!busy} title="Add every incident to every type it is close enough to"
            onClick={() => act("place", async () => { await post("/api/catalogue/place"); refresh(); })}>
            {busy === "place" ? "Placing…" : "Place incidents"}</button>
          <button className="btn small" disabled={!!busy || !c?.graph.reachable} title="Rewrite every incident and type in the graph from the Machine Data Lake"
            onClick={() => act("index", async () => { await post("/api/catalogue/rebuild-index"); refresh(); })}>
            {busy === "index" ? "Rebuilding…" : "Rebuild index"}</button>
          {c && !c.graph.reachable && <span className="warn">The graph database is unreachable: {c.graph.error}</span>}
        </div>

        {likeness !== null && <div className="vrfind">
          <div className="controls">
            <strong>How your incidents group</strong>
            <Likeness value={likeness} onChange={setLikeness} />
            {found && <span className="muted">{found.proposals.length} group{found.proposals.length === 1 ? "" : "s"}
              {found.alone && found.alone.length > 0 && <> · {found.alone.length} on {found.alone.length === 1 ? "its" : "their"} own</>}</span>}
          </div>
          {found && <>
            <Proposals found={found} busy={!!busy} onOpen={setOpen} onAccept={(p) => act("accept", async () => {
              const t = await post<{ id: string }>("/api/catalogue/accept", { members: p.members, likeness: found.likeness });
              setOpen(t.id); refresh();
            })} />
            {found.alone && found.alone.length > 0 && <p className="muted">Close to no other incident at this likeness:{" "}
              {found.alone.join(", ")}.</p>}
          </>}
        </div>}

        {c && (c.types.length === 0 ? <p className="muted">No types yet. Find new types to start.</p> :
          <table className="small trtable">
            <thead><tr><th>Type</th><th className="num">Incidents</th><th className="num">New since last build</th>
              <th>Runbook</th><th className="num" title="Incidents this type shares with other types">Shared</th></tr></thead>
            <tbody>{c.types.map((t) => (
              <tr key={t.id} className={"trpick" + (open === t.id ? " on" : "")} onClick={() => setOpen(open === t.id ? "" : t.id)}>
                <td><strong>{t.label}</strong>{t.sentence && <div className="muted">{t.sentence}</div>}</td>
                <td className="num">{t.count}</td>
                <td className={"num" + (t.new ? " vrnewcount" : "")}>{t.new}</td>
                <td>{t.builds ? `${t.builds} build${t.builds === 1 ? "" : "s"}` : <span className="muted">none yet</span>}</td>
                <td className="num">{t.shared || ""}</td>
              </tr>))}</tbody>
          </table>)}
      </section>

      {open && c?.types.some((t) => t.id === open) && <section className="vrstage">
        <TypePanel gid={open} fresh={run?.fresh || null} running={running} tick={tick} onStart={start} onChanged={refresh} />
        {mine && job && (job.running ? <Progress job={job} />
          : job.error ? <div className="warn">{job.error}</div>
          : job.result && <div className="vrdone">{job.result.up_to_date
            ? <>Already up to date: nothing was written.</>
            : <>Built {job.result.build}{job.result.brief_new ? ", with a new brief" : ", from the same brief"}
              {job.result.summarized.length > 0 && <>; {job.result.summarized.length} incident{job.result.summarized.length === 1 ? "" : "s"} summarized</>}.</>}</div>)}
      </section>}
    </>
  );
}
