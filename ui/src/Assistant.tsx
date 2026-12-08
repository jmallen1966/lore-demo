import { FormEvent, useEffect, useRef, useState } from "react";
import { sendMessage, ViewRef } from "./api";

type Turn = { role: "user" | "assistant"; text: string; error?: boolean };

export function Assistant({ token, onViews }: { token: string; onViews: (views: ViewRef[]) => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const conversationId = useRef(crypto.randomUUID());
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns, busy]);   // keep the newest turn in view

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setTurns((t) => [...t, { role: "user", text }]);
    setDraft("");
    setBusy(true);
    try {
      const reply = await sendMessage(conversationId.current, text, token);
      setTurns((t) => [...t, { role: "assistant", text: reply.text }]);
      onViews(reply.views);
    } catch (err) {
      setTurns((t) => [...t, { role: "assistant", text: String(err), error: true }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="assistant">
      <header className="panel-head">Assistant</header>
      <div className="turns">
        {turns.length === 0 && <p className="hint">Ask about the organisation.</p>}
        {turns.map((t, i) => (
          <div key={i} className={`turn ${t.role}${t.error ? " error" : ""}`}>{t.text}</div>
        ))}
        {busy && <div className="turn assistant hint">…</div>}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={send}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Message"
          autoFocus
        />
        <button type="submit" disabled={!draft.trim() || busy}>Send</button>
      </form>
    </aside>
  );
}
