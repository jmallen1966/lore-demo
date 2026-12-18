import { useEffect, useRef, useState } from "react";
import { DEV_USERS, DevUser, ViewRef } from "./api";

const ABOUT: ViewRef = { kind: "about", operation: "explore_get_about", arguments: {} };
import { Assistant, MappingOnCanvas, Voice, LoadOnCanvas } from "./Assistant";
import { Canvas, Openers, OnView } from "./Canvas";
import { Session, renew, signIn } from "./signin";

const MIN = 260;        // narrowest the assistant goes, px
const KEEP = 420;       // the canvas keeps at least this much, px
const STRIP = 44;       // the folded chat's strip, px
const HANDLE = 6;       // the drag handle, px

// per-browser conveniences: the split and whether the chat is folded; absent or unreadable means the defaults
function remembered<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem(key); return v ? (JSON.parse(v) as T) : fallback; } catch { return fallback; }
}
function remember(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private window or blocked storage */ }
}

export function App() {
  // who the person is: the development picker, or the Entra session once Microsoft has sent them back
  const [picked, setUser] = useState<DevUser>("dev-admin");
  const [auth, setAuth] = useState<{ mode: "loading" } | { mode: "stub" } | { mode: "entra"; session: Session }>({ mode: "loading" });
  const [fault, setFault] = useState("");
  useEffect(() => {
    signIn().then(setAuth, (e) => setFault(String(e?.message || e)));
  }, []);
  useEffect(() => {
    if (auth.mode !== "entra") return;
    const t = setInterval(() => renew().then((token) => token && setAuth((a) => a.mode === "entra" ? { ...a, session: { ...a.session, token } } : a)),
                          10 * 60 * 1000);
    return () => clearInterval(t);
  }, [auth.mode]);
  const user = auth.mode === "entra" ? auth.session.token : picked;
  // the views the canvas has shown, in order, and which one it is on; a new view cuts off anything forward of it.
  // It opens on what Lore is, so a fresh panel says so before anyone asks; clearing the canvas empties it.
  const [history, setHistory] = useState<{ views: ViewRef[]; at: number }>({ views: [ABOUT], at: 0 });
  const view = history.at >= 0 ? history.views[history.at] : null;
  const setView = (v: ViewRef | null) => setHistory((h) => {
    if (v === null) return { views: h.views.slice(0, h.at + 1), at: -1 };
    const views = [...h.views.slice(0, h.at + 1), v];
    return { views, at: views.length - 1 };
  });
  const back = history.at > 0 ? () => setHistory((h) => ({ ...h, at: h.at - 1 })) : undefined;
  const forward = history.at >= 0 && history.at < history.views.length - 1 ? () => setHistory((h) => ({ ...h, at: h.at + 1 })) : undefined;
  const say = useRef<((text: string, from?: "assistant") => void) | null>(null);
  // who the chat talks to: the canvas sets it, a mapping or its preview opening switches to the mapping model and
  // the canvas moving on switches back, and the person overrides it from the chat's header either way. The last
  // mapping talked to is kept so that switching back to it brings its page up again.
  const onCanvas: MappingOnCanvas | null = view && (view.kind === "mapping" || view.kind === "preview")
    ? { source: String(view.arguments.source ?? ""), dataset: String(view.arguments.dataset ?? "") } : null;
  // the load of a replay on the canvas switches the chat to the replay-load assistant the same way (2026-12-18)
  const loadOnCanvas: LoadOnCanvas | null = view && view.kind === "load" ? { number: String(view.arguments.number ?? "") } : null;
  const [voice, setVoice] = useState<Voice>("assistant");
  const [last, setLast] = useState<MappingOnCanvas | null>(null);
  const [lastLoad, setLastLoad] = useState<LoadOnCanvas | null>(null);
  useEffect(() => {
    if (onCanvas) { setLast(onCanvas); setVoice("mapping"); }
    else if (loadOnCanvas) { setLastLoad(loadOnCanvas); setVoice("load"); }
    else setVoice("assistant");
  }, [onCanvas?.source, onCanvas?.dataset, loadOnCanvas?.number]);
  const switchTo = (to: Voice) => {
    setVoice(to);
    if (to === "mapping" && last && (last.source !== onCanvas?.source || last.dataset !== onCanvas?.dataset)) {
      setView({ kind: "mapping", operation: "mapping_get_draft", arguments: { source: last.source, dataset: last.dataset } });
    }
    if (to === "load" && lastLoad && lastLoad.number !== loadOnCanvas?.number) {
      setView({ kind: "load", operation: "incident_get_load", arguments: { number: lastLoad.number } });
    }
  };
  const mapping = voice === "mapping" ? last : null;
  const load = voice === "load" ? lastLoad : null;
  const [split, setSplit] = useState<number>(() => remembered("lore.split", 380));
  const [folded, setFolded] = useState<boolean>(() => remembered("lore.chat_folded", false));
  useEffect(() => remember("lore.split", split), [split]);
  useEffect(() => remember("lore.chat_folded", folded), [folded]);

  // the chat folds to a strip and the strip brings it back; the canvas always stays open
  const fold = () => setFolded((f) => !f);

  const drag = (e: React.MouseEvent) => {
    if (folded) return;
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

  const columns = `${folded ? STRIP : split}px ${HANDLE}px minmax(0, 1fr)`;

  if (auth.mode === "loading") {
    return <div className="signing-in">{fault ? `Lore could not start the sign-in: ${fault}` : "Signing in…"}</div>;
  }
  // Opening a view, from the canvas, a page's own links or the app bar's openers. What was said on the move is a
  // fact the chat carries with the person's next message, to whoever has the chat then; a line in the mapping voice
  // shows at once. A mapping approved and loaded ends its conversation.
  const open: OnView = (v, said, from, done) => {
    setView(v);
    if (done) setLast(null);
    if (said) say.current?.(said, from);
  };

  return (
    <div className="app" style={{ gridTemplateColumns: columns }}>
      <header className="brand">
        <button type="button" className="home" title="What Lore is: the page the panel opens on"
                onClick={() => open(ABOUT, "I opened the page on what Lore is on the canvas.")}>
          <img src={import.meta.env.BASE_URL + "lore-dark.png"} alt="Lore" />
        </button>
        <Openers view={view} onView={open} />
        {auth.mode === "entra" ? (
          <span className="who">{auth.session.name}<button type="button" onClick={auth.session.signOut}>Sign out</button></span>
        ) : (
          <label className="who">
            Signed in as
            <select value={picked} onChange={(e) => setUser(e.target.value as DevUser)}>
              {DEV_USERS.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          </label>
        )}
      </header>
      <Assistant token={user} onViews={(views) => views.length && setView(views[views.length - 1])} say={say} mapping={mapping} load={load}
        last={last} lastLoad={lastLoad} onSwitch={switchTo} folded={folded} onFold={fold} />
      <div className={`handle${folded ? " idle" : ""}`} onMouseDown={drag}
        role="separator" aria-orientation="vertical" title="Drag to resize" />
      <Canvas view={view} token={user} onSaid={(text, from) => say.current?.(text, from)} onClear={() => { setView(null); say.current?.("I cleared the canvas; nothing is showing now."); }}
        onView={open} onBack={back} onForward={forward} />
    </div>
  );
}
