import { FormEvent, MutableRefObject, useEffect, useRef, useState } from "react";
import { sendMessage, Step, ViewRef } from "./api";

type Turn = { role: "user" | "assistant"; text: string; error?: boolean; steps?: Step[] };

// "mapping_get_source_profile" -> "reading the source profile" / "read the source profile"
const VERBS: Record<string, [string, string]> = {
  get: ["reading", "read"], list: ["listing", "listed"], search: ["searching", "searched"],
  find: ["finding", "found"], count: ["counting", "counted"], preview: ["previewing", "previewed"],
  create: ["creating", "created"], update: ["updating", "updated"], delete: ["deleting", "deleted"],
  submit: ["submitting", "submitted"], approve: ["approving", "approved"], reject: ["rejecting", "rejected"],
  propose: ["proposing", "proposed"], run: ["running", "ran"], export: ["exporting", "exported"],
};
function describe(step: Step): string {
  const [, verb, ...thing] = step.tool.split("_");
  const words = VERBS[verb] ?? [verb + "ing", verb];
  return `${step.status === "done" ? words[1] : words[0]} the ${thing.join(" ")}`;
}

function Steps({ steps }: { steps: Step[] }) {
  return (
    <ul className="steps">
      {steps.map((s, i) => (
        <li key={i} className={s.error ? "error" : s.status}>
          {s.status === "done" ? (s.error ? "✗" : "✓") : <span className="pulse" aria-hidden="true">◌</span>} {describe(s)}
          {s.status === "done" && s.ms !== undefined && <span className="muted"> · {(s.ms / 1000).toFixed(1)}s</span>}
        </li>
      ))}
    </ul>
  );
}

/** The assistant panel. `say` lets the rest of the page put a message into the conversation as the signed-in
 *  user: what they did on the canvas reaches the assistant as their own words, so it can carry on. */
export function Assistant({ token, onViews, say, folded, onFold }: { token: string; onViews: (views: ViewRef[]) => void;
  say?: MutableRefObject<((text: string) => void) | null>; folded?: boolean; onFold?: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState<Step[]>([]);
  const conversationId = useRef(crypto.randomUUID());
  const end = useRef<HTMLDivElement>(null);
  const waiting = useRef<string[]>([]);          // messages that arrived while a turn was running
  const running = useRef(false);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns, busy, steps]);   // keep the newest turn in view
  useEffect(() => { if (say) say.current = (text) => void submit(text); });

  function send(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    void submit(text);
  }

  async function submit(text: string) {
    if (running.current) { waiting.current.push(text); return; }
    running.current = true;
    setTurns((t) => [...t, { role: "user", text }]);
    setBusy(true);
    const seen: Step[] = [];
    const onStep = (s: Step) => {
      // a "done" replaces the "started" of the same step; the list keeps the order the steps ran in
      const i = s.status === "done" ? seen.findIndex((x) => x.tool === s.tool && x.status === "started") : -1;
      if (i >= 0) seen[i] = s; else seen.push(s);
      setSteps([...seen]);
    };
    try {
      const reply = await sendMessage(conversationId.current, text, token, onStep);
      setTurns((t) => [...t, { role: "assistant", text: reply.text, steps: [...seen] }]);
      // a decision the assistant could not take: the canvas shows it, with the person's buttons
      onViews(reply.actions?.length ? [...reply.views, { kind: "pending", operation: "review_list_actions", arguments: {} }] : reply.views);
    } catch (err) {
      setTurns((t) => [...t, { role: "assistant", text: String(err), error: true, steps: [...seen] }]);
    } finally {
      setBusy(false);
      setSteps([]);
      running.current = false;
      const next = waiting.current.shift();
      if (next) void submit(next);
    }
  }

  return (
    <aside className={`assistant${folded ? " folded" : ""}`}>
      <header className="panel-head">
        <span>Assistant</span>
        {onFold && <button type="button" className="fold" onClick={onFold} title="Collapse the assistant">◂</button>}
      </header>
      <button type="button" className="strip" onClick={onFold} title="Expand the assistant">Assistant ▸</button>
      <div className="turns">
        {turns.length === 0 && <p className="hint">Ask about the organisation.</p>}
        {turns.map((t, i) => (
          <div key={i} className={`turn ${t.role}${t.error ? " error" : ""}`}>
            {t.text}
            {t.steps && t.steps.length > 0 && <Steps steps={t.steps} />}
          </div>
        ))}
        {busy && (
          <div className="turn assistant hint" aria-live="polite">
            {!steps.some((s) => s.status === "started") && (
              <div className="thinking"><span /><span /><span /> thinking</div>
            )}
            {steps.length > 0 && <Steps steps={steps} />}
          </div>
        )}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={send}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Message"
          autoFocus
        />
        <button type="submit" disabled={!draft.trim() || busy}>{busy ? "Sending…" : "Send"}</button>
      </form>
    </aside>
  );
}
