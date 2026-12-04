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
type Basis = { source: string; trusted: boolean; why?: string };

// how each type, and each kind of a type with kinds, reads and is coloured
const LOOK: Record<string, [string, string]> = {
  LineOfBusiness: ["Line of business", "#f59e0b"],
  "Service:business": ["Business service", "#A100FF"], "Service:technical": ["Technical service", "#3b82f6"],
  "Service:platform": ["Platform", "#0d9488"], "Service:infrastructure": ["Infrastructure", "#059669"],
  "Service:api": ["API", "#65a30d"], Service: ["Service", "#3b82f6"],
  "Contact:team": ["Team", "#6366f1"], "Contact:person": ["Person", "#ec4899"], "Contact:rota": ["On-call rota", "#c2410c"],
  Contact: ["Contact", "#6366f1"], Role: ["Role", "#7c3aed"],
  "Rule:notify": ["Notify rule", "#ea580c"], "Rule:limit": ["Limit rule", "#b91c1c"], Rule: ["Rule", "#ea580c"],
  Agreement: ["Agreement", "#d97706"], Signal: ["Signal", "#0891b2"], Action: ["Action", "#16a34a"],
};
const lookOf = (type: string, kind?: unknown) => LOOK[`${type}:${kind}`] || LOOK[type] || [type, "#94a3b8"];
/** What a thing is, as a card says it: "Service · platform", "Contact · person", "Agreement · sla". */
export const typeLabel = (type: string, kind?: unknown) => (kind ? `${type} · ${kind}` : lookOf(type)[0]);
const colourOf = (n?: { type: string; kind?: unknown }) => (n ? lookOf(n.type, n.kind)[1] : "#94a3b8");
const EDGE: Record<string, [string, number, string]> = { BELONGS_TO: ["#A100FF", 0.9, ""], DEPENDS_ON: ["#3b82f6", 0.8, "4 3"],
  OWNED_BY: ["#6366f1", 0.7, "1 3"], GOVERNED_BY: ["#f59e0b", 0.7, "5 2 1 2"], HAS: ["#0891b2", 0.7, "2 3"],
  NOTIFIES_VIA: ["#ea580c", 0.8, "6 2"], NOTIFIES: ["#ea580c", 0.7, "2 2"], MEASURED_BY: ["#d97706", 0.8, "3 2"] };
const TREE = new Set(["LineOfBusiness", "Service"]);
export const SOURCE: Record<string, string> = { servicenow_cmdb: "CMDB", itsi: "ITSI", workday: "Workday", pagerduty: "PagerDuty",
  ai: "AI" };
const REL: Record<string, string> = { BELONGS_TO: "belongs to", DEPENDS_ON: "depends on", OWNED_BY: "owned by", HAS: "signals",
  NOTIFIES_VIA: "notifies via", NOTIFIES: "notifies", GOVERNED_BY: "governed by", ON_ROTA: "on rota", EXPOSES: "exposes",
  HEADED_BY: "headed by", MEASURED_BY: "measured by", FILLED_BY: "filled by", LIMITS: "limits", APPROVED_BY: "approved by",
  ACTS_ON: "acts on", IF: "leads to" };
const HIDDEN = new Set(["id", "type", "name", "state", "sources", "records", "names", "by_source", "match", "settled", "asks",
  "estate", "basis", "missing", "waiting", "named_by", "trusted", "other_links", "aliases", "verified", "kind", "description", "monitor_id", "not_this"]);
const W = 64, H = 54;
const repeats = (v: unknown) => { const x = Number(v); return !x ? "no" : x === 1 ? "once" : `${x} times`; };
const LIVE = new Set(["operational", "active", "live", "in use", "in_use", "installed", "in production"]);

export function parse<T>(v: unknown, fallback: T): T {
  if (typeof v !== "string") return (v as T) ?? fallback;
  try { return JSON.parse(v) as T; } catch { return fallback; }
}
const srcs = (v: unknown) => parse<string[]>(v, []).map((s) => SOURCE[s] || s);
// a list of small entries (e.g. a KPI's levels) reads as "high at 1, critical at 3" (or "above 1" when a direction is given)
const entry = (e: unknown): string => {
  if (!e || typeof e !== "object" || Array.isArray(e)) return typeof e === "string" ? e : JSON.stringify(e);
  const { from: _from, ...plain } = e as Record<string, unknown>;
  if ("from" in (e as object)) return [`${plain.level ?? ""} from ${_from}`, ...Object.entries(plain).filter(([k]) => k !== "level").map(([, v]) => String(v))].join(" ");
  const { level, direction, value, ...rest } = e as Record<string, unknown>;
  const head = level !== undefined && value !== undefined ? `${level} ${direction ?? "at"} ${value}` : "";
  return [head, ...Object.entries(level !== undefined && value !== undefined ? rest : (e as object))
    .map(([, v]) => String(v))].filter(Boolean).join(" ");
};
const text = (v: unknown): string => {
  const x = typeof v === "string" && /^[[{]/.test(v) ? parse<unknown>(v, v) : v;
  if (Array.isArray(x) && x.some((e) => e && typeof e === "object" && "from" in e)) {
    // levels that each hold from a value up to the next: lowest first, the bottom level "below" the lowest value
    const at = (e: Record<string, unknown>) => Number(e.from);
    const ls = (x as Record<string, unknown>[]).filter((e) => e && "from" in e).sort((a, b) => at(a) - at(b));
    const bottom = (x as Record<string, unknown>[]).filter((e) => e && !("from" in e) && e.level);
    return [...bottom.map((e) => `${e.level} below ${ls[0]?.from}`), ...ls.map(entry)].join(", ");
  }
  return Array.isArray(x) ? x.map(entry).join(", ") : entry(x);
};

type Verified = { by: string; when: string; changed: string[] };
const DAY = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (stamp: string) => { const m = stamp.match(/(\d{4})(\d{2})(\d{2})T/); return m ? `${+m[3]} ${DAY[+m[2] - 1]}` : stamp; };
/** Whether a person verified a thing: yes, yes but a source has changed it since, or never. */
const verifyState = (n: GNode) => { const v = parse<Verified | null>(n.verified, null); return !v ? "never" : v.changed.length ? "changed" : "yes"; };
const verifyTitle = (n: GNode) => {
  const v = parse<Verified | null>(n.verified, null);
  return !v ? "not verified" : v.changed.length ? `verified by ${v.by}, changed since` : `verified by ${v.by}`;
};

function Verify({ n, decide, saving }: { n: GNode; decide: Decide; saving: boolean }) {
  const v = parse<Verified | null>(n.verified, null);
  const on = !!v && !v.changed.length;
  return (
    <div className="eg-verify">
      <button className={`eg-toggle${on ? " on" : ""}`} disabled={saving}
        onClick={() => decide({ kind: "verify", key: n.id, value: on ? "no" : "yes" })}
        title={on ? "take the verify back" : "I've looked at this thing and it's right"}>
        <span className="eg-knob" />{on ? `Verified · ${v!.by} · ${day(v!.when)}` : "Verify"}
      </button>
      {v && v.changed.length > 0 && (
        <div className="eg-why">was verified by {v.by} · {day(v.when)}; {v.changed.join("; ")}</div>)}
    </div>
  );
}

// --- search by name or alias -----------------------------------------------------------------------------------------

function Search({ nodes, go }: { nodes: GNode[]; go: (id: string) => void }) {
  const [q, setQ] = useState("");
  const hits = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return [];
    return nodes.map((n) => {
      const also = parse<{ name: string }[]>(n.aliases, []).map((a) => a.name);
      const on = n.name.toLowerCase().includes(s) ? null : also.find((a) => a.toLowerCase().includes(s));
      return n.name.toLowerCase().includes(s) || on ? { n, on } : null;
    }).filter((h): h is { n: GNode; on: string | null | undefined } => !!h)
      .sort((a, b) => Number(!!a.on) - Number(!!b.on) || a.n.name.localeCompare(b.n.name)).slice(0, 8);
  }, [q, nodes]);
  return (
    <div className="eg-search">
      <input value={q} placeholder="Search name or alias…" onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && hits[0]) { go(hits[0].n.id); setQ(""); } if (e.key === "Escape") setQ(""); }} />
      {hits.length > 0 && <div className="eg-hits">
        {hits.map(({ n, on }) => (
          <button key={n.id} onClick={() => { go(n.id); setQ(""); }}>
            <i className="eg-dot" style={{ background: colourOf(n) }} /><b>{n.name}</b>
            <span>{typeLabel(n.type, n.kind)}{on ? ` · also called ${on}` : ""}</span>
          </button>))}
      </div>}
    </div>
  );
}

// --- the graph ---------------------------------------------------------------------------------------------------------

function Dot({ data }: NodeProps) {
  const n = data.n as GNode;
  const waiting = Number(n.waiting || 0);
  const col = colourOf(n);
  return (
    <div className={`eg-node${data.picked ? " picked" : ""}${n.state === "gone" ? " gone" : ""}`}
      title={`${n.name} · ${typeLabel(n.type, n.kind)} · from ${srcs(n.sources).join(", ")}${waiting ? ` · ${waiting} waiting for you` : ""}`}>
      <Handle type="target" position={Position.Top} className="eg-handle" />
      {waiting > 0 && <span className="eg-badge">{waiting > 9 ? "9+" : waiting}</span>}
      <span className={`eg-vdot ${verifyState(n)}`} title={verifyTitle(n)} />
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
  // a notify rule's steps come with it
  const rules = edges.filter((e) => e.type === "NOTIFIES_VIA" && e.from === focus).map((e) => e.to);
  const steps = d.edges.filter((e) => e.type === "NOTIFIES" && rules.includes(e.from));
  steps.forEach((e) => ids.add(e.to));
  return { ids, edges: [...edges, ...steps] };
}

function layout(d: Data, byId: Record<string, GNode>, focus: string | null, picked: string | null) {
  const { ids, edges } = shown(d, focus);
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "TB", ranksep: focus ? 60 : 34, nodesep: focus ? 26 : 12, marginx: 16, marginy: 16 });
  g.setDefaultEdgeLabel(() => ({}));
  ids.forEach((id) => {
    const n = byId[id];
    g.setNode(id, { width: W, height: H, ...(n?.type === "LineOfBusiness" ? { rank: "min" }
      : n?.type === "Service" && n.kind === "infrastructure" ? { rank: "max" } : {}) });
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
      labelStyle: { fontSize: 7, fill: "#94a3b8" }, labelBgStyle: { fill: "#f8f7fb", fillOpacity: 0.85 }, labelBgPadding: [2, 1] as [number, number],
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
          <Search nodes={data?.nodes || []} go={go} />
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
        {drawn && <Legend shown={drawn.nodes.map((x) => x.data.n as GNode)} />}
        {picked && byId[picked] && data && (
          <div className="eg-card">
            <button className="eg-close" onClick={() => setPicked(null)} title="Close">×</button>
            <Card d={data} byId={byId} n={byId[picked]} go={go} decide={decide} saving={saving || !!data.running} />
          </div>)}
      </div>
    </div>
  );
}

/** One line: only the kinds drawn on screen, and what the verified dot means. */
function Legend({ shown }: { shown: GNode[] }) {
  const looks = new Map<string, [string, string]>();
  shown.forEach((n) => { const l = lookOf(n.type, n.kind); looks.set(l[0], l); });
  return (
    <div className="eg-legend">
      {[...looks.values()].map(([label, c]) => <span key={label}><i style={{ borderColor: c, background: c + "28" }} />{label}</span>)}
      <span className="eg-legend-sep">·</span>
      <span><b className="eg-vdot yes" />verified</span><span><b className="eg-vdot changed" />changed since</span>
      <span><b className="eg-vdot never" />not verified</span>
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
  const asks = parse<{ about: string; options: string[]; why: string; choice: string | null; single?: boolean }[]>(n.asks, []);
  const match = parse<{ reason: string; sure: boolean; decided: string | null; by: string } | null>(n.match, null);
  const aliases = parse<{ name: string; source: string; by?: string; record?: string }[]>(n.aliases, []);
  const notThis = parse<{ record: string; name: string; source: string | null; by: string | null; when: string | null }[]>(n.not_this, []);
  const [alias, setAlias] = useState("");
  const missing = parse<string[]>(n.missing, []);
  const others = parse<{ type: string; to: string; sources: string[] }[]>(n.other_links, []);
  const waiting = Number(n.waiting || 0);
  // lifecycle shows only when a thing isn't live
  const fields = Object.entries(n).filter(([k, v]) => !HIDDEN.has(k) && !(k === "lifecycle_state" && LIVE.has(String(v).toLowerCase())));
  const links = d.edges.filter((e) => e.from === n.id || e.to === n.id);
  const groups: Record<string, GEdge[]> = {};
  links.forEach((e) => {
    const other = byId[e.from === n.id ? e.to : e.from];
    const role = parse<unknown>(e.role, e.role);
    const roles = role ? ` (${Array.isArray(role) ? role.join(", ") : role})` : "";
    const k = `${other ? lookOf(other.type, other.kind)[0] : "?"} · ${e.from === n.id ? `${REL[e.type] || e.type}${roles}` : `${REL[e.type] || e.type}${roles} (from)`}`;
    (groups[k] = groups[k] || []).push(e);
  });
  const col = colourOf(n);
  const tag = (src: string, trusted: boolean) => <span className={`eg-tag${trusted ? "" : " warn"}`}
    title={trusted ? "the trusted source" : "a fallback: the trusted source doesn't give it"}>{SOURCE[src] || src}{trusted ? "" : " (fallback)"}</span>;

  return (
    <div className="eg-cardbody">
      <div className="eg-identity" style={{ borderLeftColor: col }}>
        <div className="eg-type" style={{ color: col }}>{typeLabel(n.type, n.kind)}{basis.kind?.source === "ai" && <span className="eg-tag" title={`the AI's call: ${basis.kind.why || ""}${bySource.kind ? ` (${Object.entries(bySource.kind).filter(([k]) => k !== "ai").map(([k, v]) => `${SOURCE[k] || k} says ${v}`).join(", ")})` : ""}`}> AI</span>}{n.state === "gone" ? " · gone from every source" : ""}</div>
        <div className="eg-name">{n.name} {waiting > 0 && <span style={{ color: "#f59e0b" }} title="waiting for you">●</span>}</div>
        {typeof n.description === "string" && n.description && <div className="eg-desc">{n.description}</div>}
        <div className="eg-from">From {srcs(n.sources).join(", ")}</div>
        <Verify n={n} decide={decide} saving={saving} />
      </div>

      <div className="eg-section">
        <div className="eg-section-label">Also called</div>
        <div className="eg-aliases">
          {aliases.map((a) => <span key={a.name} className="eg-alias">{a.name} <span className="eg-tag">{a.source === "person" ? a.by || "a person" : SOURCE[a.source] || a.source}</span>
            {a.source === "person"
              ? <button className="eg-x" disabled={saving} title="take this alias off" onClick={() => decide({ kind: "alias_off", key: n.id, value: a.name })}>×</button>
              : a.record && <button className="eg-x" disabled={saving} title="not this: this record isn't this thing; split it off"
                  onClick={() => decide({ kind: "not_this", key: n.id, about: a.record!, value: "yes" })}>×</button>}</span>)}
          <form onSubmit={(e) => { e.preventDefault(); if (alias.trim()) { decide({ kind: "alias", key: n.id, value: alias.trim() }); setAlias(""); } }}>
            <input className="eg-alias-in" value={alias} disabled={saving} placeholder="+ alias" onChange={(e) => setAlias(e.target.value)} />
          </form>
        </div>
        {notThis.map((x) => <div key={x.record} className="eg-why">Not this: {x.name}{x.source ? ` (${SOURCE[x.source] || x.source})` : ""}
          {x.by ? `, said by ${x.by}` : ""}{x.when ? ` · ${day(x.when)}` : ""}{" "}
          <button className="eg-link" disabled={saving} onClick={() => decide({ kind: "not_this", key: n.id, about: x.record, value: "no" })}>undo</button></div>)}
      </div>

      {asks.filter((a) => !a.choice).map((a) => (
        <div key={a.about} className="eg-section eg-ask">
          <div className="eg-section-label" style={{ color: "#b45309" }}>Needs you · {a.about}</div>
          {a.why && <div className="eg-why">{a.why}</div>}
          {a.options.map((o) => <div key={o} className="eg-row"><span className="eg-val">{o}</span>
            <button className="eg-use" disabled={saving} onClick={() => decide({ kind: "ask", key: n.id, about: a.about, value: o })}>Use</button></div>)}
          {!a.single && <button className="eg-link" disabled={saving} onClick={() => decide({ kind: "ask", key: n.id, about: a.about, value: "both" })}>both stand</button>}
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
                <span className="eg-val">{k === "repeats" ? repeats(v) : text(v)}{diff && <button className="eg-link" title="the other sources say otherwise" onClick={() => setOpen(open === k ? null : k)}> ▾</button>}</span>
                {bs && tag(bs.source, bs.trusted)}
              </div>
              {open === k && diff && <div className="eg-disagree">
                {Object.entries(diff).map(([s, x]) => <div key={s} className="eg-row"><span className="eg-key">{SOURCE[s] || s}</span>
                  <span className="eg-val">{text(x)}</span></div>)}
              </div>}
            </div>);
        })}
        {missing.filter((f) => !HIDDEN.has(f) || f === "description").map((f) => <div key={f} className="eg-row">
          <span className="eg-key">{f.replace(/_/g, " ")}</span><span className="eg-missing">tbd</span></div>)}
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
                  <i className="eg-dot" style={{ background: colourOf(other) }} />
                  <span className="eg-linkname">{other?.name || "?"}
                    {e.type === "NOTIFIES" && e.step ? ` (step ${e.step}${e.after_minutes ? `, after ${e.after_minutes} min` : ""})` : ""}</span>
                  <span className="eg-tag">{srcs(e.sources).join(" · ")}</span>
                  <span className="eg-chev">›</span>
                </div>);
            })}
          </div>))}
        {!links.length && <div className="eg-missing">none yet</div>}
        {n.type === "Agreement" && !links.some((e) => e.type === "MEASURED_BY") && <div className="eg-row">
          <span className="eg-why" style={{ margin: 0 }}>Not measured: no KPI measures this agreement</span></div>}
        {others.length > 0 && <>
          <div className="eg-slot" style={{ color: "#94a3b8" }}>Other sources say (not shown)</div>
          {others.map((o, i) => <div key={i} className="eg-row"><span className="eg-why" style={{ margin: 0 }}>
            {REL[o.type] || o.type} {o.to} · {srcs(o.sources).join(", ")}</span></div>)}
        </>}
      </div>
    </div>
  );
}
