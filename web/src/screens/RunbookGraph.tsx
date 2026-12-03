import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "@dagrejs/dagre";
import { get } from "../api";
import { ErrorNote, useData } from "../components";

// The Ask the experts tab (#/experts): a runbook as FalkorDB holds it, drawn as a graph (React Flow, laid out left to
// right by dagre). Click a node to see its details.

type RNode = { id: string; type: string; [k: string]: unknown };
type REdge = { type: string; from: string; to: string; [k: string]: unknown };
type Runbook = { id: string; nodes: RNode[]; edges: REdge[] };

const COLOUR: Record<string, string> = { Trigger: "#c2410c", Service: "#1d4ed8", Signal: "#0f766e", Team: "#7c3aed",
  Action: "#15803d", Rule: "#b91c1c" };
const W = 190, H = 52;
const name = (n: RNode) => String(n.title || n.name || n.short_description || n.condition || n.id);

function layout(rb: Runbook): { nodes: Node[]; edges: Edge[] } {
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "LR", nodesep: 22, ranksep: 110 });
  g.setDefaultEdgeLabel(() => ({}));
  rb.nodes.forEach((n) => g.setNode(n.id, { width: W, height: H }));
  rb.edges.forEach((e) => g.setEdge(e.from, e.to));
  dagre.layout(g);
  const nodes: Node[] = rb.nodes.map((n) => {
    const p = g.node(n.id);
    const c = COLOUR[n.type] || "#555";
    return { id: n.id, position: { x: p.x - W / 2, y: p.y - H / 2 },
      data: { label: <div><div style={{ fontSize: 10, color: c, fontWeight: 600 }}>{n.type}</div><div>{name(n)}</div></div> },
      style: { width: W, fontSize: 12, border: `1.5px solid ${c}`, borderRadius: 6, background: "#fff", padding: 6,
        borderStyle: n.basis === "ai_suggested" ? "dashed" : "solid" } };
  });
  const edges: Edge[] = rb.edges.map((e, i) => ({ id: `${e.type}-${e.from}-${e.to}-${i}`, source: e.from, target: e.to,
    label: e.type === "IF" && e.condition ? `IF ${e.condition}` : e.type, labelStyle: { fontSize: 10 },
    markerEnd: { type: MarkerType.ArrowClosed }, style: { stroke: "#999" } }));
  return { nodes, edges };
}

// A property's value as people read it: lists and objects kept as JSON text in FalkorDB are unpacked.
function show(v: unknown): string {
  let x = v;
  if (typeof v === "string" && /^[[{]/.test(v.trim())) { try { x = JSON.parse(v); } catch { x = v; } }
  if (Array.isArray(x)) return x.length ? x.map((y) => (typeof y === "object" ? Object.values(y as object).join(": ") : String(y))).join("; ") : "none";
  if (x && typeof x === "object") return Object.entries(x).map(([k, y]) => `${k} ${y}`).join(", ");
  return String(x);
}

export default function RunbookGraphScreen() {
  const list = useData<{ runbooks: { id: string; label: string; incidents: number }[] }>("/api/graph/runbooks");
  const [rid, setRid] = useState("");
  const [rb, setRb] = useState<Runbook | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [picked, setPicked] = useState<RNode | null>(null);
  const books = list.data?.runbooks || [];
  useEffect(() => { if (!rid && books.length) setRid(books[0].id); }, [books, rid]);
  useEffect(() => {
    if (!rid) return;
    setPicked(null);
    get<Runbook>(`/api/graph/runbook/${rid}`).then(setRb).catch(setErr);
  }, [rid]);
  const drawn = useMemo(() => (rb ? layout(rb) : null), [rb]);
  const byId = useMemo(() => Object.fromEntries((rb?.nodes || []).map((n) => [n.id, n])), [rb]);

  return (
    <>
      <h1>Ask the experts</h1>
      <ErrorNote error={err || list.error} />
      {list.data && books.length === 0 && <p className="muted">No runbooks yet. Build one on Capture.</p>}
      {books.length > 0 && <div className="controls">
        <select value={rid} onChange={(e) => setRid(e.target.value)}>
          {books.map((b) => <option key={b.id} value={b.id}>{b.label} ({b.incidents} incident{b.incidents === 1 ? "" : "s"})</option>)}
        </select>
        <span className="muted">Click a node to see its details. Dashed: filled in by the AI.</span>
      </div>}
      {drawn && <div style={{ display: "flex", gap: 12, height: "72vh" }}>
        <div style={{ flex: 1, border: "1px solid #ddd" }}>
          <ReactFlow nodes={drawn.nodes} edges={drawn.edges} fitView minZoom={0.1}
            onNodeClick={(_, n) => setPicked(byId[n.id] || null)} onPaneClick={() => setPicked(null)}>
            <Background />
            <Controls />
          </ReactFlow>
        </div>
        {picked && <aside style={{ width: 320, overflow: "auto", border: "1px solid #ddd", padding: 12 }}>
          <div style={{ fontSize: 11, color: COLOUR[picked.type], fontWeight: 600 }}>{picked.type}</div>
          <h3 style={{ marginTop: 2 }}>{name(picked)}</h3>
          <table className="small"><tbody>
            {Object.entries(picked).filter(([k]) => !["id", "type"].includes(k)).map(([k, v]) => (
              <tr key={k}><td className="muted">{k.replace(/_/g, " ")}</td><td>{show(v)}</td></tr>))}
          </tbody></table>
        </aside>}
      </div>}
    </>
  );
}
