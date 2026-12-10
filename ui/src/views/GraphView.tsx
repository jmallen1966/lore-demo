// A controlled picture of the graph: the estate, or a focus with its chain up and one lens. Click a node to move the
// focus to it, double click to open its card. The picture reads top to bottom by kind: lines of business, business
// services, offerings, technical services, platforms, infrastructure, then everything else.
import { useEffect, useMemo } from "react";
import { ReactFlow, Background, Controls, Handle, Position, useNodesState, useEdgesState, MarkerType,
  type Node as FlowNode, type Edge as FlowEdge, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { lookOf, REL } from "./Entity";

type GNode = { id: string; type: string; kind: string; name: string; tier: string; role: string; below: number; more: number };
type GEdge = { type: string; from_id: string; to_id: string; role: string };
export type GraphViewData = { focus: string; focus_name: string; lens: string; nodes: GNode[]; edges: GEdge[] };

const LENSES: [string, string][] = [["contains", "Contains"], ["depends", "Depends"], ["owns", "Owners"], ["signals", "Signals"]];
const W = 180, H = 44;

type Data = { node: GNode; focused: boolean };

function Bubble({ data }: NodeProps<FlowNode<Data>>) {
  const { node, focused } = data;
  const [label, colour] = lookOf(node.type, node.kind);
  const note = node.below > 0 ? `${node.below} below` : node.more > 0 ? `${node.more} more` : "";
  return (
    <div className={`bubble${focused ? " focused" : ""}`} style={{ borderColor: colour }} title={`${label}${node.tier ? ` · tier ${node.tier}` : ""}`}>
      <Handle type="target" position={Position.Top} className="port" />
      <i className="card-dot" style={{ background: colour }} />
      <span className="bubble-name">{node.name || node.id}</span>
      {note && <span className="bubble-note">{note}</span>}
      <Handle type="source" position={Position.Bottom} className="port" />
    </div>
  );
}
const TYPES = { bubble: Bubble };

/** Every edge as parent above child. A frame edge is containment: BELONGS_TO runs child → parent in the graph, so it
 *  is turned round; a DEPENDS_ON frame edge already runs parent → child. A lens edge keeps its direction. */
const parentChild = (e: GEdge): [string, string] => e.role === "frame" && e.type === "BELONGS_TO" ? [e.to_id, e.from_id] : [e.from_id, e.to_id];

const BANDS = ["LineOfBusiness", "Service:business", "Service:offering", "Service:technical", "Service:platform", "Service:infrastructure"];
const bandOf = (n: GNode) => { const i = BANDS.indexOf(`${n.type}:${n.kind}`); return i >= 0 ? i : BANDS.indexOf(n.type) >= 0 ? BANDS.indexOf(n.type) : BANDS.length; };
const GAP_X = 24, GAP_Y = 56;

/** Rows by kind: each node sits in its kind's band, and a chain inside one band, a technical service that depends on
 *  another, stacks as sub-rows by the longest such chain above it. Within a row, nodes sit under the mean position of
 *  their parents in the rows above, so lines stay short; then the row is spread evenly and centred. */
function layout(data: GraphViewData): [FlowNode<Data>[], FlowEdge[]] {
  const byId = new Map(data.nodes.map((n) => [n.id, n]));
  const pairs = data.edges.map(parentChild).filter(([a, b]) => byId.has(a) && byId.has(b) && a !== b);
  const parents = new Map<string, string[]>();
  for (const [a, b] of pairs) parents.set(b, [...(parents.get(b) || []), a]);
  const depth = new Map<string, number>();                     // sub-row: longest chain of same-band parents, cycles cut
  const depthOf = (id: string, seen: Set<string>): number => {
    if (depth.has(id)) return depth.get(id)!;
    if (seen.has(id)) return 0;
    seen.add(id);
    const band = bandOf(byId.get(id)!);
    const d = Math.max(0, ...(parents.get(id) || []).filter((p) => bandOf(byId.get(p)!) === band).map((p) => depthOf(p, seen) + 1));
    depth.set(id, d);
    return d;
  };
  for (const n of data.nodes) depthOf(n.id, new Set());
  const rowKey = (n: GNode) => bandOf(n) * 1000 + depth.get(n.id)!;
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
    return { id: `${e.type}:${e.from_id}:${e.to_id}`, source, target,
      label: frame ? "" : REL[e.type] || e.type.toLowerCase(), className: `rel ${frame ? "frame" : "lens"}`,
      markerEnd: frame ? undefined : { type: MarkerType.ArrowClosed, width: 14, height: 14 } };
  });
  return [placed, edges];
}

export function GraphView({ data, focus, open }: { data: GraphViewData; focus?: (id: string, name: string, lens: string) => void;
  open?: (id: string, name: string) => void }) {
  const [laid, laidEdges] = useMemo(() => layout(data), [data]);
  const [nodes, setNodes, onNodesChange] = useNodesState(laid);
  const [edges, setEdges, onEdgesChange] = useEdgesState(laidEdges);
  useEffect(() => { setNodes(laid); setEdges(laidEdges); }, [laid, laidEdges, setNodes, setEdges]);   // props change, state follows
  const seen = Array.from(new Set(data.nodes.map((n) => lookOf(n.type, n.kind).join("\u0000")))).map((s) => s.split("\u0000"));
  return (
    <div className="graph-view">
      <div className="graph-bar">
        {focus && <button type="button" className="clear" disabled={!data.focus} onClick={() => focus("", "", "contains")}>Estate</button>}
        {data.focus && focus && LENSES.map(([lens, label]) => (
          <button key={lens} type="button" className={`clear${data.lens === lens ? " on" : ""}`} disabled={data.lens === lens}
            onClick={() => focus(data.focus, data.focus_name, lens)}>{label}</button>
        ))}
        <span className="hint small">{data.nodes.length === 0 ? "Nothing to draw yet." : "Click a node to move to it · double click opens its card"}</span>
      </div>
      <div className="graph-area">
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={TYPES} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
          fitView fitViewOptions={{ padding: 0.2, maxZoom: 1.2 }} minZoom={0.2} proOptions={{ hideAttribution: true }}
          nodesConnectable={false} elementsSelectable={false} colorMode="dark"
          onNodeClick={(_, n) => { const d = n.data as Data; if (d.node.id !== data.focus) focus?.(d.node.id, d.node.name, "contains"); }}
          onNodeDoubleClick={(_, n) => { const d = n.data as Data; open?.(d.node.id, d.node.name); }}>
          <Background gap={24} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <div className="graph-legend">
        {seen.map(([label, colour]) => <span key={label}><i className="card-dot" style={{ background: colour }} />{label}</span>)}
      </div>
    </div>
  );
}
