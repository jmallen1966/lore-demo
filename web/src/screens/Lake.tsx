import { useEffect, useRef, useState } from "react";
import { get } from "../api";
import { ErrorNote, useData } from "../components";
import type { Route } from "../main";
import { Md } from "./Md";

// The data lake explorer: read-only. Folders and files at one level, and a viewer for the chosen file.
// The folder and file are in the address (#/lake?prefix=...&key=...), so a link opens the same view.

type Info = { store: string; endpoint: string; bucket: string; prefix: string };
type Listing = { prefix: string; where: string; info: Info; folders: string[]; files: { key: string; size: number; modified: string }[] };
type Obj = { key: string; uri: string; size: number; truncated: boolean; text: string };

const name = (k: string) => k.replace(/\/$/, "").split("/").pop() || k;
// A time shown in the browser's time zone, so records stored with different offsets read alike.
const when = (iso: string) => {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso.slice(0, 16).replace("T", " ");
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
};
const size = (n: number) => (n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);

function nav(prefix: string, key?: string) {
  const q = new URLSearchParams();
  if (prefix) q.set("prefix", prefix);
  if (key) q.set("key", key);
  window.location.hash = "#/lake" + (q.toString() ? "?" + q.toString() : "");
}

// The file panel on the left: dragged wider or narrower by its edge, or collapsed to a strip. Both are kept in the
// browser, so the panel opens as it was left.
const store = { get: (k: string) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* not kept */ } } };
function usePanel() {
  const [width, setWidth] = useState(() => Number(store.get("lore-lake-width")) || 460);
  const [collapsed, setCollapsed] = useState(() => store.get("lore-lake-collapsed") === "1");
  const drag = useRef<{ x: number; w: number } | null>(null);
  useEffect(() => {
    const move = (e: MouseEvent) => {
      if (!drag.current) return;
      const w = Math.max(240, Math.min(window.innerWidth * 0.8, drag.current.w + e.clientX - drag.current.x));
      setWidth(w);
    };
    const up = () => { if (drag.current) { drag.current = null; document.body.style.cursor = ""; } };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
  }, []);
  useEffect(() => { store.set("lore-lake-width", String(Math.round(width))); }, [width]);
  useEffect(() => { store.set("lore-lake-collapsed", collapsed ? "1" : "0"); }, [collapsed]);
  const start = (e: React.MouseEvent) => { e.preventDefault(); drag.current = { x: e.clientX, w: width }; document.body.style.cursor = "col-resize"; };
  return { width, collapsed, setCollapsed, start };
}

// The file list's columns, each widened or narrowed by dragging its heading's right edge; kept in the browser too.
type Col = "name" | "size" | "written";
const COLS: [Col, string][] = [["name", "Name"], ["size", "Size"], ["written", "Written"]];
const COL_DEFAULT: Record<Col, number> = { name: 220, size: 72, written: 130 };
function useColumns() {
  const [cols, setCols] = useState<Record<Col, number>>(() => {
    try { return { ...COL_DEFAULT, ...JSON.parse(store.get("lore-lake-cols") || "{}") }; } catch { return COL_DEFAULT; }
  });
  const drag = useRef<{ col: Col; x: number; w: number } | null>(null);
  useEffect(() => {
    const move = (e: MouseEvent) => {
      const d = drag.current;
      if (d) setCols((c) => ({ ...c, [d.col]: Math.max(40, Math.min(900, d.w + e.clientX - d.x)) }));
    };
    const up = () => { if (drag.current) { drag.current = null; document.body.style.cursor = ""; } };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
  }, []);
  useEffect(() => { store.set("lore-lake-cols", JSON.stringify(cols)); }, [cols]);
  const start = (col: Col) => (e: React.MouseEvent) => {
    e.preventDefault(); e.stopPropagation();
    drag.current = { col, x: e.clientX, w: cols[col] };
    document.body.style.cursor = "col-resize";
  };
  const grid = { gridTemplateColumns: COLS.map(([c]) => `${cols[c]}px`).join(" ") };
  return { grid, start };
}

// Sorting by a column: click its heading, click again to reverse. Folders stay above files, sorted by name.
type Sort = { col: Col; desc: boolean };
function useSort() {
  const [sort, setSort] = useState<Sort>(() => {
    try { return { col: "name", desc: false, ...JSON.parse(store.get("lore-lake-sort") || "{}") }; } catch { return { col: "name", desc: false }; }
  });
  useEffect(() => { store.set("lore-lake-sort", JSON.stringify(sort)); }, [sort]);
  const by = (col: Col) => setSort((s) => (s.col === col ? { col, desc: !s.desc } : { col, desc: col !== "name" }));
  return { sort, by };
}
const cmp = (sort: Sort) => (a: { key: string; size: number; modified: string }, b: typeof a) => {
  const v = sort.col === "size" ? a.size - b.size : sort.col === "written" ? a.modified.localeCompare(b.modified)
    : name(a.key).localeCompare(name(b.key), undefined, { numeric: true });
  return sort.desc ? -v : v;
};

export default function LakeScreen({ route }: { route: Route }) {
  const panel = usePanel();
  const cols = useColumns();
  const order = useSort();
  const prefix = route.params.get("prefix") || "";
  const key = route.params.get("key") || "";
  const list = useData<Listing>(`/api/lake/list?prefix=${encodeURIComponent(prefix)}`, [prefix]);
  const parts = prefix.split("/").filter(Boolean);
  return (
    <>
      <h1>Machine Data Lake</h1>
      <p className="lede compact">Browse and open everything Lore has gathered and made: tool records, incidents, briefs and runbooks.</p>
      <div className="crumbs">
        <a onClick={() => nav("")}>{list.data?.where || "lake"}</a>
        {parts.map((p, i) => (
          <span key={i}> / <a onClick={() => nav(parts.slice(0, i + 1).join("/") + "/")}>{p}</a></span>
        ))}
      </div>
      <ErrorNote error={list.error} />
      <div className="lake">
        {panel.collapsed ? <button className="lakestrip" onClick={() => panel.setCollapsed(false)} title="Show the files">»</button> : <>
        <div className="lakelist" style={{ width: panel.width }}>
          <div className="lpanelhead"><span className="muted">Files</span>
            <button className="btn small" onClick={() => panel.setCollapsed(true)} title="Hide the files">«</button></div>
          {prefix && <div className="lrow folder" onClick={() => nav(parts.slice(0, -1).join("/") + (parts.length > 1 ? "/" : ""))}>⬑ ..</div>}
          {(list.data?.files || []).length > 0 && <div className="lrow lhead" style={cols.grid}>
            {COLS.map(([c, label]) => <span key={c} className={`lcol ${c === "size" ? "lsize" : ""} ${order.sort.col === c ? "sorted" : ""}`}
              onClick={() => order.by(c)} title={`Sort by ${label.toLowerCase()}`}>{label}
              {order.sort.col === c && <span className="sortmark">{order.sort.desc ? " ▾" : " ▴"}</span>}
              <i className="lcolgrip" onMouseDown={cols.start(c)} onClick={(e) => e.stopPropagation()} title="Drag to resize the column" /></span>)}</div>}
          {(list.data?.folders || []).map((f) => (
            <div key={f} className="lrow folder" onClick={() => nav(f)}>📁 {name(f)}/</div>
          ))}
          {[...(list.data?.files || [])].sort(cmp(order.sort)).map((f) => (
            <div key={f.key} className={`lrow file ${f.key === key ? "sel" : ""}`} style={cols.grid} onClick={() => nav(prefix, f.key)}>
              <span>📄 {name(f.key)}</span>
              <span className="muted lsize">{size(f.size)}</span>
              <span className="ldate muted">{when(f.modified)}</span>
            </div>
          ))}
          {list.data && !list.data.folders.length && !list.data.files.length && <div className="muted">Empty.</div>}
          {list.data && <div className="muted lcount">{list.data.folders.length} folders · {list.data.files.length} files</div>}
        </div>
        <div className="lakegrip" onMouseDown={panel.start} title="Drag to resize" />
        </>}
        <div className="lakeview">{key ? <Viewer k={key} /> : <div className="muted">Choose a file to view it.</div>}</div>
      </div>
    </>
  );
}

// What a file can be shown as besides its raw text: Markdown rendered, JSON and JSON Lines as a tree.
const kindOf = (k: string) => (k.endsWith(".md") ? "md" : k.endsWith(".json") ? "json" : k.endsWith(".jsonl") ? "jsonl" : "text");

function Viewer({ k }: { k: string }) {
  const o = useData<Obj>(`/api/lake/object?key=${encodeURIComponent(k)}`, [k]);
  const [raw, setRaw] = useState(false);
  const [all, setAll] = useState<{ key: string; obj: Obj | null; error: unknown } | null>(null);   // the whole file, once asked for
  const [copied, setCopied] = useState("");
  if (o.error) return <ErrorNote error={o.error} />;
  if (!o.data || o.data.key !== k) return <div className="muted">Loading…</div>;
  const whole = all && all.key === k ? all : null;
  const d = whole?.obj || o.data;
  const showAll = async () => {
    setAll({ key: k, obj: null, error: null });
    try { setAll({ key: k, obj: await get<Obj>(`/api/lake/object?key=${encodeURIComponent(k)}&full=true`), error: null }); }
    catch (e) { setAll({ key: k, obj: null, error: e }); }
  };
  const kind = kindOf(k);
  let parsed: unknown[] | null = null;
  if (!raw && (kind === "json" || kind === "jsonl")) {
    try {
      parsed = kind === "json" ? [JSON.parse(d.text)] : d.text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l));
    } catch {
      parsed = null;
    }
  }
  return (
    <div>
      <div className="vhead">
        <span className="muted">{size(d.size)}</span>
        <button className="btn small" title="Copy the file's whole contents to the clipboard" onClick={async () => {
          try {
            const text = d.truncated ? (await get<Obj>(`/api/lake/object?key=${encodeURIComponent(k)}&full=true`)).text : d.text;
            await navigator.clipboard.writeText(text);
            setCopied("Copied");
          } catch { setCopied("Could not copy"); }
          setTimeout(() => setCopied(""), 1500);
        }}>{copied || "Copy file"}</button>
        {kind !== "text" && <span className="seg">
          <button className={raw ? "" : "on"} onClick={() => setRaw(false)}>Rendered</button>
          <button className={raw ? "on" : ""} onClick={() => setRaw(true)}>Raw</button>
        </span>}
      </div>
      {d.truncated && <div className="warn">Showing the first 2 MB only.{" "}
        {whole && !whole.obj && !whole.error ? <span className="muted">Loading the rest…</span>
          : <button className="btn small" onClick={showAll}>Show all</button>}</div>}
      {whole?.error ? <ErrorNote error={whole.error} /> : null}
      {!raw && kind === "md" ? <div className="mdview"><Md text={d.text} /></div>
        : parsed ? <div className="jdoc">{parsed.length === 1 ? <Doc v={parsed[0]} depth={0} />
          : parsed.map((v, i) => <section key={i}><h3 className="jdh">Record {i + 1}</h3><Doc v={v} depth={1} /></section>)}</div>
        : <pre className="rawtext">{d.text}</pre>}
    </div>
  );
}

// JSON laid out as a document to read: keys as labels, nested objects as indented sections under their label,
// lists as bullet lists (a list of records as numbered sections), long text rendered as Markdown. Nothing folds.
const labelOf = (k: string) => { const s = k.replace(/[_-]+/g, " ").trim(); return s ? s[0].toUpperCase() + s.slice(1) : k; };
const isPlain = (v: unknown) => v === null || typeof v !== "object";
const isLong = (v: unknown) => typeof v === "string" && (v.includes("\n") || v.length > 160);
const plain = (v: unknown) => v === null ? <span className="muted">none</span> : typeof v === "boolean" ? (v ? "yes" : "no") : String(v);

function Doc({ v, depth }: { v: unknown; depth: number }) {
  if (isLong(v)) return <div className="jtext"><Md text={v as string} /></div>;
  if (isPlain(v)) return <span>{plain(v)}</span>;
  if (Array.isArray(v)) {
    if (!v.length) return <span className="muted">none</span>;
    if (v.length > 6 && v.every((x) => typeof x === "number")) {   // a vector: the numbers as one wrapped line
      return <div className="jnums">{v.length} numbers: {v.map((x) => String(x)).join(", ")}</div>;
    }
    if (v.every((x) => isPlain(x) && !isLong(x))) {
      const items = v.map(plain);
      return v.length <= 6 && v.every((x) => String(x).length < 40)
        ? <span>{items.map((x, i) => <span key={i}>{i ? ", " : ""}{x}</span>)}</span>
        : <ul className="jlist">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>;
    }
    return <div>{v.map((x, i) => <section key={i} className="jsec"><div className="jdh small muted">{i + 1}</div><Doc v={x} depth={depth + 1} /></section>)}</div>;
  }
  const entries = Object.entries(v as object);
  if (!entries.length) return <span className="muted">none</span>;
  return (
    <div className={depth ? "jsec" : ""}>
      {entries.map(([k, x]) => isPlain(x) && !isLong(x)
        || (Array.isArray(x) && (!x.length || (x.every((y) => isPlain(y) && !isLong(y)) && x.length <= 6 && x.every((y) => String(y).length < 40))))
        ? <div key={k} className="jrow"><span className="jlabel">{labelOf(k)}</span><span><Doc v={x} depth={depth + 1} /></span></div>
        : <div key={k} className="jblock"><div className="jdh">{labelOf(k)}</div><Doc v={x} depth={depth + 1} /></div>)}
    </div>
  );
}
