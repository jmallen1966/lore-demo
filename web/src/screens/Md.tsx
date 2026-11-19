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
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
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
  if (fence) out.push(<pre key={out.length} className="rawtext">{fence.join("\n")}</pre>);
  return <div className="md">{out}</div>;
}
