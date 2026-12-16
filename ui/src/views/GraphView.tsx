// A controlled picture of the graph: the estate, or a focus with its blast radius above it, what depends on it level
// by level up to the business, and its dependencies below. Click a node to move the focus to it, keeping the depths;
// click a group to open it in place; double click, or the Open card button for the focus, opens the card. The picture
// reads top to bottom by kind: lines of
// business, business services, offerings, technical services, platforms, infrastructure, then the focus's signals;
// inside a kind, by level.
import { useEffect, useMemo, useRef, useState } from "react";
import { ReactFlow, Background, Controls, Handle, Position, useNodesState, useEdgesState, MarkerType,
  type Node as FlowNode, type Edge as FlowEdge, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { lookOf } from "./Entity";

type GNode = { id: string; type: string; kind: string; name: string; tier: string; role: string; level: number;
  dependents: number; dependencies: number; owner: string; signals: number; confirmed: string; confirmed_by: string; confirmed_at: string;
  members: number; names: string[] };
type GEdge = { type: string; from_id: string; to_id: string; role: string };
export type GraphViewData = { focus: string; focus_name: string; up: number; down: number; starts_at?: string; nodes: GNode[]; edges: GEdge[] };
export type GraphArgs = { entity_id?: string; up?: number; down?: number; open?: string[] };

const W = 150, H = 76, R = 36, GAP_X = 16, GAP_Y = 40;   // R: the circle's height, where edges attach

type Data = { node: GNode; focused: boolean; revealed: boolean };

function Bubble({ data }: NodeProps<FlowNode<Data>>) {
  const { node, focused, revealed } = data;
  const [, colour] = lookOf(node.type, node.kind);
  const halo = revealed ? { boxShadow: `0 0 0 5px ${colour}55, 0 0 18px ${colour}` } : {};
  if (node.role === "group") {
    return (
      <div className="bubble group" title={`${node.names.join(", ")}${node.members > node.names.length ? ", …" : ""} · click to open`}>
        <Handle type="target" position={Position.Top} className="port" />
        <div className="bubble-circle" style={{ borderColor: colour, color: colour }}>+{node.members}</div>
        <div className="bubble-name">{node.name}</div>
        <Handle type="source" position={Position.Bottom} className="port" style={{ top: R, bottom: "auto" }} />
      </div>
    );
  }
  const when = node.confirmed_at ? node.confirmed_at.slice(0, 10) : "";
  const check = node.confirmed === "current" ? `confirmed by ${node.confirmed_by} on ${when}`
    : node.confirmed === "lapsed" ? `confirmed by ${node.confirmed_by} on ${when}, changed since` : "not confirmed by anyone";
  return (
    <div className={`bubble${focused ? " focused" : ""}`} title={`${node.name}: ${facts(node)}`}>
      <Handle type="target" position={Position.Top} className="port" />
      <div className={`bubble-circle ${node.confirmed || "none"}`} style={{ borderColor: colour, background: node.confirmed ? colour : "transparent", ...halo }} title={check} />
      <div className="bubble-name">{node.name || node.id}</div>
      {focused && <div className="bubble-owner" title={node.owner ? `owned by ${node.owner}` : "no owner recorded"}>{node.owner || "no owner"}</div>}
      <Handle type="source" position={Position.Bottom} className="port" style={{ top: R, bottom: "auto" }} />
    </div>
  );
}
const TYPES = { bubble: Bubble };

/** Every edge as parent above child. A frame edge is containment: BELONGS_TO runs child → parent in the graph, so it
 *  is turned round; a DEPENDS_ON frame edge (the estate's delivering step) already runs parent → child. A depends edge
 *  runs along the arrow, from what depends to what it depends on, which is also above to below. */
const parentChild = (e: GEdge): [string, string] => e.role === "frame" && e.type === "BELONGS_TO" ? [e.to_id, e.from_id] : [e.from_id, e.to_id];

const BANDS = ["LineOfBusiness", "Service:business", "Service:offering", "Service:technical", "Service:platform", "Service:infrastructure"];
const bandOf = (n: GNode) => { const i = BANDS.indexOf(`${n.type}:${n.kind}`); return i >= 0 ? i : BANDS.indexOf(n.type) >= 0 ? BANDS.indexOf(n.type) : BANDS.length; };

/** Rows by kind, then by level inside a kind (higher levels higher), so the shape is the same whatever else is drawn.
 *  Within a row, nodes sit under the mean position of their parents in the rows above, then the row is spread evenly
 *  and centred. */
function layout(data: GraphViewData, revealed: string[]): [FlowNode<Data>[], FlowEdge[]] {
  const byId = new Map(data.nodes.map((n) => [n.id, n]));
  const parents = new Map<string, string[]>();
  for (const e of data.edges) {
    const [a, b] = parentChild(e);
    if (byId.has(a) && byId.has(b) && a !== b) parents.set(b, [...(parents.get(b) || []), a]);
  }
  const rowKey = (n: GNode) => bandOf(n) * 1000 - n.level;
  const rowKeys = Array.from(new Set(data.nodes.map(rowKey))).sort((a, b) => a - b);
  const x = new Map<string, number>();
  const placed: FlowNode<Data>[] = [];
  rowKeys.forEach((key, row) => {
    const members = data.nodes.filter((n) => rowKey(n) === key).map((n, i) => {
      const above = (parents.get(n.id) || []).filter((p) => x.has(p));
      return { n, i, mean: above.length ? above.reduce((s, p) => s + x.get(p)!, 0) / above.length : NaN };
    });
    members.sort((a, b) => (isNaN(a.mean) ? (isNaN(b.mean) ? a.i - b.i : 1) : isNaN(b.mean) ? -1 : a.mean - b.mean || a.i - b.i));
    members.forEach((m, i) => {
      const left = (i - (members.length - 1) / 2) * (W + GAP_X);
      x.set(m.n.id, left);
      placed.push({ id: m.n.id, type: "bubble", position: { x: left, y: row * (H + GAP_Y) },
        data: { node: m.n, focused: m.n.id === data.focus, revealed: revealed.includes(m.n.id) } });
    });
  });
  const edges = data.edges.map((e) => {
    const arrow = e.role === "depends";                       // a frame step and a signal's line carry no arrow
    const [source, target] = parentChild(e);
    return { id: `${e.type}:${e.from_id}:${e.to_id}`, source, target, className: `rel ${e.role}`,
      markerEnd: arrow ? { type: MarkerType.ArrowClosed, width: 12, height: 12 } : undefined };
  });
  return [placed, edges];
}

/** What the node carries, in words, for the assistant to describe it without a read. */
function facts(n: GNode): string {
  const [label] = lookOf(n.type, n.kind);
  const parts = [`a ${label.toLowerCase()}`];
  if (n.tier) parts.push(`tier ${n.tier}`);
  parts.push(n.owner ? `owned by ${n.owner}` : "no owner recorded");
  if (n.signals) parts.push(`${n.signals} signal${n.signals === 1 ? "" : "s"}`);
  parts.push(`${n.dependents} depend${n.dependents === 1 ? "s" : ""} on it and it depends on ${n.dependencies}`);
  parts.push(n.confirmed === "current" ? `confirmed by ${n.confirmed_by} on ${n.confirmed_at.slice(0, 10)}`
    : n.confirmed === "lapsed" ? `confirmed by ${n.confirmed_by} on ${n.confirmed_at.slice(0, 10)} but changed since` : "not confirmed by anyone");
  return parts.join(", ");
}

export function GraphView({ data, go, open }: { data: GraphViewData; go?: (args: GraphArgs, say: string) => void;
  open?: (id: string, name: string) => void }) {
  const [opened, setOpened] = useState<string[]>([]);
  const justOpened = useRef(false);                       // the next data is a group opening: its new members get a halo
  const before = useRef<Set<string>>(new Set());
  const revealed = useMemo(() => {
    const fresh = justOpened.current ? data.nodes.filter((n) => n.role !== "group" && !before.current.has(n.id)) : [];
    justOpened.current = false;
    before.current = new Set(data.nodes.map((n) => n.id));
    return fresh;
  }, [data]);
  const [laid, laidEdges] = useMemo(() => layout(data, revealed.map((n) => n.id)), [data, revealed]);
  const [nodes, setNodes, onNodesChange] = useNodesState(laid);
  const [edges, setEdges, onEdgesChange] = useEdgesState(laidEdges);
  useEffect(() => { setNodes(laid); setEdges(laidEdges); }, [laid, laidEdges, setNodes, setEdges]);   // props change, state follows
  useEffect(() => { setOpened([]); }, [data.focus]);                                                   // groups close when the focus moves
  const seen = Array.from(new Map(data.nodes.slice().sort((a, b) => bandOf(a) - bandOf(b)).map((n) => [lookOf(n.type, n.kind)[0], lookOf(n.type, n.kind)])).values());
  const focused = !!data.focus;
  const lower = !focused && data.nodes.length > 0 && !!data.starts_at && data.starts_at !== "lines of business";   // the estate, started beneath the business
  const moveTo = (n: GNode) => go?.(focused ? { entity_id: n.id, up: data.up, down: data.down } : { entity_id: n.id },   // the estate has no depths
    `I clicked ${n.name} on the graph: ${facts(n)}.`);
  const openGroup = (n: GNode) => { const next = [...opened, n.id]; setOpened(next); justOpened.current = true;
    go?.({ entity_id: data.focus, up: data.up, down: data.down, open: next }, `I opened the ${n.name} around ${data.focus_name} on the canvas.`); };
  return (
    <div className="graph-view">
      <div className="graph-bar">
        {go && <button type="button" className="clear" disabled={!focused} onClick={() => go({}, "I moved the graph back to the estate on the canvas.")}>Estate</button>}
        {focused && open && <button type="button" className="clear" onClick={() => open(data.focus, data.focus_name)}>Open card</button>}
        {(data.nodes.length === 0 || revealed.length > 0 || lower) && <span className="hint small">{data.nodes.length === 0 ? "Nothing to draw yet: the graph is empty."
          : lower ? `Starting at ${data.starts_at}: nothing above is loaded yet.` : `Opened: ${revealed.map((n) => n.name).join(", ")}`}</span>}
      </div>
      <div className="graph-area">
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={TYPES} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
          fitView fitViewOptions={{ padding: 0.15, maxZoom: 1.1 }} minZoom={0.15} proOptions={{ hideAttribution: true }}
          nodesConnectable={false} elementsSelectable={false} colorMode="dark"
          onNodeClick={(_, n) => { const d = n.data as Data; if (d.node.role === "group") openGroup(d.node); else if (d.node.id !== data.focus) moveTo(d.node); }}
          onNodeDoubleClick={(_, n) => { const d = n.data as Data; if (d.node.role !== "group") open?.(d.node.id, d.node.name); }}>
          <Background gap={24} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <div className="graph-legend">
        {seen.map(([label, colour]) => <span key={label}><i className="card-dot" style={{ background: colour }} />{label}</span>)}
        <span className="hint"><i className="legend-circle current" /> confirmed · <i className="legend-circle lapsed" /> changed since · <i className="legend-circle none" /> not confirmed</span>
      </div>
    </div>
  );
}
