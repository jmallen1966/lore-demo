import { useEffect, useRef, useState } from "react";
import { DESKTOP, DEV_USERS, DevUser, ViewRef, rememberedSignIn, rememberSignIn, SignIn as SignInData } from "./api";
import { Assistant } from "./Assistant";
import { Canvas } from "./Canvas";
import { SignIn } from "./SignIn";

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
  const [signedIn, setSignedIn] = useState<SignInData | null>(() => rememberedSignIn());
  const [picked, setUser] = useState<DevUser>("dev-admin");
  const user = DESKTOP ? ((signedIn?.user as DevUser) || "dev-admin") : picked;
  const signOut = () => { rememberSignIn(null); setSignedIn(null); };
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
  const [folded, setFolded] = useState<boolean>(() => remembered("lore.chat_folded", false));
  useEffect(() => remember("lore.split", split), [split]);
  useEffect(() => remember("lore.chat_folded", folded), [folded]);

  // the chat folds to a strip and the strip brings it back; the canvas always stays open
  const fold = () => setFolded((f) => !f);

  // the desktop shell's hotkey brings the window up and asks for the cursor in the message box
  useEffect(() => {
    if (!DESKTOP) return;
    let off: (() => void) | undefined;
    import("@tauri-apps/api/event").then(({ listen }) => listen("lore:focus", () => {
      setFolded(false);
      setTimeout(() => document.querySelector<HTMLInputElement>(".assistant input")?.focus(), 50);
    })).then((unlisten) => { off = unlisten; });
    return () => off?.();
  }, []);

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

  if (DESKTOP && !signedIn) return <SignIn onDone={(s) => { rememberSignIn(s); setSignedIn(s); }} />;
  return (
    <div className="app" style={{ gridTemplateColumns: columns }}>
      <header className="brand">
        <img src={import.meta.env.BASE_URL + "lore-dark.png"} alt="Lore" />
        {DESKTOP ? (
          <span className="who">{user} · <button type="button" className="clear" onClick={signOut} title={signedIn?.server}>Sign out</button></span>
        ) : (
          <label className="who">
            Signed in as
            <select value={user} onChange={(e) => setUser(e.target.value as DevUser)}>
              {DEV_USERS.map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          </label>
        )}
      </header>
      <Assistant token={user} onViews={(views) => views.length && setView(views[views.length - 1])} say={say}
        folded={folded} onFold={fold} />
      <div className={`handle${folded ? " idle" : ""}`} onMouseDown={drag}
        role="separator" aria-orientation="vertical" title="Drag to resize" />
      <Canvas view={view} token={user} onSaid={(text) => say.current?.(text)} onClear={() => { setView(null); say.current?.("I cleared the canvas."); }}
        onView={(v, said) => { setView(v); say.current?.(said); }} onBack={back} onForward={forward} />
    </div>
  );
}
