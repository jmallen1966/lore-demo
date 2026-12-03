import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node, type ReactFlowInstance } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "@dagrejs/dagre";
import { get } from "../api";
import { ErrorNote, useData } from "../components";

// The Ask the experts tab (#/experts): a runbook as FalkorDB holds it, drawn as a graph (React Flow, laid out top to
// bottom by dagre). It starts with the Trigger and its Services; clicking a node opens (or closes) the next level and shows
// its details.

type RNode = { id: string; type: string; [k: string]: unknown };
type REdge = { type: string; from: string; to: string; [k: string]: unknown };
type Runbook = { id: string; nodes: RNode[]; edges: REdge[] };

const COLOUR: Record<string, string> = { Trigger: "#c2410c", Service: "#1d4ed8", Signal: "#0f766e", Team: "#7c3aed",
  Action: "#15803d", Rule: "#b91c1c" };
const W = 190, H = 52;
const name = (n: RNode) => String(n.title || n.name || n.short_description || n.condition || n.id);

// What clicking a node of each type opens: an edge type and which way to follow it (out: the node is its source).
const OPENS: Record<string, [string, "out" | "in"][]> = {
  Trigger: [["OWNS", "in"]],
  Service: [["HAS", "out"], ["OWNS", "in"]],
  Signal: [["IF", "out"]],
  Action: [["DOES", "in"], ["LIMITS", "in"]],
  Rule: [["APPROVED_BY", "out"]],
  Team: [["DOES", "out"]],
};

function next(rb: Runbook, byId: Record<string, RNode>, id: string): string[] {
  const t = byId[id]?.type || "";
  return (OPENS[t] || []).flatMap(([type, way]) => rb.edges.filter((e) => e.type === type && (way === "out" ? e.from : e.to) === id)
    .map((e) => (way === "out" ? e.to : e.from)));
}

// The nodes shown: the Trigger and its ON and CHECK Services, then whatever each opened node leads to.
function visible(rb: Runbook, byId: Record<string, RNode>, open: Set<string>): Set<string> {
  const trig = rb.nodes.find((n) => n.type === "Trigger");
  if (!trig) return new Set(rb.nodes.map((n) => n.id));
  const seen = new Set([trig.id, ...rb.edges.filter((e) => e.from === trig.id && ["ON", "CHECK"].includes(e.type)).map((e) => e.to)]);
  const todo = [...seen];
  while (todo.length) {
    const id = todo.pop()!;
    if (!open.has(id)) continue;
    for (const m of next(rb, byId, id)) if (!seen.has(m)) { seen.add(m); todo.push(m); }
  }
  return seen;
}

function layout(rb: Runbook, byId: Record<string, RNode>, open: Set<string>): { nodes: Node[]; edges: Edge[] } {
  const shown = visible(rb, byId, open);
  const trig = rb.nodes.find((n) => n.type === "Trigger");
  const on = new Set(rb.edges.filter((e) => e.type === "ON" && e.from === trig?.id).map((e) => e.to));
  const ns = rb.nodes.filter((n) => shown.has(n.id));
  const es = rb.edges.filter((e) => shown.has(e.from) && shown.has(e.to));
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "TB", nodesep: 30, ranksep: 80 });
  g.setDefaultEdgeLabel(() => ({}));
  ns.forEach((n) => g.setNode(n.id, { width: W, height: H }));
  es.forEach((e) => g.setEdge(e.from, e.to));
  dagre.layout(g);
  const nodes: Node[] = ns.map((n) => {
    const p = g.node(n.id);
    const c = COLOUR[n.type] || "#555";
    const more = next(rb, byId, n.id).length;
    const mark = more ? (open.has(n.id) ? " −" : ` +${more}`) : "";
    return { id: n.id, position: { x: p.x - W / 2, y: p.y - H / 2 },
      data: { label: <div><div style={{ fontSize: 10, color: c, fontWeight: 600 }}>{n.type}{on.has(n.id) ? " · ON" : ""}
        <span style={{ float: "right", color: "#666" }}>{mark}</span></div><div>{name(n)}</div></div> },
      style: { width: W, fontSize: 12, border: `${on.has(n.id) ? 3 : 1.5}px solid ${c}`, borderRadius: 6,
        background: on.has(n.id) ? "#eef2ff" : "#fff", padding: 6, cursor: more ? "pointer" : "default",
        borderStyle: n.basis === "ai_suggested" ? "dashed" : "solid" } };
  });
  const edges: Edge[] = es.map((e, i) => ({ id: `${e.type}-${e.from}-${e.to}-${i}`, source: e.from, target: e.to,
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
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [flow, setFlow] = useState<ReactFlowInstance | null>(null);
  const books = list.data?.runbooks || [];
  useEffect(() => { if (!rid && books.length) setRid(books[0].id); }, [books, rid]);
  useEffect(() => {
    if (!rid) return;
    setPicked(null); setOpen(new Set());
    get<Runbook>(`/api/graph/runbook/${rid}`).then(setRb).catch(setErr);
  }, [rid]);
  const byId = useMemo(() => Object.fromEntries((rb?.nodes || []).map((n) => [n.id, n])), [rb]);
  const drawn = useMemo(() => (rb ? layout(rb, byId, open) : null), [rb, byId, open]);
  useEffect(() => { if (flow && drawn) setTimeout(() => flow.fitView({ duration: 200 }), 0); }, [flow, drawn]);
  const click = (id: string) => {
    setPicked(byId[id] || null);
    setOpen((o) => { const s = new Set(o); if (s.has(id)) s.delete(id); else s.add(id); return s; });
  };

  return (
    <>
      <h1>Ask the experts</h1>
      <ErrorNote error={err || list.error} />
      {list.data && books.length === 0 && <p className="muted">No runbooks yet. Build one on Capture.</p>}
      {books.length > 0 && <div className="controls">
        <select value={rid} onChange={(e) => setRid(e.target.value)}>
          {books.map((b) => <option key={b.id} value={b.id}>{b.label} ({b.incidents} incident{b.incidents === 1 ? "" : "s"})</option>)}
        </select>
        <span className="muted">Click a node to open the next level and see its details. Dashed: filled in by the AI.</span>
      </div>}
      {drawn && <div style={{ display: "flex", gap: 12, height: "72vh" }}>
        <div style={{ flex: 1, border: "1px solid #ddd" }}>
          <ReactFlow nodes={drawn.nodes} edges={drawn.edges} fitView minZoom={0.1} onInit={setFlow}
            onNodeClick={(_, n) => click(n.id)} onPaneClick={() => setPicked(null)}>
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
