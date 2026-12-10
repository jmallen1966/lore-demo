// A controlled picture of the graph: the estate, or a focus with its blast radius above it, what depends on it level
// by level up to the business, and its dependencies below. Click a node to move the focus to it, keeping the depths;
// click a group to open it in place; double click, or the Open card button for the focus, opens the card. The picture
// reads top to bottom by kind: lines of
// business, business services, offerings, technical services, platforms, infrastructure; inside a kind, by level.
import { useEffect, useMemo, useState } from "react";
import { ReactFlow, Background, Controls, Handle, Position, useNodesState, useEdgesState, MarkerType,
  type Node as FlowNode, type Edge as FlowEdge, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { lookOf } from "./Entity";

type GNode = { id: string; type: string; kind: string; name: string; tier: string; role: string; level: number;
  dependents: number; dependencies: number; owner: string; signals: number; confirmed: string; confirmed_by: string; confirmed_at: string;
  members: number; names: string[] };
type GEdge = { type: string; from_id: string; to_id: string; role: string };
export type GraphViewData = { focus: string; focus_name: string; up: number; down: number; nodes: GNode[]; edges: GEdge[] };
export type GraphArgs = { entity_id?: string; up?: number; down?: number; open?: string[] };

const W = 200, H = 56, GAP_X = 24, GAP_Y = 48;

type Data = { node: GNode; focused: boolean };

function Bubble({ data }: NodeProps<FlowNode<Data>>) {
  const { node, focused } = data;
  const [, colour] = lookOf(node.type, node.kind);
  if (node.role === "group") {
    return (
      <div className="bubble group" style={{ borderColor: colour }} title={`${node.names.join(", ")}${node.members > node.names.length ? ", …" : ""} · click to open`}>
        <Handle type="target" position={Position.Top} className="port" />
        <div className="bubble-row"><i className="card-dot" style={{ background: colour }} /><span className="bubble-name">{node.name}</span></div>
        <div className="bubble-row small">{node.names.join(", ")}{node.members > node.names.length ? ", …" : ""}</div>
        <Handle type="source" position={Position.Bottom} className="port" />
      </div>
    );
  }
  const when = node.confirmed_at ? node.confirmed_at.slice(0, 10) : "";
  const check = node.confirmed === "current" ? `confirmed by ${node.confirmed_by} on ${when}`
    : node.confirmed === "lapsed" ? `confirmed by ${node.confirmed_by} on ${when}, changed since` : "not confirmed by anyone";
  return (
    <div className={`bubble${focused ? " focused" : ""}`} style={{ borderColor: colour }} title={`${node.name}: ${facts(node)}`}>
      <Handle type="target" position={Position.Top} className="port" />
      <div className="bubble-row">
        <i className="card-dot" style={{ background: colour }} />
        <span className="bubble-name">{node.name || node.id}</span>
        <span className={`bubble-check ${node.confirmed || "none"}`} title={check}>{node.confirmed ? "✓" : "○"}</span>
        {node.signals > 0 && <span className="bubble-sig" title={`${node.signals} signal${node.signals === 1 ? "" : "s"}`}>{node.signals}</span>}
      </div>
      <div className="bubble-row small">
        <span className="bubble-owner" title={node.owner ? `owned by ${node.owner}` : "no owner recorded"}>{node.owner || (node.type === "Service" ? "no owner" : "")}</span>
      </div>
      <Handle type="source" position={Position.Bottom} className="port" />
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
function layout(data: GraphViewData): [FlowNode<Data>[], FlowEdge[]] {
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
      placed.push({ id: m.n.id, type: "bubble", position: { x: left, y: row * (H + GAP_Y) }, data: { node: m.n, focused: m.n.id === data.focus } });
    });
  });
  const edges = data.edges.map((e) => {
    const frame = e.role === "frame";
    const [source, target] = parentChild(e);
    return { id: `${e.type}:${e.from_id}:${e.to_id}`, source, target, className: `rel ${frame ? "frame" : "depends"}`,
      markerEnd: frame ? undefined : { type: MarkerType.ArrowClosed, width: 12, height: 12 } };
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

function Stepper({ label, value, max, onChange }: { label: string; value: number; max: number; onChange: (v: number) => void }) {
  return (
    <span className="stepper" title={`levels of ${label.toLowerCase()} drawn`}>
      <span className="small">{label}</span>
      <button type="button" className="clear" disabled={value <= 0} onClick={() => onChange(value - 1)}>−</button>
      <b>{value}</b>
      <button type="button" className="clear" disabled={value >= max} onClick={() => onChange(value + 1)}>+</button>
    </span>
  );
}

export function GraphView({ data, go, open }: { data: GraphViewData; go?: (args: GraphArgs, say: string) => void;
  open?: (id: string, name: string) => void }) {
  const [laid, laidEdges] = useMemo(() => layout(data), [data]);
  const [nodes, setNodes, onNodesChange] = useNodesState(laid);
  const [edges, setEdges, onEdgesChange] = useEdgesState(laidEdges);
  const [opened, setOpened] = useState<string[]>([]);
  useEffect(() => { setNodes(laid); setEdges(laidEdges); }, [laid, laidEdges, setNodes, setEdges]);   // props change, state follows
  useEffect(() => { setOpened([]); }, [data.focus]);                                                   // groups close when the focus moves
  const seen = Array.from(new Map(data.nodes.slice().sort((a, b) => bandOf(a) - bandOf(b)).map((n) => [lookOf(n.type, n.kind)[0], lookOf(n.type, n.kind)])).values());
  const focused = !!data.focus;
  const moveTo = (n: GNode) => go?.(focused ? { entity_id: n.id, up: data.up, down: data.down } : { entity_id: n.id },   // the estate has no depths
    `I clicked ${n.name} on the graph: ${facts(n)}.`);
  const depths = (up: number, down: number) => go?.({ entity_id: data.focus, up, down, open: opened },
    `I set the graph around ${data.focus_name} to ${up} level${up === 1 ? "" : "s"} of impact and ${down} of dependencies.`);
  const openGroup = (n: GNode) => { const next = [...opened, n.id]; setOpened(next);
    go?.({ entity_id: data.focus, up: data.up, down: data.down, open: next }, `I opened the ${n.name} around ${data.focus_name} on the canvas.`); };
  return (
    <div className="graph-view">
      <div className="graph-bar">
        {go && <button type="button" className="clear" disabled={!focused} onClick={() => go({}, "I moved the graph back to the estate on the canvas.")}>Estate</button>}
        {focused && open && <button type="button" className="clear" onClick={() => open(data.focus, data.focus_name)}>Open card</button>}
        {focused && go && <Stepper label="Impact" value={data.up} max={8} onChange={(v) => depths(v, data.down)} />}
        {focused && go && <Stepper label="Dependencies" value={data.down} max={8} onChange={(v) => depths(data.up, v)} />}
        <span className="hint small">{data.nodes.length === 0 ? "Nothing to draw yet."
          : focused ? "Above: what would go with it, up to the business · below: what it needs, down to the hosts · click moves, double click opens the card"
          : "Click a node to move to it · double click opens its card"}</span>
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
        <span className="hint"><b className="bubble-check current">✓</b> confirmed · <b className="bubble-check lapsed">✓</b> changed since · <b className="bubble-check none">○</b> not confirmed{focused ? " · line: contains · arrow: depends on" : ""}</span>
      </div>
    </div>
  );
}
