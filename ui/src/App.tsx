import { useRef, useState } from "react";
import { DEV_USERS, DevUser, ViewRef } from "./api";
import { Assistant } from "./Assistant";
import { Canvas } from "./Canvas";

export function App() {
  const [user, setUser] = useState<DevUser>("dev-admin");
  const [view, setView] = useState<ViewRef | null>(null);
  const say = useRef<((text: string) => void) | null>(null);
  return (
    <div className="app">
      <header className="brand">
        <img src={import.meta.env.BASE_URL + "lore-dark.png"} alt="Lore" />
        <label className="who">
          Signed in as
          <select value={user} onChange={(e) => setUser(e.target.value as DevUser)}>
            {DEV_USERS.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
      </header>
      <Assistant token={user} onViews={(views) => views.length && setView(views[views.length - 1])} say={say} />
      <Canvas view={view} token={user} onSaid={(text) => say.current?.(text)} onClear={() => { setView(null); say.current?.("I cleared the canvas."); }}
        onView={(v, said) => { setView(v); say.current?.(said); }} />
    </div>
  );
}
