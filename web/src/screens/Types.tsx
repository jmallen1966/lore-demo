import { useEffect, useState } from "react";
import { post } from "../api";
import { ErrorNote, useData } from "../components";

// Incident types (DESIGN.md, "Ingest", 2): found on demand from the graph index; a dropdown of types with counts,
// and the chosen type's incidents with why they were grouped.

type TypeRec = { id: string; name: string; members: string[]; count: number };
type Rec = { made_at: string; threshold: number; incidents: number; version: number; types: TypeRec[];
  links: { a: string; b: string; similarity: number }[] };
type Inc = { number: string; opened_at: string; short_description: string; statement: string | null; signature: string | null;
  folder: string };
type Data = { types: Rec | null; incidents: Record<string, Inc>; not_in_types: string[]; default_threshold: number;
  graph: { reachable: boolean; indexed?: number; error?: string; name: string } };

const when = (iso: string) => iso.slice(0, 16).replace("T", " ");

export default function TypesScreen() {
  const d = useData<Data>("/api/types");
  const [threshold, setThreshold] = useState<string>("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [chosen, setChosen] = useState<string>("");
  const rec = d.data?.types || null;

  useEffect(() => {
    if (d.data && threshold === "") setThreshold(String(rec?.threshold ?? d.data.default_threshold));
  }, [d.data, rec, threshold]);
  useEffect(() => {
    if (rec && !rec.types.find((t) => t.id === chosen)) setChosen(rec.types[0]?.id || "");
  }, [rec, chosen]);

  const run = async (what: "find" | "rebuild") => {
    setErr(null); setBusy(what);
    try {
      if (what === "find") await post("/api/types/find", { threshold: Number(threshold) });
      else await post("/api/types/rebuild-index");
      d.reload();
    } catch (e) { setErr(e); }
    setBusy(null);
  };

  const type = rec?.types.find((t) => t.id === chosen);
  const inType = new Set(type?.members || []);
  const links = (rec?.links || []).filter((l) => inType.has(l.a) && inType.has(l.b));
  const g = d.data?.graph;
  const total = Object.keys(d.data?.incidents || {}).length;

  return (
    <>
      <h1>Incident types</h1>
      <div className="lede ingestlede">
        <p>Many incidents are really the same problem showing up again. This page sorts past incidents into <strong>incident
          types</strong>: groups of incidents that started the same way, so each kind of problem can be studied, and its
          playbook written, from all its occurrences at once.</p>
        <ul>
          <li><strong>Sorted by how they started.</strong> Each incident has a short description of how it began. Lore compares
            those descriptions, and incidents that began in much the same way go into the same group.</li>
          <li><strong>Broad groups, on purpose.</strong> One group per kind of problem. Small differences, like a different alert
            or a different server, stay inside the group rather than splitting it.</li>
          <li><strong>Re-sorted only when you ask.</strong> New incidents don't change the groups until you press Find types again.</li>
        </ul>
      </div>
      <ErrorNote error={d.error || err} />

      <div className="graphbox">
        <div className="gbhead"><span className="gbtag">FalkorDB</span> <strong>Graph index</strong>
          <span className="muted"> · every ingested incident's fingerprint, searchable by how alike two incidents started</span></div>
        <div className="controls">
          {g && (g.reachable
            ? <span><strong>{g.indexed}</strong> of {total} ingested incidents indexed</span>
            : <span className="warn">Unreachable: {g.error}</span>)}
          <button className="btn" disabled={!!busy || !g?.reachable} onClick={() => run("rebuild")}
            title="Rewrite every incident in the graph index from the Machine Data Lake">{busy === "rebuild" ? "Rebuilding…" : "Rebuild index"}</button>
        </div>
        <div className="gbstep">
          <div className="controls">
            <label title="How alike two incidents' starts must be to be linked: lower gives fewer, broader types">How alike (0 to 1)</label>
            <input type="number" min={0} max={1} step={0.05} value={threshold} onChange={(e) => setThreshold(e.target.value)} style={{ width: 80 }} />
            <button className="btn primary" disabled={!!busy || !g?.reachable || !total} onClick={() => run("find")}>
              {busy === "find" ? "Finding…" : rec ? "Find types again" : "Find types"}</button>
          </div>
          <div className="muted">FalkorDB finds each incident's closest matches; incidents at least this alike are linked, and linked
            incidents form a type. The result is saved to the Machine Data Lake.</div>
        </div>
      </div>

      <h3>Incident types</h3>
      {rec && <div className="muted">From the Machine Data Lake: found {when(rec.made_at)} from {rec.incidents} incidents (how alike: {rec.threshold}).
        {d.data!.not_in_types.length > 0 && <> {d.data!.not_in_types.length} incidents ingested since are not in a type yet.</>}</div>}
      {!rec ? <p className="muted">No types yet. Ingest some incidents, then find types.</p> : (
        <>
          <div className="controls" style={{ marginTop: 8 }}>
            <label>Incident type</label>
            <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
              {rec.types.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.count})</option>)}
            </select>
          </div>
          {type && <>
            <table className="small">
              <thead><tr><th>Ticket</th><th>Opened</th><th>Short description</th><th>How it started</th></tr></thead>
              <tbody>{type.members.map((m) => {
                const i = d.data!.incidents[m];
                return (
                  <tr key={m}>
                    <td><a href={`#/lake?prefix=${encodeURIComponent(i?.folder || "")}`} title="Open in the Machine Data Lake">{m}</a></td>
                    <td>{i?.opened_at && when(i.opened_at)}</td><td>{i?.short_description}</td>
                    <td className="stmt">{i?.statement}
                      <div className="sig" title="What the similarity search compares">compared as: {i?.signature || "not yet (pull again)"}</div></td>
                  </tr>);
              })}</tbody>
            </table>
            {links.length > 0 && <details className="block"><summary>Why these were grouped ({links.length} links)</summary>
              {links.map((l, n) => <div key={n} className="oitem">{l.a} ↔ {l.b}: {l.similarity.toFixed(2)} alike</div>)}
            </details>}
          </>}
        </>
      )}
    </>
  );
}
