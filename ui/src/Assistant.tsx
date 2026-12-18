import { FormEvent, MutableRefObject, useEffect, useRef, useState } from "react";
import { sendLoadMessage, sendMappingMessage, sendMessage, Step, ViewRef } from "./api";

type Turn = { role: "user" | "assistant"; text: string; error?: boolean; steps?: Step[]; who?: Voice };

/** A dataset whose mapping the chat talks to the mapping model about. */
export type MappingOnCanvas = { source: string; dataset: string };
/** Who answers in the chat: the assistant, or the mapping model about one mapping. */
export type Voice = "assistant" | "mapping" | "load";
/** An incident whose replay's load the chat talks to the replay-load assistant about. */
export type LoadOnCanvas = { number: string };

/** The stages of the mapping model's turn, as a line. */
const STAGE: Record<string, string> = { reading: "reading the mapping and its preview", thinking: "the mapping model is thinking",
  checking: "checking the new rules", fixing: "fixing what the checker found", previewing: "making the preview" };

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

/** The chat panel: one conversation with two voices. `say` lets the rest of the page put a message into it: what
 *  the person did on the canvas, as their own words, so the assistant can carry on; or, from "assistant", words the
 *  mapping model said when its job ended. While `mapping` is set the person's words go to the mapping model with
 *  that mapping's whole state; otherwise to the assistant. The header shows who answers and, once a mapping has
 *  been talked to (`last`), lets the person switch either way with `onSwitch`; the page decides what the canvas
 *  does on a switch. The mapping model's turns are labelled, so two conversations read apart. */
export function Assistant({ token, onViews, say, mapping, load, last, lastLoad, onSwitch, folded, onFold }: { token: string; onViews: (views: ViewRef[]) => void;
  say?: MutableRefObject<((text: string, from?: "assistant") => void) | null>; mapping?: MappingOnCanvas | null; load?: LoadOnCanvas | null; lastLoad?: LoadOnCanvas | null;
  last?: MappingOnCanvas | null; onSwitch?: (to: Voice) => void; folded?: boolean; onFold?: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState<Step[]>([]);
  const [stage, setStage] = useState("");          // the mapping model's turn, by stage
  const conversationId = useRef(crypto.randomUUID());
  const end = useRef<HTMLDivElement>(null);
  const waiting = useRef<{ text: string; to?: MappingOnCanvas | null }[]>([]);   // messages that arrived while a turn was running
  const running = useRef(false);
  const current = useRef<MappingOnCanvas | null>(null);
  current.current = mapping ?? null;
  const currentLoad = useRef<LoadOnCanvas | null>(null);   // the load the chat talks about, read when the turn is sent
  currentLoad.current = load ?? null;
  // What the person did in the panel since they last typed, opening a page, clicking an entity on the graph, approving
  // a mapping: kept silently and sent with their next message as facts beside their words, never as a message of its
  // own and never shown, since the canvas shows it (2026-12-17, after the owner found a reply, then a line, per click
  // noise). The last three are enough: "it" in the next question is the latest.
  const facts = useRef<string[]>([]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns, busy, steps, stage]);   // keep the newest turn in view
  useEffect(() => {
    if (say) say.current = (text, from) => {
      if (from === "assistant") setTurns((t) => [...t, { role: "assistant", text, who: "mapping" }]);
      else facts.current = [...facts.current.filter((f) => f !== text), text].slice(-3);
    };
  });

  function send(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    const box = (e.currentTarget as HTMLFormElement).querySelector("textarea");
    if (box) box.style.height = "";
    void submit(text);
  }

  /** The box grows with the text as the person types, up to the stylesheet's cap, then scrolls; Enter sends,
   *  Shift+Enter breaks the line. */
  function grow(e: FormEvent<HTMLTextAreaElement>) {
    const box = e.currentTarget;
    box.style.height = "";
    box.style.height = `${box.scrollHeight}px`;
  }

  /** `to` names who answers when the page knows better than the header: null is the assistant. */
  async function submit(text: string, to?: MappingOnCanvas | null) {
    if (running.current) { waiting.current.push({ text, to }); return; }
    running.current = true;
    setTurns((t) => [...t, { role: "user", text }]);
    setBusy(true);
    if (to === undefined) to = current.current;
    if (facts.current.length) {
      text = facts.current.join(" ") + "\n\n" + text;    // the person's acts in the panel, then their words
      facts.current = [];
    }
    if (to) {
      // the mapping model answers, with the mapping's whole state; a changed mapping shows on the canvas again
      try {
        const reply = await sendMappingMessage(to.source, to.dataset, text, token, setStage);
        setTurns((t) => [...t, { role: "assistant", text: reply.text, who: "mapping" }]);
        if (reply.changed) {
          onViews([reply.previewed ? { kind: "preview", operation: "mapping_preview_draft", arguments: { source: to.source, dataset: to.dataset } }
                                   : { kind: "mapping", operation: "mapping_get_draft", arguments: { source: to.source, dataset: to.dataset } }]);
        }
      } catch (err) {
        setTurns((t) => [...t, { role: "assistant", text: String(err), error: true, who: "mapping" }]);
      } finally {
        setBusy(false);
        setStage("");
        running.current = false;
        const next = waiting.current.shift();
        if (next) void submit(next.text, next.to);
      }
      return;
    }
    const seen: Step[] = [];
    const onStep = (s: Step) => {
      // a "done" replaces the "started" of the same step; the list keeps the order the steps ran in
      const i = s.status === "done" ? seen.findIndex((x) => x.tool === s.tool && x.status === "started") : -1;
      if (i >= 0) seen[i] = s; else seen.push(s);
      setSteps([...seen]);
    };
    try {
      // the replay-load assistant answers about one load, in the assistant's own shape; the load page shows again
      // after its turn, since a proposal changes it
      const loadTo = currentLoad.current;
      const reply = loadTo ? await sendLoadMessage(loadTo.number, text, token, onStep) : await sendMessage(conversationId.current, text, token, onStep);
      setTurns((t) => [...t, { role: "assistant", text: reply.text, steps: [...seen], who: loadTo ? "load" : undefined }]);
      if (loadTo) onViews([{ kind: "load", operation: "incident_get_load", arguments: { number: loadTo.number } }]);
      // a decision the assistant could not take: the canvas shows it, with the person's buttons
      else onViews(reply.actions?.length ? [...reply.views, { kind: "pending", operation: "review_list_actions", arguments: {} }] : reply.views);
    } catch (err) {
      setTurns((t) => [...t, { role: "assistant", text: String(err), error: true, steps: [...seen], who: currentLoad.current ? "load" : undefined }]);
    } finally {
      setBusy(false);
      setSteps([]);
      running.current = false;
      const next = waiting.current.shift();
      if (next) void submit(next.text, next.to);
    }
  }

  return (
    <aside className={`assistant${folded ? " folded" : ""}`}>
      <header className="panel-head">
        {(last || lastLoad) && onSwitch ? (
          <span className="voice" role="tablist" aria-label="Who answers">
            <button type="button" role="tab" aria-selected={!mapping && !load} className={mapping || load ? "" : "on"} onClick={() => onSwitch("assistant")}>Assistant</button>
            {last && <button type="button" role="tab" aria-selected={!!mapping} className={mapping ? "on" : ""} onClick={() => onSwitch("mapping")}
                    title={`Talk to the mapping model about ${last.source}/${last.dataset}`}>Mapping · {last.source}/{last.dataset}</button>}
            {lastLoad && <button type="button" role="tab" aria-selected={!!load} className={load ? "on" : ""} onClick={() => onSwitch("load")}
                    title={`Talk to the replay assistant about loading ${lastLoad.number}`}>Load · {lastLoad.number}</button>}
          </span>
        ) : <span>{mapping ? `Mapping · ${mapping.source}/${mapping.dataset}` : load ? `Load · ${load.number}` : "Assistant"}</span>}
        {onFold && <button type="button" className="fold" onClick={onFold} title="Collapse the assistant">◂</button>}
      </header>
      <button type="button" className="strip" onClick={onFold} title="Expand the assistant">Assistant ▸</button>
      <div className="turns">
        {turns.length === 0 && <p className="hint">{mapping ? "Ask about this mapping, or ask for a change." : load ? "Say go: the replay assistant proposes the next line, and you accept or skip it on the canvas, or ask for a change." : "Ask about the organisation."}</p>}
        {turns.map((t, i) => t.role === "assistant" && !t.text && !t.steps?.length ? null : (
          // an empty reply is the assistant saying nothing on purpose (2026-12-18, the page is the answer): its
          // tool steps show as a quiet trace and no bubble is drawn
          <div key={i} className={t.role === "assistant" && !t.text ? "turn assistant hint"
                                : `turn ${t.role}${t.error ? " error" : ""}${t.who === "mapping" ? " mapping" : t.who === "load" ? " load" : ""}`}>
            {t.who === "mapping" && <span className="who">mapping model</span>}
            {t.who === "load" && <span className="who">replay assistant</span>}
            {t.text}
            {t.steps && t.steps.length > 0 && <Steps steps={t.steps} />}
          </div>
        ))}
        {busy && (
          <div className="turn assistant hint" aria-live="polite">
            {!steps.some((s) => s.status === "started") && (
              <div className="thinking"><span /><span /><span /> {stage ? (STAGE[stage] ?? stage) : "thinking"}</div>
            )}
            {steps.length > 0 && <Steps steps={steps} />}
          </div>
        )}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={send}>
        <textarea
          value={draft}
          rows={1}
          onChange={(e) => setDraft(e.target.value)}
          onInput={grow}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }}
          placeholder={mapping ? "Ask about this mapping, or ask for a change" : load ? "Go, or ask for a change" : "Message"}
          autoFocus
        />
        <button type="submit" disabled={!draft.trim() || busy}>{busy ? "Sending…" : "Send"}</button>
      </form>
    </aside>
  );
}
