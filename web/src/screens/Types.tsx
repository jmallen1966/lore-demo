import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote } from "../components";

// Incident types (DESIGN.md, "Ingest", 2): a likeness slider groups incidents that started alike; a dropdown of the
// groups, each labelled with a summarized trigger statement; the chosen group's incidents below. Only the group a
// person chooses is saved.

type Link = { a: string; b: string; similarity: number };
type Group = { key: string; members: string[]; count: number; typical: string; scores: Record<string, number | null>;
  label: string; sentence: string; summarized: boolean;
  links: Link[]; closest: number | null };
type Chosen = { id: string; label?: string; summary: string; members: string[]; count: number; threshold: number; chosen_at: string };
type Inc = { number: string; opened_at: string; short_description: string; statement: string | null; signature: string | null;
  summarized: boolean;
  folder: string };
type Data = { threshold: number; groups: Group[]; chosen: Chosen | null; incidents: Record<string, Inc>;
  graph: { reachable: boolean; indexed?: number; error?: string; name: string } };

const when = (iso: string) => iso.slice(0, 16).replace("T", " ");
const same = (a: string[], b: string[]) => a.length === b.length && [...a].sort().join() === [...b].sort().join();

export default function TypesScreen() {
  const [data, setData] = useState<Data | null>(null);
  const [threshold, setThreshold] = useState<number | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [summarizing, setSummarizing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [note, setNote] = useState<string | null>(null);
  const seq = useRef(0);

  // Groups at a likeness: instant. Then fill in the summaries the groups still lack.
  const load = async (t: number | null) => {
    const n = ++seq.current;
    setErr(null);
    try {
      const d = await get<Data>(`/api/types${t === null ? "" : `?threshold=${t}`}`);
      if (n !== seq.current) return;
      setData(d);
      if (t === null) setThreshold(d.threshold);
      if (d.groups.some((g) => !g.summarized)) {
        setSummarizing(true);
        const s = await post<{ groups: Group[] }>("/api/types/summaries", { threshold: d.threshold });
        if (n === seq.current) setData({ ...d, groups: s.groups });
        setSummarizing(false);
      }
    } catch (e) { setErr(e); setSummarizing(false); }
  };
  useEffect(() => { load(null); }, []);
  useEffect(() => {
    if (threshold === null || data === null || threshold === data.threshold) return;
    const t = setTimeout(() => load(threshold), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threshold]);
  // Nothing is selected until a person picks a group; a regroup that removes the picked group clears it.
  useEffect(() => {
    if (data && selected && !data.groups.find((g) => g.key === selected)) setSelected("");
  }, [data, selected]);
  // Picking a group ticks all its incidents.
  useEffect(() => {
    const grp = data?.groups.find((g) => g.key === selected);
    setTicked(new Set(grp ? grp.members : []));
    setNote(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);
  const tick = (m: string) => setTicked((p) => { const q = new Set(p); if (q.has(m)) q.delete(m); else q.add(m); return q; });

  const group = data?.groups.find((g) => g.key === selected);
  const g = data?.graph;
  const total = Object.keys(data?.incidents || {}).length;
  const isChosen = !!(group && data?.chosen && same(group.members, data.chosen.members) && data.chosen.threshold === data.threshold);

  const choose = async () => {
    if (!group || !data) return;
    setErr(null); setBusy("choose");
    try {
      const r = await post<{ note: string }>("/api/types/choose", { threshold: data.threshold, members: group.members,
        selected: group.members.filter((m) => ticked.has(m)) });
      setNote(r.note);
      await load(data.threshold);
    }
    catch (e) { setErr(e); }
    setBusy(null);
  };
  const rebuild = async () => {
    setErr(null); setBusy("rebuild");
    try { await post("/api/types/rebuild-index"); await load(threshold); } catch (e) { setErr(e); }
    setBusy(null);
  };

  return (
    <>
      <h1>Summarize</h1>
      <div className="lede ingestlede">
        <p>Many incidents are really the same problem showing up again. Start by finding a group of incidents that started the
          same way, an <strong>incident type</strong>, then choose which of its incidents to summarize, so the kind of problem can
          be studied, and its playbook written, from all its occurrences at once.</p>
        <ul>
          <li><strong>Sorted by how they started.</strong> Each incident has a short description of how it began. Lore compares
            those descriptions, and incidents that began in much the same way go into the same group.</li>
          <li><strong>Broad groups, on purpose.</strong> One group per kind of problem. Small differences, like a different alert
            or a different server, stay inside the group rather than splitting it.</li>
          <li><strong>You choose the group.</strong> Slide to make groups tighter or broader, then pick the one to work on.</li>
        </ul>
      </div>
      <ErrorNote error={err} />

      <div className="graphbox">
        <div className="gbhead"><span className="gbtag">FalkorDB</span> <strong>Graph index</strong>
          <span className="muted"> · every ingested incident's fingerprint, searchable by how alike two incidents started</span></div>
        <div className="controls">
          {g && (g.reachable
            ? <span><strong>{g.indexed}</strong> of {total} ingested incidents indexed</span>
            : <span className="warn">Unreachable: {g.error}</span>)}
          <button className="btn" disabled={!!busy || !g?.reachable} onClick={rebuild}
            title="Rewrite every incident in the graph index from the Machine Data Lake">{busy === "rebuild" ? "Rebuilding…" : "Rebuild index"}</button>
        </div>
        <div className="gbstep">
          <div className="controls">
            <label>How alike</label>
            <span className="muted">broader</span>
            <input type="range" min={0} max={1} step={0.05} value={threshold ?? 0.5} disabled={!g?.reachable}
              onChange={(e) => setThreshold(Number(e.target.value))} style={{ width: 240 }} />
            <span className="muted">tighter</span>
            <strong>{(threshold ?? 0.5).toFixed(2)}</strong>
            {data && <span className="muted">· {data.groups.length} group{data.groups.length === 1 ? "" : "s"}</span>}
          </div>
          <div className="muted">FalkorDB finds each incident's closest matches; incidents at least this alike are grouped together.</div>
        </div>
      </div>

      <h3>Incident types</h3>
      {!data ? <p className="muted">Loading…</p> : data.groups.length === 0 ? <p className="muted">No incidents in the graph index yet. Ingest some first.</p> : <>
        <div className="controls">
          <select className="groupsel" value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">Choose a group of incidents…</option>
            {data.groups.map((x) => <option key={x.key} value={x.key}>{x.label} ({x.count})</option>)}
          </select>
          {summarizing && <span className="muted">summarizing…</span>}
        </div>
        {group && <>
          <p className="groupsentence">{group.sentence}</p>
          <table className="small grouptable">
            <thead>
              <tr className="tablebar"><th colSpan={7}>
                <div className="controls">
                  <span>{ticked.size} of {group.count} incident{group.count === 1 ? "" : "s"} selected</span>
                  <button className="btn small" disabled={ticked.size === group.count} onClick={() => setTicked(new Set(group.members))}>Select all</button>
                  <button className="btn small" disabled={!ticked.size} onClick={() => setTicked(new Set())}>Deselect all</button>
                  <button className="btn primary" disabled={!!busy || !group.summarized || !ticked.size} onClick={choose}
                    title={group.summarized ? "Save the group and the ticked incidents, then summarize them" : "Waiting for the group's summary"}>
                    {busy === "choose" ? "Saving…" : `Summarize selected (${ticked.size})`}</button>
                  {isChosen && <span className="chosen">Saved {when(data.chosen!.chosen_at)}</span>}
                  {note && <span className="muted">{note}</span>}
                </div>
              </th></tr>
              <tr><th></th><th>Ticket</th><th>Opened</th><th>Short description</th><th>How it started</th>
                <th className="num" title="How alike this incident is to the rest of the group: the average of its similarity to each other member">Similarity</th>
                <th>Summary</th></tr>
            </thead>
            <tbody>{group.members.map((m) => {
              const i = data.incidents[m];
              const sc = group.scores[m];
              return (
                <tr key={m}>
                  <td><input type="checkbox" checked={ticked.has(m)} onChange={() => tick(m)} /></td>
                  <td><a href={`#/lake?prefix=${encodeURIComponent(i?.folder || "")}`} title="Open in the Machine Data Lake">{m}</a></td>
                  <td>{i?.opened_at && when(i.opened_at)}</td><td>{i?.short_description}</td>
                  <td className="stmt">{i?.statement}
                    <div className="sig" title="What the similarity search compares">compared as: {i?.signature || "not yet (pull again)"}</div></td>
                  <td className="num">{sc === null || sc === undefined ? <span className="muted">–</span> : sc.toFixed(2)}
                    {m === group.typical && group.count > 1 && <div className="typical">most typical</div>}</td>
                  <td>{i?.summarized ? <span className="zone in">summarized</span> : <span className="muted">not yet</span>}</td>
                </tr>);
            })}</tbody>
          </table>
        </>}
      </>}
    </>
  );
}
