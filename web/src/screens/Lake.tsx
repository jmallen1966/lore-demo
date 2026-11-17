import { useState } from "react";
import { ErrorNote, useData } from "../components";
import type { Route } from "../main";

// The data lake explorer: read-only. Folders and files at one level, and a viewer for the chosen file.
// The folder and file are in the address (#/lake?prefix=...&key=...), so a link opens the same view.

type Info = { store: string; endpoint: string; bucket: string; prefix: string };
type Listing = { prefix: string; where: string; info: Info; folders: string[]; files: { key: string; size: number; modified: string }[] };
type Obj = { key: string; uri: string; size: number; truncated: boolean; text: string };

const name = (k: string) => k.replace(/\/$/, "").split("/").pop() || k;
const size = (n: number) => (n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);

function nav(prefix: string, key?: string) {
  const q = new URLSearchParams();
  if (prefix) q.set("prefix", prefix);
  if (key) q.set("key", key);
  window.location.hash = "#/lake" + (q.toString() ? "?" + q.toString() : "");
}

export default function LakeScreen({ route }: { route: Route }) {
  const prefix = route.params.get("prefix") || "";
  const key = route.params.get("key") || "";
  const list = useData<Listing>(`/api/lake/list?prefix=${encodeURIComponent(prefix)}`, [prefix]);
  const parts = prefix.split("/").filter(Boolean);
  return (
    <>
      <h1>Data lake</h1>
      <p className="lede">Read-only. Browse the lake's folders and open any file. Nothing here changes the lake.</p>
      {list.data && <HowBuilt info={list.data.info} />}
      <div className="crumbs">
        <a onClick={() => nav("")}>{list.data?.where || "lake"}</a>
        {parts.map((p, i) => (
          <span key={i}> / <a onClick={() => nav(parts.slice(0, i + 1).join("/") + "/")}>{p}</a></span>
        ))}
      </div>
      <ErrorNote error={list.error} />
      <div className="lake">
        <div className="lakelist">
          {prefix && <div className="lrow folder" onClick={() => nav(parts.slice(0, -1).join("/") + (parts.length > 1 ? "/" : ""))}>⬑ ..</div>}
          {(list.data?.folders || []).map((f) => (
            <div key={f} className="lrow folder" onClick={() => nav(f)}>📁 {name(f)}/</div>
          ))}
          {(list.data?.files || []).map((f) => (
            <div key={f.key} className={`lrow file ${f.key === key ? "sel" : ""}`} onClick={() => nav(prefix, f.key)}>
              <span>📄 {name(f.key)}</span><span className="muted">{size(f.size)} · {f.modified.slice(0, 16).replace("T", " ")}</span>
            </div>
          ))}
          {list.data && !list.data.folders.length && !list.data.files.length && <div className="muted">Empty.</div>}
          {list.data && <div className="muted lcount">{list.data.folders.length} folders · {list.data.files.length} files</div>}
        </div>
        <div className="lakeview">{key ? <Viewer k={key} /> : <div className="muted">Choose a file to view it.</div>}</div>
      </div>
    </>
  );
}

function Viewer({ k }: { k: string }) {
  const o = useData<Obj>(`/api/lake/object?key=${encodeURIComponent(k)}`, [k]);
  const [raw, setRaw] = useState(false);
  if (o.error) return <ErrorNote error={o.error} />;
  if (!o.data || o.data.key !== k) return <div className="muted">Loading…</div>;
  const d = o.data;
  let parsed: unknown[] | null = null;
  if (!raw) {
    try {
      if (k.endsWith(".json")) parsed = [JSON.parse(d.text)];
      else if (k.endsWith(".jsonl")) parsed = d.text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l));
    } catch {
      parsed = null;
    }
  }
  return (
    <div>
      <div className="vhead">
        <code>{d.uri}</code> <span className="muted">{size(d.size)}</span>
        <button className="btn small" onClick={() => navigator.clipboard?.writeText(d.uri)}>Copy path</button>
        {(k.endsWith(".json") || k.endsWith(".jsonl")) && <button className="btn small" onClick={() => setRaw(!raw)}>{raw ? "Tree" : "Raw"}</button>}
      </div>
      {d.truncated && <div className="warn">Showing the first 2 MB only.</div>}
      {parsed ? parsed.map((v, i) => <div key={i} className="jtree"><Node v={v} depth={0} /></div>)
        : <pre className="rawtext">{d.text}</pre>}
    </div>
  );
}

// A collapsible JSON tree, open two levels deep.
function Node({ v, depth, label }: { v: unknown; depth: number; label?: string }) {
  const [open, setOpen] = useState(depth < 2);
  const lab = label !== undefined ? <span className="jk">{label}: </span> : null;
  if (v === null || typeof v !== "object") {
    const cls = typeof v === "string" ? "js" : typeof v === "number" ? "jn" : "jb";
    return <div className="jline">{lab}<span className={cls}>{typeof v === "string" ? JSON.stringify(v) : String(v)}</span></div>;
  }
  const arr = Array.isArray(v);
  const entries = arr ? (v as unknown[]).map((x, i) => [String(i), x] as const) : Object.entries(v as object);
  const summary = arr ? `[${entries.length}]` : `{${entries.length}}`;
  return (
    <div className="jline">
      <span className="jtoggle" onClick={() => setOpen(!open)}>{open ? "▾" : "▸"}</span>{lab}
      <span className="muted">{summary}</span>
      {open && <div className="jkids">{entries.map(([k, x]) => <Node key={k} v={x} depth={depth + 1} label={k} />)}</div>}
    </div>
  );
}

function HowBuilt({ info }: { info: Info }) {
  return (
    <details className="block howbuilt" open>
      <summary><strong>How this lake is built</strong></summary>
      {info.store === "s3" ? (
        <ul>
          <li><strong>Storage:</strong> S3-compatible object storage. <strong>RustFS</strong>, an open-source S3 server, runs on this
            VM (lore-coldstart's <code>lore-objects</code> container) and stands in for Amazon S3. Lore reads and writes it
            through the standard S3 API, so pointing it at real S3 is a configuration change.</li>
          <li><strong>Where:</strong> bucket <code>{info.bucket}</code> at <code>{info.endpoint}</code>{info.prefix && <> under <code>{info.prefix}</code></>}.</li>
          <li><strong>Table format:</strong> <strong>Apache Iceberg</strong>, with records kept as JSON files, one per record (a
            ticket, an episode, a page, a channel).</li>
          <li><strong>Layout:</strong> <code>sources/</code> holds the faux tools (ServiceNow, ITSI, PagerDuty, Slack: what each tool
            holds); <code>incidents/</code> the earlier demo packages; <code>walks/</code> and <code>virtual/</code> the outputs of the
            earlier walk process. Ingest will add <code>servicenow/landing/</code>, <code>servicenow/vector/</code> and the incident
            types.</li>
        </ul>
      ) : (
        <ul>
          <li><strong>Storage:</strong> a local folder standing in for the lake (<code>{info.endpoint}</code>), with the same layout as
            the S3 bucket. Set <code>LORE_STORE=s3</code> to use the RustFS lake.</li>
          <li><strong>Table format:</strong> Apache Iceberg, with records kept as JSON files, one per record.</li>
        </ul>
      )}
    </details>
  );
}
