// The desktop window's first screen: where the server is and, until the identity provider exists, which dev user
// the person is. Both are remembered until they sign out.
import { useState } from "react";
import { DEV_USERS, SignIn as SignInData } from "./api";

export function SignIn({ onDone }: { onDone: (s: SignInData) => void }) {
  const [server, setServer] = useState("http://127.0.0.1:5173");
  const [user, setUser] = useState<string>("dev-admin");
  const ok = /^https?:\/\/\S+$/.test(server.trim());
  return (
    <div className="sign-in">
      <form className="sign-in-card" onSubmit={(e) => { e.preventDefault(); if (ok) onDone({ server: server.trim(), user }); }}>
        <img src="/lore-dark.png" alt="Lore" />
        <label>Server
          <input value={server} onChange={(e) => setServer(e.target.value)} placeholder="https://lore.example.com" spellCheck={false} autoFocus />
        </label>
        <label>Sign in as
          <select value={user} onChange={(e) => setUser(e.target.value)}>
            {DEV_USERS.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </label>
        <button type="submit" className="primary" disabled={!ok}>Open Lore</button>
        <p className="small hint">The server is where Lore runs: the front door, or the development server on this machine.</p>
      </form>
    </div>
  );
}
