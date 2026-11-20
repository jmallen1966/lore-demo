import { IncidentRecord, isIncidentRecord } from "./IncidentRecord";
// Shared by the screens: a small Markdown reader (Md) for summaries, briefs and runbooks, a time formatter, and the
// shape of a brief.

export const when = (iso: string) => iso.slice(0, 16).replace("T", " ");

export type Brief = { group: string; label: string | null; incidents: string[]; brief: string; batches: number; model: string;
  made_at: string; id: string };
// A small Markdown reader for summaries, briefs and runbooks: headings (a level-1 heading is a section of its own),
// bullet lists, bold, code, fenced blocks shown as written, paragraphs, keeping each line's indentation.
function inline(t: string) {
  return t.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((x, i) =>
    x.startsWith("**") && x.endsWith("**") ? <strong key={i}>{x.slice(2, -2)}</strong>
      : x.startsWith("`") && x.endsWith("`") && x.length > 1 ? <code key={i}>{x.slice(1, -1)}</code> : x);
}
const indent = (l: string) => Math.min(6, Math.floor((l.length - l.trimStart().length) / 2));
export function Md({ text }: { text: string }) {
  const out: JSX.Element[] = [];
  let list: { t: string; d: number }[] = [];
  const flush = () => {
    if (list.length) {
      out.push(<ul key={out.length}>{list.map((l, i) => <li key={i} style={{ marginLeft: l.d * 14 }}>{inline(l.t)}</li>)}</ul>);
      list = [];
    }
  };
  let fence: string[] | null = null;
  let table: string[][] = [];                       // a Markdown table's rows, header first
  const cells = (l: string) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const flushTable = () => {
    if (table.length) {
      const [head, ...rows] = table;
      out.push(<div key={out.length} className="mdtablewrap"><table className="small mdtable">
        <thead><tr>{head.map((c, i) => <th key={i}>{inline(c)}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody>
      </table></div>);
      table = [];
    }
  };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    if (!fence && /^\s*\|/.test(line)) {
      flush();
      const c = cells(line);
      if (!c.every((x) => /^:?-{2,}:?$/.test(x) || x === "")) table.push(c);   // the separator row is skipped
      continue;
    }
    flushTable();
    if (/^\s*```/.test(line)) {
      flush();
      if (fence) { out.push(<pre key={out.length} className="rawtext">{fence.join("\n")}</pre>); fence = null; }
      else fence = [];
      continue;
    }
    if (fence) { fence.push(raw); continue; }
    if (/^\s*[-*] /.test(line)) { list.push({ t: line.replace(/^\s*[-*] /, ""), d: indent(line) }); continue; }
    flush();
    if (/^# /.test(line)) out.push(<h2 key={out.length} className="mdsection">{line.slice(2)}</h2>);
    else if (/^#{2,4} /.test(line)) out.push(<h4 key={out.length}>{line.replace(/^#{2,4} /, "")}</h4>);
    else if (line.trim()) out.push(<p key={out.length} style={{ marginLeft: indent(line) * 14 }}>{inline(line.trim())}</p>);
  }
  flush();
  flushTable();
  if (fence) out.push(<pre key={out.length} className="rawtext">{fence.join("\n")}</pre>);
  return <div className="md">{out}</div>;
}

// JSON laid out as a document to read: keys as labels, nested objects as indented sections under their label,
// lists as bullet lists (a list of records as numbered sections), long text rendered as Markdown. Nothing folds.
const labelOf = (k: string) => { const s = k.replace(/[_-]+/g, " ").trim(); return s ? s[0].toUpperCase() + s.slice(1) : k; };
const isPlain = (v: unknown) => v === null || typeof v !== "object";
const isLong = (v: unknown) => typeof v === "string" && (v.includes("\n") || v.length > 160);
const plain = (v: unknown) => v === null ? <span className="muted">none</span> : typeof v === "boolean" ? (v ? "yes" : "no") : String(v);

export function Doc({ v, depth }: { v: unknown; depth: number }) {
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

// JSON shown as a document to read (the same view as the Machine Data Lake's Rendered); anything else as Markdown.
export function Readable({ text }: { text: string }) {
  let v: unknown = null;
  try { v = text.trimStart().startsWith("{") ? JSON.parse(text) : null; } catch { v = null; }
  return isIncidentRecord(v) ? <IncidentRecord record={v} />
    : v ? <div className="jdoc"><Doc v={v} depth={0} /></div> : <Md text={text} />;
}

// The same document as plain text, for Copy: "Label: value" lines, nested sections indented under their label,
// numbered items for a list of records, bullets for a list of long items. What Doc shows, minus the layout.
export function docText(v: unknown, pad = ""): string {
  const short = (x: unknown) => isPlain(x) && !isLong(x);
  const shortList = (x: unknown) => Array.isArray(x) && (!x.length || (x.every(short) && x.length <= 6 && x.every((y) => String(y).length < 40)));
  const inline = (x: unknown) => Array.isArray(x) ? (x.length ? x.map(plainText).join(", ") : "none") : plainText(x);
  if (isLong(v)) return (v as string).split("\n").map((l) => pad + l).join("\n");
  if (isPlain(v)) return pad + plainText(v);
  if (Array.isArray(v)) {
    if (!v.length) return pad + "none";
    if (v.every(short)) return v.map((x) => `${pad}- ${plainText(x)}`).join("\n");
    return v.map((x, i) => `${pad}${i + 1}.\n${docText(x, pad + "   ")}`).join("\n");
  }
  const entries = Object.entries(v as object);
  if (!entries.length) return pad + "none";
  return entries.map(([k, x]) => short(x) || shortList(x) ? `${pad}${labelOf(k)}: ${inline(x)}`
    : `${pad}${labelOf(k)}\n${docText(x, pad + "  ")}`).join("\n");
}
const plainText = (v: unknown) => v === null ? "none" : typeof v === "boolean" ? (v ? "yes" : "no") : String(v);
