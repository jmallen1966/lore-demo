import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { ErrorNote } from "../components";

// Finding a group (DESIGN.md, "Ingest", 2), on the Virtual runbook tab: a likeness slider groups incidents that
// started alike; a dropdown of the groups, each labelled with a summarized trigger statement; the chosen group's
// incidents below, ticked. Only the group a person builds is saved: Build virtual runbook hands it to the tab's one
// flow (`onBuild`), as a new group or added into a saved group it overlaps. A group already saved is opened instead
// (`onOpen`), where it is updated.

type Link = { a: string; b: string; similarity: number };
type Group = { key: string; members: string[]; count: number; typical: string; scores: Record<string, number | null>;
  label: string; sentence: string; summarized: boolean;
  links: Link[]; closest: number | null;
  id: string; saved: { name: string; folder: string; selected: string[]; chosen_at: string; threshold: number } | null;
  overlaps: { id: string; label: string; shared: number }[] };
type Inc = { number: string; opened_at: string; short_description: string; statement: string | null; signature: string | null;
  summarized: boolean;
  folder: string };
type Data = { threshold: number; groups: Group[]; saved: number; incidents: Record<string, Inc>;
  graph: { reachable: boolean; indexed?: number; error?: string; name: string } };

export const when = (iso: string) => iso.slice(0, 16).replace("T", " ");

export type Brief = { group: string; label: string | null; incidents: string[]; brief: string; batches: number; model: string;
  made_at: string; id: string };
// A small Markdown reader for summaries, briefs and runbooks: headings (a level-1 heading is a section of its own),
// bullet lists, bold, code, fenced blocks shown as written, paragraphs, keeping each line's indentation.
function inline(t: string) {
  return t.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((x, i) =>
    x.startsWith("**") && x.endsWith("**") ? <strong key={i}>{x.slice(2, -2)}</strong>
      : x.startsWith("`") && x.endsWith("`") && x.length > 1 ? <code key={i}>{x.slice(1, -1)}</code> : x);
}
const indent = (l: string) => Math.min(6, Math.floor((l.length - l.trimStart().length) / 2));
export function Md({ text }: { text: string }) {
  const out: JSX.Element[] = [];
  let list: { t: string; d: number }[] = [];
  const flush = () => {
    if (list.length) {
      out.push(<ul key={out.length}>{list.map((l, i) => <li key={i} style={{ marginLeft: l.d * 14 }}>{inline(l.t)}</li>)}</ul>);
      list = [];
    }
  };
  let fence: string[] | null = null;
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    if (/^\s*```/.test(line)) {
      flush();
      if (fence) { out.push(<pre key={out.length} className="rawtext">{fence.join("\n")}</pre>); fence = null; }
      else fence = [];
      continue;
    }
    if (fence) { fence.push(raw); continue; }
    if (/^\s*[-*] /.test(line)) { list.push({ t: line.replace(/^\s*[-*] /, ""), d: indent(line) }); continue; }
    flush();
    if (/^# /.test(line)) out.push(<h2 key={out.length} className="mdsection">{line.slice(2)}</h2>);
    else if (/^#{2,4} /.test(line)) out.push(<h4 key={out.length}>{line.replace(/^#{2,4} /, "")}</h4>);
    else if (line.trim()) out.push(<p key={out.length} style={{ marginLeft: indent(line) * 14 }}>{inline(line.trim())}</p>);
  }
  flush();
  if (fence) out.push(<pre key={out.length} className="rawtext">{fence.join("\n")}</pre>);
  return <div className="md">{out}</div>;
}

// What starting the runbook flow from a found group sends: the group as found, the ticked incidents, and a saved
// group to add them into, if any.
export type FoundGroup = { threshold: number; members: string[]; selected: string[]; into?: string };

export function FindGroup({ running, onBuild, onOpen }: { running: boolean; onBuild: (g: FoundGroup) => void;
  onOpen: (id: string) => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [threshold, setThreshold] = useState<number | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [summarizing, setSummarizing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [into, setInto] = useState("");
  const [open, setOpen] = useState<Record<string, string | null>>({});
  const toggleSummary = async (m: string) => {
    if (m in open) { const o = { ...open }; delete o[m]; setOpen(o); return; }
    try { const r = await get<{ summary: string }>(`/api/summarize/incident/${m}`); setOpen({ ...open, [m]: r.summary }); }
    catch (e) { setErr(e); }
  };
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
  // Picking a group ticks all its incidents; one that overlaps a saved group is added into it unless asked otherwise.
  useEffect(() => {
    const grp = data?.groups.find((g) => g.key === selected);
    setTicked(new Set(grp ? grp.members : []));
    setInto(grp?.overlaps?.[0]?.id || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);
  const tick = (m: string) => setTicked((p) => { const q = new Set(p); if (q.has(m)) q.delete(m); else q.add(m); return q; });

  const group = data?.groups.find((g) => g.key === selected);
  const g = data?.graph;
  const total = Object.keys(data?.incidents || {}).length;
  const rebuild = async () => {
    setErr(null); setBusy("rebuild");
    try { await post("/api/types/rebuild-index"); await load(threshold); } catch (e) { setErr(e); }
    setBusy(null);
  };

  return (
    <>
      <ErrorNote error={err} />

      <div className="graphbox compactbox">
        <div className="controls">
          <label>How alike</label>
          <span className="muted">broader</span>
          <input type="range" min={0} max={1} step={0.05} value={threshold ?? 0.5} disabled={!g?.reachable}
            onChange={(e) => setThreshold(Number(e.target.value))} style={{ width: 240 }} />
          <span className="muted">tighter</span>
          <strong>{(threshold ?? 0.5).toFixed(2)}</strong>
          {data && <span className="muted">· {data.groups.length} group{data.groups.length === 1 ? "" : "s"}</span>}
          <button className="btn small" disabled={!!busy || !g?.reachable} onClick={rebuild}
            title="Rewrite every incident in the graph index from the Machine Data Lake">{busy === "rebuild" ? "Rebuilding…" : "Rebuild index"}</button>
        </div>
        <div className="footnote">
          Similarity search by <strong>FalkorDB</strong>.
          {g && !g.reachable && <span className="warn"> FalkorDB is unreachable: {g.error}</span>}
          {g && g.reachable && (g.indexed ?? 0) < total && <span className="warn"> {total - (g.indexed ?? 0)} ingested
            incident{total - (g.indexed ?? 0) === 1 ? " isn't" : "s aren't"} in the index; Rebuild index to include
            {total - (g.indexed ?? 0) === 1 ? " it" : " them"}.</span>}
        </div>
      </div>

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
                  {group.saved ? <>
                    <span className="chosen">Saved as{" "}
                      <a href={`#/lake?prefix=${encodeURIComponent(group.saved.folder)}`} title="Open the group's folder in the Machine Data Lake">
                        {group.saved.name}</a></span>
                    <button className="btn primary" onClick={() => onOpen(group.id)}>Open this group</button>
                  </> : <>
                    {group.overlaps.length > 0 && <select value={into} onChange={(e) => setInto(e.target.value)}>
                      {group.overlaps.map((o) => <option key={o.id} value={o.id}>Add to {o.label} ({o.shared} shared)</option>)}
                      <option value="">Save as a new group</option>
                    </select>}
                    <button className="btn primary" disabled={running || !group.summarized || !ticked.size}
                      onClick={() => data && onBuild({ threshold: data.threshold, members: group.members,
                        selected: group.members.filter((m) => ticked.has(m)), into: into || undefined })}
                      title={group.summarized ? "Save the group, then write its summaries, brief, guardrails, playbook and audit" : "Waiting for the group's label"}>
                      {into ? `Add and update its runbook (${ticked.size})` : `Build virtual runbook (${ticked.size})`}</button>
                    {running && <span className="muted">a build is running</span>}
                  </>}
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
                  <td>{i?.summarized
                    ? <button className="btn small" onClick={() => toggleSummary(m)}>{m in open ? "Hide summary" : "Read summary"}</button>
                    : <span className="muted">not yet</span>}</td>
                </tr>);
            }).flatMap((row, idx) => {
              const m = group.members[idx];
              return m in open ? [row, <tr key={m + "-sum"} className="sumrow"><td></td><td colSpan={6}><Md text={open[m] || ""} /></td></tr>] : [row];
            })}</tbody>
          </table>
        </>}
      </>}
    </>
  );
}
