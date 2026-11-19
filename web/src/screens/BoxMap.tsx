// A diagram of clickable boxes: each box shows only its name; clicking one (or Enter on it) opens a callout beside it
// with a short explanation. One callout at a time; click the box again, press Esc or use the × to close. Nothing is
// open at first. On a phone the boxes become a list, each opening its explanation underneath. Optional bands (shaded
// areas behind a set of boxes), rules (dashed dividers) and captions (small text) are drawn, not clicked; an optional
// key above the diagram says what each kind of box means. Used by the
// under-the-hood pages (Architecture, Watching the AI).
import { useEffect, useState } from "react";

export type MapBox = {
  id: string; label: string; x: number; y: number; w: number; h: number;
  kind?: "outside" | "lake" | "future" | "people" | "label" | "tech";
  text: string; eg?: string;
  planned?: boolean;                                   // a technology box not built yet: drawn dashed
  vertical?: boolean;                                  // a tall, narrow box: its name reads sideways
};

export function BoxMap({ title, width, height, boxes, arrows, boundary, bands = [], rules = [], captions = [], legend = [] }: {
  title: string; width: number; height: number; boxes: MapBox[];
  arrows: { d: string; two?: boolean; dashed?: boolean }[];
  boundary?: { x: number; y: number; w: number; h: number; label: string };
  bands?: { x: number; y: number; w: number; h: number; plain?: boolean }[];
  rules?: { d: string }[];
  legend?: { kind: string; label: string }[];
  captions?: { x: number; y: number; text: string; anchor?: "start" | "middle" | "end"; strong?: boolean }[];
}) {
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(null); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, []);
  const b = boxes.find((x) => x.id === open);
  const toggle = (id: string) => setOpen((o) => (o === id ? null : id));
  // The callout sits beside its box, on whichever side has room.
  const right = b ? b.x + b.w / 2 < width / 2 : true;
  const style = b ? {
    top: `${(b.y / height) * 100}%`,
    ...(right ? { left: `${((b.x + b.w) / width) * 100}%` } : { right: `${((width - b.x) / width) * 100}%` }),
  } : {};
  return (
    <div className="bxwrap">
      <div className="bxtop">
        <p className="bxhint">Click any box to see what it does.</p>
        {legend.length > 0 && <ul className="bxlegend" aria-label="Key">
          {legend.map((l) => <li key={l.kind}><span className={"bxswatch " + l.kind} aria-hidden="true" />{l.label}</li>)}
        </ul>}
      </div>
      <div className="bxmap">
        <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label={title} className="bxsvg">
          <defs>
            <marker id="bx-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" className="dg-head" />
            </marker>
          </defs>
          {boundary && <g>
            <rect x={boundary.x} y={boundary.y} width={boundary.w} height={boundary.h} rx={14} className="bx-boundary" />
            <text x={boundary.x + 16} y={boundary.y + 26} className="bx-boundarylabel">{boundary.label}</text>
          </g>}
          {bands.map((r, i) => <rect key={"band" + i} x={r.x} y={r.y} width={r.w} height={r.h} rx={12} className={"bx-band" + (r.plain ? " plain" : "")} />)}
          {rules.map((r, i) => <path key={"rule" + i} d={r.d} className="bx-rule" />)}
          {captions.map((c, i) => <text key={"cap" + i} x={c.x} y={c.y} textAnchor={c.anchor || "start"} className={"bx-caption" + (c.strong ? " strong" : "")}>{c.text}</text>)}
          {arrows.map((a, i) => <path key={i} d={a.d} className={"dg-line" + (a.dashed ? " dg-loop" : "")}
            markerEnd="url(#bx-arrow)" markerStart={a.two ? "url(#bx-arrow)" : undefined} />)}
          {boxes.map((x) => (
            <g key={x.id} className={"bx" + (x.kind ? " bx-" + x.kind : "") + (x.planned ? " planned" : "") + (open === x.id ? " on" : "")} tabIndex={0} role="button"
              aria-expanded={open === x.id} aria-label={x.label.replace("\n", " ")} onClick={() => toggle(x.id)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(x.id); } }}>
              <rect x={x.x} y={x.y} width={x.w} height={x.h} rx={8} />
              <text x={x.x + x.w / 2} y={x.y + x.h / 2 + 5 - (x.label.split("\n").length - 1) * 9} textAnchor="middle"
                transform={x.vertical ? `rotate(-90 ${x.x + x.w / 2} ${x.y + x.h / 2})` : undefined}>
                {x.label.split("\n").map((l, i) => <tspan key={i} x={x.x + x.w / 2} dy={i ? 18 : 0}>{l}</tspan>)}
              </text>
            </g>
          ))}
        </svg>
        {b && (
          <div className={"bxcallout " + (right ? "toright" : "toleft")} style={style} role="dialog" aria-label={b.label.replace("\n", " ")}>
            <button className="bxclose" onClick={() => setOpen(null)} aria-label="Close">×</button>
            <strong>{b.label.replace("\n", " ")}</strong>
            <p>{b.text}</p>
            {b.eg && <p className="bxeg">{b.eg}</p>}
          </div>
        )}
      </div>
      <ul className="bxlist">
        {boxes.map((x) => (
          <li key={x.id} className={x.kind === "future" || x.planned ? "future" : ""}>
            <button onClick={() => toggle(x.id)} aria-expanded={open === x.id}>{x.label.replace("\n", " ")}</button>
            {open === x.id && <div className="bxlistbody"><p>{x.text}</p>{x.eg && <p className="bxeg">{x.eg}</p>}</div>}
          </li>
        ))}
      </ul>
    </div>
  );
}
