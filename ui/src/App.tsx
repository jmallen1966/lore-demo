import { useEffect, useRef, useState } from "react";
import { DEV_USERS, DevUser, ViewRef } from "./api";
import { Assistant } from "./Assistant";
import { Canvas } from "./Canvas";

const MIN = 260;        // narrowest the assistant goes, px
const KEEP = 420;       // the canvas keeps at least this much, px
const STRIP = 44;       // a folded pane's strip, px
const HANDLE = 6;       // the drag handle, px

type Folded = { assistant: boolean; canvas: boolean };

// per-browser conveniences: the split and which pane is folded; absent or unreadable means the defaults
function remembered<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem(key); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; }
}
function remember(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private window or blocked storage */ }
}

export function App() {
  const [user, setUser] = useState<DevUser>("dev-admin");
  // the views the canvas has shown, in order, and which one it is on; a new view cuts off anything forward of it
  const [history, setHistory] = useState<{ views: ViewRef[]; at: number }>({ views: [], at: -1 });
  const view = history.at >= 0 ? history.views[history.at] : null;
  const setView = (v: ViewRef | null) => setHistory((h) => {
    if (v === null) return { views: h.views.slice(0, h.at + 1), at: -1 };
    const views = [...h.views.slice(0, h.at + 1), v];
    return { views, at: views.length - 1 };
  });
  const back = history.at > 0 ? () => setHistory((h) => ({ ...h, at: h.at - 1 })) : undefined;
  const forward = history.at >= 0 && history.at < history.views.length - 1 ? () => setHistory((h) => ({ ...h, at: h.at + 1 })) : undefined;
  const say = useRef<((text: string) => void) | null>(null);
  const [split, setSplit] = useState<number>(() => remembered("lore.split", 380));
  const [folded, setFolded] = useState<Folded>(() => remembered("lore.folded", { assistant: false, canvas: false }));
  useEffect(() => remember("lore.split", split), [split]);
  useEffect(() => remember("lore.folded", folded), [folded]);

  // a pane folds to its strip and the strip brings it back; the only open pane has no chevron, so one is always
  // open and nothing moves on its own
  const fold = (pane: keyof Folded) => setFolded((f) => {
    const next = { ...f, [pane]: !f[pane] };
    return next.assistant && next.canvas ? f : next;
  });

  const drag = (e: React.MouseEvent) => {
    if (folded.assistant || folded.canvas) return;
    e.preventDefault();
    const move = (ev: MouseEvent) => setSplit(Math.max(MIN, Math.min(window.innerWidth - KEEP, ev.clientX)));
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      document.body.classList.remove("dragging");
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    document.body.classList.add("dragging");
  };

  const columns = folded.assistant ? `${STRIP}px ${HANDLE}px minmax(0, 1fr)`
    : folded.canvas ? `minmax(0, 1fr) ${HANDLE}px ${STRIP}px`
    : `${split}px ${HANDLE}px minmax(0, 1fr)`;

  return (
    <div className="app" style={{ gridTemplateColumns: columns }}>
      <header className="brand">
        <img src={import.meta.env.BASE_URL + "lore-dark.png"} alt="Lore" />
        <label className="who">
          Signed in as
          <select value={user} onChange={(e) => setUser(e.target.value as DevUser)}>
            {DEV_USERS.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
      </header>
      <Assistant token={user} onViews={(views) => views.length && setView(views[views.length - 1])} say={say}
        folded={folded.assistant} onFold={folded.canvas && !folded.assistant ? undefined : () => fold("assistant")} />
      <div className={`handle${folded.assistant || folded.canvas ? " idle" : ""}`} onMouseDown={drag}
        role="separator" aria-orientation="vertical" title="Drag to resize" />
      <Canvas view={view} token={user} onSaid={(text) => say.current?.(text)} onClear={() => { setView(null); say.current?.("I cleared the canvas."); }}
        onView={(v, said) => { setView(v); say.current?.(said); }} folded={folded.canvas}
        onFold={folded.assistant && !folded.canvas ? undefined : () => fold("canvas")}
        onBack={back} onForward={forward} />
    </div>
  );
}
