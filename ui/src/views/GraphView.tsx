// A controlled picture of the graph: the estate, or a focus with its chain up and one lens. Click a node to move the
// focus to it, double click to open its card. Containment runs top to bottom, so a line of business sits at the top.
import { useEffect, useMemo } from "react";
import { ReactFlow, Background, Controls, Handle, Position, useNodesState, useEdgesState, MarkerType,
  type Node as FlowNode, type Edge as FlowEdge, type NodeProps } from "@xyflow/react";
import dagre from "@dagrejs/dagre";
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

/** Dagre lays the picture out top to bottom. A frame edge is drawn parent above child: BELONGS_TO runs child → parent
 *  in the graph, so it is turned round; a DEPENDS_ON frame edge already runs parent → child. Lens edges keep their
 *  direction and carry their name. */
const parentChild = (e: GEdge): [string, string] => e.type === "BELONGS_TO" ? [e.to_id, e.from_id] : [e.from_id, e.to_id];
function layout(data: GraphViewData): [FlowNode<Data>[], FlowEdge[]] {
  const g = new dagre.graphlib.Graph().setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: "TB", nodesep: 24, ranksep: 56 });
  for (const n of data.nodes) g.setNode(n.id, { width: W, height: H });
  for (const e of data.edges) { const [a, b] = e.role === "frame" ? parentChild(e) : [e.from_id, e.to_id]; g.setEdge(a, b); }
  dagre.layout(g);
  const nodes = data.nodes.map((n) => {
    const p = g.node(n.id);
    return { id: n.id, type: "bubble", position: { x: p.x - W / 2, y: p.y - H / 2 }, data: { node: n, focused: n.id === data.focus } };
  });
  const edges = data.edges.map((e) => {
    const frame = e.role === "frame";
    const [source, target] = frame ? parentChild(e) : [e.from_id, e.to_id];
    return { id: `${e.type}:${e.from_id}:${e.to_id}`, source, target,
      label: frame ? "" : REL[e.type] || e.type.toLowerCase(), className: `rel ${frame ? "frame" : "lens"}`,
      markerEnd: frame ? undefined : { type: MarkerType.ArrowClosed, width: 14, height: 14 } };
  });
  return [nodes, edges];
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
