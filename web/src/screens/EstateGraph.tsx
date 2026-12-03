import { useEffect, useMemo, useState } from "react";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps,
  type ReactFlowInstance } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "@dagrejs/dagre";
import { post } from "../api";
import { ErrorNote, useData } from "../components";
import { when } from "./Estate";

// The Estate graph tab (#/estate-graph, #/estate-graph?focus=<id>): the estate as FalkorDB holds it, in the style of
// enterprise intelligence's canvas. The overview shows the services, platforms and hosts top to bottom; clicking a
// thing focuses on it and its neighbours (Back and Overview return). Each thing is a dot in its type's colour. The card
// shows the trusted source's values and links (the trust table on the Estate tab), with where each came from; a person
// is asked only about unsure matches and real contradictions (the amber badge).

type GNode = { id: string; type: string; name: string; state?: string; [k: string]: unknown };
type GEdge = { type: string; from: string; to: string; state?: string; [k: string]: unknown };
type Build = { build: string; things: number; links: number; matched: number };
type Data = { nodes: GNode[]; edges: GEdge[]; build: Build | null; running: boolean };
type Basis = { source: string; trusted: boolean };

export const TYPE_COLOUR: Record<string, string> = { LineOfBusiness: "#f59e0b", BusinessService: "#A100FF",
  TechnicalService: "#3b82f6", Platform: "#0d9488", Infrastructure: "#059669", Team: "#6366f1", Person: "#ec4899",
  API: "#65a30d", Agreement: "#d97706", Signal: "#0891b2", EscalationPolicy: "#ea580c", Schedule: "#c2410c" };
const colour = (t: string) => TYPE_COLOUR[t] || "#94a3b8";
const EDGE: Record<string, [string, number, string]> = { BELONGS_TO: ["#A100FF", 0.9, ""], DEPENDS_ON: ["#3b82f6", 0.8, "4 3"],
  OWNED_BY: ["#6366f1", 0.7, "1 3"], GOVERNED_BY: ["#f59e0b", 0.7, "5 2 1 2"], HAS: ["#0891b2", 0.7, "2 3"],
  PAGED_VIA: ["#ea580c", 0.8, "6 2"], ESCALATES_TO: ["#ea580c", 0.7, "2 2"] };
const TREE = new Set(["LineOfBusiness", "BusinessService", "TechnicalService", "Platform", "Infrastructure", "API"]);
export const SOURCE: Record<string, string> = { servicenow_cmdb: "CMDB", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty" };
export const TYPE: Record<string, string> = { LineOfBusiness: "Line of business", BusinessService: "Business service",
  TechnicalService: "Technical service", Platform: "Platform", Infrastructure: "Infrastructure", API: "API", Team: "Team",
  Person: "Person", Signal: "Signal", EscalationPolicy: "Escalation policy", Schedule: "Schedule", Agreement: "Agreement" };
const REL: Record<string, string> = { BELONGS_TO: "belongs to", DEPENDS_ON: "depends on", OWNED_BY: "owned by", HAS: "Signals",
  PAGED_VIA: "paged via", ESCALATES_TO: "escalates to", GOVERNED_BY: "governed by", ON_ROTA: "on rota" };
const HIDDEN = new Set(["id", "type", "name", "state", "sources", "records", "names", "by_source", "match", "settled", "asks",
  "estate", "basis", "missing", "waiting", "named_by", "trusted", "other_links", "aliases"]);
const W = 64, H = 54;

export function parse<T>(v: unknown, fallback: T): T {
  if (typeof v !== "string") return (v as T) ?? fallback;
  try { return JSON.parse(v) as T; } catch { return fallback; }
}
const srcs = (v: unknown) => parse<string[]>(v, []).map((s) => SOURCE[s] || s);
const text = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));

// --- the graph ---------------------------------------------------------------------------------------------------------

function Dot({ data }: NodeProps) {
  const n = data.n as GNode;
  const waiting = Number(n.waiting || 0);
  const col = colour(n.type);
  return (
    <div className={`eg-node${data.picked ? " picked" : ""}${n.state === "gone" ? " gone" : ""}`}
      title={`${n.name} · ${TYPE[n.type] || n.type} · from ${srcs(n.sources).join(", ")}${waiting ? ` · ${waiting} waiting for you` : ""}`}>
      <Handle type="target" position={Position.Top} className="eg-handle" />
      {waiting > 0 && <span className="eg-badge">{waiting > 9 ? "9+" : waiting}</span>}
      <svg width="16" height="16"><circle cx="8" cy="8" r="6" fill={col + "28"} stroke={col} strokeWidth="1.6" /></svg>
      <div className="eg-label">{n.name}</div>
      <Handle type="source" position={Position.Bottom} className="eg-handle" />
    </div>
  );
}
const NODE_TYPES = { dot: Dot };

function shown(d: Data, focus: string | null): { ids: Set<string>; edges: GEdge[] } {
  if (!focus) {
    const ids = new Set(d.nodes.filter((n) => TREE.has(n.type)).map((n) => n.id));
    return { ids, edges: d.edges.filter((e) => ids.has(e.from) && ids.has(e.to) && ["BELONGS_TO", "DEPENDS_ON"].includes(e.type)) };
  }
  const edges = d.edges.filter((e) => e.from === focus || e.to === focus);
  const ids = new Set([focus, ...edges.flatMap((e) => [e.from, e.to])]);
  // a policy's escalation steps come with it
  const policies = edges.filter((e) => e.type === "PAGED_VIA" && e.from === focus).map((e) => e.to);
  const steps = d.edges.filter((e) => e.type === "ESCALATES_TO" && policies.includes(e.from));
  steps.forEach((e) => ids.add(e.to));
  return { ids, edges: [...edges, ...steps] };
}

function layout(d: Data, byId: Record<string, GNode>, focus: string | null, picked: string | null) {
  const { ids, edges } = shown(d, focus);
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "TB", ranksep: focus ? 60 : 34, nodesep: focus ? 26 : 12, marginx: 16, marginy: 16 });
  g.setDefaultEdgeLabel(() => ({}));
  ids.forEach((id) => {
    const t = byId[id]?.type;
    g.setNode(id, { width: W, height: H, ...(t === "LineOfBusiness" ? { rank: "min" } : t === "Infrastructure" ? { rank: "max" } : {}) });
  });
  // top to bottom: a parent above what belongs to it, a thing above what it depends on, owns or is paged by
  const down = (e: GEdge) => (e.type === "BELONGS_TO" || e.type === "ON_ROTA" ? [e.to, e.from] : [e.from, e.to]);
  edges.forEach((e) => { const [a, b] = down(e); if (ids.has(a) && ids.has(b)) g.setEdge(a, b); });
  dagre.layout(g);
  const nodes: Node[] = [...ids].filter((id) => byId[id]).map((id) => {
    const p = g.node(id);
    return { id, type: "dot", position: { x: p.x - W / 2, y: p.y - H / 2 }, data: { n: byId[id], picked: id === picked } };
  });
  const es: Edge[] = edges.filter((e) => byId[e.from] && byId[e.to]).map((e) => {
    const [stroke, width, dash] = EDGE[e.type] || ["#64748b", 0.6, ""];
    const [a, b] = down(e);
    return { id: `${e.type}:${e.from}>${e.to}`, source: a, target: b, label: focus ? REL[e.type] || e.type : undefined,
      labelStyle: { fontSize: 9, fill: "#64748b" }, labelBgStyle: { fill: "#f8f7fb" },
      markerEnd: { type: MarkerType.ArrowClosed, width: 10, height: 10, color: stroke },
      style: { stroke, strokeWidth: width * 1.4, strokeDasharray: e.state === "denied" ? "3 3" : dash,
        opacity: e.state === "denied" ? 0.3 : 0.6 } };
  });
  return { nodes, edges: es };
}

// --- the page ----------------------------------------------------------------------------------------------------------

function focusFromHash(): string | null {
  const q = window.location.hash.split("?")[1];
  return q ? new URLSearchParams(q).get("focus") : null;
}

export default function EstateGraphScreen() {
  const d = useData<Data>("/api/estate/graph");
  const [focus, setFocus] = useState<string | null>(focusFromHash());
  const [picked, setPicked] = useState<string | null>(focusFromHash());
  const [history, setHistory] = useState<[string | null, string | null][]>([]);
  const [flow, setFlow] = useState<ReactFlowInstance | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const data = d.data;
  const byId = useMemo(() => Object.fromEntries((data?.nodes || []).map((n) => [n.id, n])), [data]);
  const drawn = useMemo(() => (data && data.nodes.length ? layout(data, byId, focus, picked) : null), [data, byId, focus, picked]);
  useEffect(() => { if (flow && drawn) setTimeout(() => flow.fitView({ padding: 0.15, duration: 400, maxZoom: 1.6 }), 0); },
    [flow, focus, !!drawn]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {                       // while a build runs (after a decision too), look again every few seconds
    if (!data?.running) { setSaving(false); return; }
    const t = setInterval(d.reload, 2000);
    return () => clearInterval(t);
  }, [data?.running]);   // eslint-disable-line react-hooks/exhaustive-deps

  const go = (id: string | null) => {
    setHistory((h) => [...h, [focus, picked]]);
    setFocus(id); setPicked(id);
  };
  const back = () => {
    const last = history[history.length - 1];
    if (!last) return;
    setHistory((h) => h.slice(0, -1));
    setFocus(last[0]); setPicked(last[1]);
  };
  const decide = async (body: Record<string, string>) => {
    setErr(null); setSaving(true);
    try { await post("/api/estate/decide", body); } catch (e) { setErr(e); setSaving(false); }
    setTimeout(d.reload, 400);
  };
  const build = async () => {
    setErr(null);
    try { await post("/api/estate/build"); } catch (e) { setErr(e); }
    d.reload();
  };
  const b = data?.build;

  return (
    <div className="eg-page">
      <div className="eg-zone">
        <div className="eg-controls">
          {history.length > 0 && <button className="eg-pill" onClick={back} title="Back">←</button>}
          {focus && byId[focus] && <span className="eg-focus">{byId[focus].name}</span>}
          <button className="eg-pill" onClick={() => { setHistory([]); setFocus(null); setPicked(null); }}>Overview</button>
          <span className="eg-status">{b ? `Built ${when(b.build)} · ${b.things} things · ${b.links} links` : "Not built yet"}
            {data?.running ? " · updating…" : ""}</span>
          <button className="eg-pill" disabled={!!data?.running} onClick={build}>{data?.running ? "Building…" : "Build estate"}</button>
        </div>
        <ErrorNote error={err || d.error} />
        {data && !data.nodes.length && <div className="eg-empty"><span>◈</span>No estate yet. Build it from the sources' loads.</div>}
        {drawn && <ReactFlow nodes={drawn.nodes} edges={drawn.edges} nodeTypes={NODE_TYPES} minZoom={0.1} maxZoom={3}
          onInit={setFlow} onNodeClick={(_, n) => go(n.id)} onPaneClick={() => setPicked(null)} proOptions={{ hideAttribution: true }}>
          <Background color="#e2e8f0" gap={24} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>}
        <Legend />
        {picked && byId[picked] && data && (
          <div className="eg-card">
            <button className="eg-close" onClick={() => setPicked(null)} title="Close">×</button>
            <Card d={data} byId={byId} n={byId[picked]} go={go} decide={decide} saving={saving || !!data.running} />
          </div>)}
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div className="eg-legend">
      <span className="eg-legend-pill">? Legend</span>
      <div className="eg-legend-body">
        {Object.entries(TYPE_COLOUR).map(([t, c]) => <span key={t}><i style={{ borderColor: c, background: c + "28" }} />{TYPE[t] || t}</span>)}
        <div className="eg-legend-bars">
          <span><b style={{ background: "#f59e0b", width: 10, height: 8, borderRadius: 6 }} />waiting for you: an unsure match or a contradiction</span>
          <span>Each thing shows its trusted source's facts (the trust table on the Estate tab).</span>
        </div>
      </div>
    </div>
  );
}

// --- the card ----------------------------------------------------------------------------------------------------------

type Decide = (b: Record<string, string>) => void;

function Card({ d, byId, n, go, decide, saving }: { d: Data; byId: Record<string, GNode>; n: GNode; go: (id: string) => void;
  decide: Decide; saving: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const basis = parse<Record<string, Basis>>(n.basis, {});
  const bySource = parse<Record<string, Record<string, unknown>>>(n.by_source, {});
  const asks = parse<{ about: string; options: string[]; why: string; choice: string | null }[]>(n.asks, []);
  const match = parse<{ reason: string; sure: boolean; decided: string | null; by: string } | null>(n.match, null);
  const aliases = parse<{ name: string; source: string }[]>(n.aliases, []);
  const [alias, setAlias] = useState("");
  const missing = parse<string[]>(n.missing, []);
  const others = parse<{ type: string; to: string; sources: string[] }[]>(n.other_links, []);
  const waiting = Number(n.waiting || 0);
  const fields = Object.entries(n).filter(([k]) => !HIDDEN.has(k));
  const links = d.edges.filter((e) => e.from === n.id || e.to === n.id);
  const groups: Record<string, GEdge[]> = {};
  links.forEach((e) => {
    const other = byId[e.from === n.id ? e.to : e.from];
    const k = `${TYPE[other?.type] || other?.type || "?"} · ${e.from === n.id ? REL[e.type] || e.type : `${REL[e.type] || e.type} (from)`}`;
    (groups[k] = groups[k] || []).push(e);
  });
  const col = colour(n.type);
  const tag = (src: string, trusted: boolean) => <span className={`eg-tag${trusted ? "" : " warn"}`}
    title={trusted ? "the trusted source" : "a fallback: the trusted source doesn't give it"}>{SOURCE[src] || src}{trusted ? "" : " (fallback)"}</span>;

  return (
    <div className="eg-cardbody">
      <div className="eg-identity" style={{ borderLeftColor: col }}>
        <div className="eg-type" style={{ color: col }}>{TYPE[n.type] || n.type}{n.state === "gone" ? " · gone from every source" : ""}</div>
        <div className="eg-name">{n.name} {waiting > 0 && <span style={{ color: "#f59e0b" }} title="waiting for you">●</span>}</div>
        <div className="eg-from">From {srcs(n.sources).join(", ")}</div>
      </div>

      <div className="eg-section">
        <div className="eg-section-label">Also called</div>
        <div className="eg-aliases">
          {aliases.map((a) => <span key={a.name} className="eg-alias">{a.name} <span className="eg-tag">{a.source === "person" ? "a person" : SOURCE[a.source] || a.source}</span></span>)}
          <form onSubmit={(e) => { e.preventDefault(); if (alias.trim()) { decide({ kind: "alias", key: n.id, value: alias.trim() }); setAlias(""); } }}>
            <input className="eg-alias-in" value={alias} disabled={saving} placeholder="+ alias" onChange={(e) => setAlias(e.target.value)} />
          </form>
        </div>
      </div>

      {asks.filter((a) => !a.choice).map((a) => (
        <div key={a.about} className="eg-section eg-ask">
          <div className="eg-section-label" style={{ color: "#b45309" }}>Needs you · {a.about}</div>
          {a.why && <div className="eg-why">{a.why}</div>}
          {a.options.map((o) => <div key={o} className="eg-row"><span className="eg-val">{o}</span>
            <button className="eg-use" disabled={saving} onClick={() => decide({ kind: "ask", key: n.id, about: a.about, value: o })}>Use</button></div>)}
          <button className="eg-link" disabled={saving} onClick={() => decide({ kind: "ask", key: n.id, about: a.about, value: "both" })}>both stand</button>
        </div>))}

      {match && !match.sure && !match.decided && (
        <div className="eg-section eg-ask">
          <div className="eg-section-label" style={{ color: "#b45309" }}>Needs you · are these one thing?</div>
          <div className="eg-why">{parse<string[]>(n.names, []).join(" · ")}. The AI is unsure: {match.reason}</div>
          <div className="eg-row">
            <button className="eg-use" disabled={saving} onClick={() => decide({ kind: "match", key: n.id, value: "same" })}>Same thing</button>
            <button className="eg-link" disabled={saving} onClick={() => decide({ kind: "match", key: n.id, value: "different" })}>different things</button></div>
        </div>)}

      <div className="eg-section">
        <div className="eg-section-label">Fields</div>
        {fields.map(([k, v]) => {
          const bs = basis[k];
          const diff = bySource[k];
          return (
            <div key={k}>
              <div className="eg-row">
                <span className="eg-key">{k.replace(/_/g, " ")}</span>
                <span className="eg-val">{text(v)}{diff && <button className="eg-link" title="the other sources say otherwise" onClick={() => setOpen(open === k ? null : k)}> ▾</button>}</span>
                {bs && tag(bs.source, bs.trusted)}
              </div>
              {open === k && diff && <div className="eg-disagree">
                {Object.entries(diff).map(([s, x]) => <div key={s} className="eg-row"><span className="eg-key">{SOURCE[s] || s}</span>
                  <span className="eg-val">{text(x)}</span></div>)}
              </div>}
            </div>);
        })}
        {missing.map((f) => <div key={f} className="eg-row"><span className="eg-key">{f.replace(/_/g, " ")}</span>
          <span className="eg-missing">—</span><span className="eg-tag">no source gives it</span></div>)}
      </div>

      <div className="eg-section">
        <div className="eg-section-label">Links</div>
        {Object.entries(groups).map(([g, es]) => (
          <div key={g}>
            <div className="eg-slot">{g}</div>
            {es.map((e) => {
              const other = byId[e.from === n.id ? e.to : e.from];
              return (
                <div key={`${e.type}${e.from}${e.to}`} className="eg-row eg-linkrow" onClick={() => other && go(other.id)} style={{ cursor: "pointer" }}>
                  <i className="eg-dot" style={{ background: colour(other?.type || "") }} />
                  <span className="eg-linkname">{other?.name || "?"}
                    {e.type === "ESCALATES_TO" && e.level ? ` (level ${e.level}${e.delay ? `, ${e.delay} min` : ""})` : ""}</span>
                  <span className="eg-tag">{srcs(e.sources).join(" · ")}</span>
                  <span className="eg-chev">›</span>
                </div>);
            })}
          </div>))}
        {!links.length && <div className="eg-missing">none yet</div>}
        {others.length > 0 && <>
          <div className="eg-slot" style={{ color: "#94a3b8" }}>Other sources say (not shown)</div>
          {others.map((o, i) => <div key={i} className="eg-row"><span className="eg-why" style={{ margin: 0 }}>
            {REL[o.type] || o.type} {o.to} · {srcs(o.sources).join(", ")}</span></div>)}
        </>}
      </div>
    </div>
  );
}
