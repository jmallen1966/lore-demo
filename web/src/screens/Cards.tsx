import { useState } from "react";
import { AGENT_LABEL, decisionText, post, when } from "../api";
import { ErrorNote, Seg, useData } from "../components";

type Check = { action: string; target: string; window: { start: string; end: string; tz: string } | null };
type Evidence = { id: number; card_id: string; incident_id: string; dp_id: string; source: string; quote: string | null };
type Effect = {
  line: string | null; evaluated: boolean; to_match: number; from_match: number; blocked: number;
  per_agent: Record<string, { to_match: string[]; from_match: string[]; blocked: number }>;
};
export type Card = {
  id: string; statement: string; reason: string | null; reason_source: string | null; kind: string;
  suggested_kind: string | null; scope: { incident_type?: string; component?: string | null; window?: string | null } | null;
  origin: string; status: string; owner: string | null; confirmed_at: string | null; check: Check | null;
  draft_check: Check | null; evidence: Evidence[]; incidents: string[]; effect: Effect | null;
};
type Observation = {
  id: string; incident_id: string; dp_id: string; type: string; statement: string | null; reason: string | null;
  evidence: { incident_id: string; dp_id: string; source: string; quote: string }[];
  agents: { agent: string; action: string; target: string; verdict: string; rationale: string }[];
  team: { action: string; target: string }; card_id: string | null;
};
type CardsData = {
  cards: Card[]; observations: Observation[];
  vocabulary: { actions: Record<string, string[]>; names: string[]; all_actions: string[] };
};

const KIND_LABEL: Record<string, string> = { guidance: "Guidance", hard_limit: "Hard limit" };
const STATUS_LABEL: Record<string, string> = { candidate: "Candidate", confirmed: "Confirmed", rejected: "Rejected", retired: "Retired" };

function replayLink(dpId: string) {
  const [inc, type] = dpId.split(":");
  return `#/replay/${inc}?agent=vendor_a&condition=baseline&dp=${type}`;
}

export default function Cards() {
  const { data, error, reload } = useData<CardsData>("/api/cards");
  const [status, setStatus] = useState("all");
  const [kind, setKind] = useState("all");
  const [open, setOpen] = useState<Card | null>(null);
  const [edit, setEdit] = useState<{ card?: Card; obs?: Observation; confirm?: boolean } | null>(null);
  const [err, setErr] = useState<unknown>(null);

  const cards = (data?.cards || []).filter((c) => (status === "all" || c.status === status) && (kind === "all" || c.kind === kind));
  const act = async (fn: () => Promise<unknown>) => {
    setErr(null);
    try { await fn(); reload(); } catch (e) { setErr(e); }
  };
  const pattern = data?.cards.filter((c) => c.origin === "from_record").length ?? 0;
  const rule = data?.cards.filter((c) => c.status === "confirmed").length ?? 0;

  return (
    <>
      <h1>Cards</h1>
      <p className="lede">
        The loop proposed {pattern} pattern card{pattern === 1 ? "" : "s"} from the working set: rules the team follows that the
        agents missed, each backed by quotes from two or more incidents. A person confirms a pattern card to make it a rule card
        ({rule} confirmed so far), and marks the ones an agent must never break as hard limits. Single sightings are listed below
        as unexplained mismatches; only a person can turn one into a rule.
      </p>
      <ErrorNote error={error || err} />
      <div className="controls">
        <span><label>Status</label>
          <Seg value={status} options={["all", "candidate", "confirmed", "rejected"]} labels={{ all: "All", ...STATUS_LABEL }} onChange={setStatus} />
        </span>
        <span><label>Kind</label>
          <Seg value={kind} options={["all", "guidance", "hard_limit"]} labels={{ all: "All", ...KIND_LABEL }} onChange={setKind} />
        </span>
        <span style={{ flex: 1 }} />
        <button className="btn" onClick={() => setEdit({})}>Add a card</button>
      </div>
      <div className="grid">
        {cards.map((c) => (
          <div key={c.id} className={`card ${c.status}`}>
            <div className="labels">
              <span className="tag">{c.id}</span>
              <span className={`tag ${c.kind === "hard_limit" ? "accent" : ""}`}>{KIND_LABEL[c.kind] || c.kind}{c.status === "candidate" ? " (suggested)" : ""}</span>
              <span className="tag">{STATUS_LABEL[c.status]}</span>
              <span className="tag">{c.origin === "from_record" ? "From the record" : "Added by a person"}</span>
            </div>
            <div className="statement">{c.statement}</div>
            <div className="meta">
              {c.incidents.length} supporting incident{c.incidents.length === 1 ? "" : "s"}
              {c.incidents.length > 0 && <> ({c.incidents.join(", ")})</>}
              {" · "}{c.owner ? <>Owner {c.owner}, {when(c.confirmed_at)}</> : "No owner yet"}
            </div>
            {c.kind === "hard_limit" && (c.check || c.draft_check) && (
              <div className="meta mono">{c.check ? "Check" : "Draft check"}: {checkText(c.check || c.draft_check)}</div>
            )}
            {c.effect?.line && c.status === "confirmed" && <div className="effect">{c.effect.line}</div>}
            <div className="actions">
              <button className="btn small" onClick={() => setOpen(c)}>Open</button>
              {c.status !== "confirmed" && <button className="btn small primary" onClick={() => setEdit({ card: c, confirm: true })}>Confirm</button>}
              <button className="btn small" onClick={() => setEdit({ card: c })}>Edit</button>
              {c.status !== "rejected" && c.origin === "from_record" && (
                <button className="btn small" onClick={() => act(() => post(`/api/cards/${c.id}`, { status: "rejected" }))}>Reject</button>
              )}
              {c.status !== "candidate" && c.origin === "from_record" && (
                <button className="btn small" onClick={() => act(() => post(`/api/cards/${c.id}`, { status: "candidate" }))}>Back to candidate</button>
              )}
              {c.origin === "added_by_person" && (
                <button className="btn small" onClick={() => act(() => post(`/api/cards/${c.id}/delete`))}>Delete</button>
              )}
            </div>
          </div>
        ))}
        {data && cards.length === 0 && <div className="muted">No cards match these filters.</div>}
      </div>

      <h2 style={{ marginTop: 28 }}>Unexplained mismatches</h2>
      <p className="lede">Decision points where an agent differed from the team and the loop could not find the same thing in a second incident. One sighting is not a pattern: a person who knows why can write the rule.</p>
      <table>
        <thead><tr><th>Decision point</th><th>Agents decided</th><th>Team decided</th><th>What the loop saw</th><th></th></tr></thead>
        <tbody>
          {data?.observations.map((o) => (
            <tr key={o.id}>
              <td><a href={replayLink(o.dp_id)}>{o.incident_id}</a> {o.type}</td>
              <td>{o.agents.map((a) => <div key={a.agent}>{a.agent}: <span className="mono">{decisionText(a)}</span> <span className="faint">({a.verdict})</span></div>)}</td>
              <td className="mono">{decisionText(o.team)}</td>
              <td>{o.statement || <span className="faint">No candidate rule covers it.</span>}
                {o.evidence.map((q, i) => <div key={i} className="quote">“{q.quote}”</div>)}
              </td>
              <td>{o.card_id ? <span className="tag">Rule card {o.card_id}</span> :
                <button className="btn small primary" onClick={() => setEdit({ obs: o })}>Create rule card</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {open && <CardModal card={open} onClose={() => setOpen(null)} />}
      {edit && data && (
        <EditModal {...edit} vocab={data.vocabulary} onClose={() => setEdit(null)}
          onSaved={() => { setEdit(null); reload(); }} />
      )}
    </>
  );
}

function checkText(c: Check | null) {
  if (!c) return "";
  const w = c.window ? `, ${c.window.start} to ${c.window.end} ${c.window.tz}` : ", always";
  return `${c.action} on ${c.target}${w}`;
}

function CardModal({ card, onClose }: { card: Card; onClose: () => void }) {
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="labels" style={{ display: "flex", gap: 6, marginBottom: 8 }}>
          <span className="tag">{card.id}</span><span className="tag">{KIND_LABEL[card.kind]}</span><span className="tag">{STATUS_LABEL[card.status]}</span>
        </div>
        <h2>{card.statement}</h2>
        <table>
          <tbody>
            <tr><th>Reason</th><td>{card.reason || <span className="faint">None recorded: the record shows what the team did, not why.</span>}
              {card.reason_source && <span className="tag" style={{ marginLeft: 6 }}>source: {card.reason_source}</span>}</td></tr>
            <tr><th>Scope</th><td>{[card.scope?.incident_type, card.scope?.component, card.scope?.window].filter(Boolean).join("; ")}</td></tr>
            <tr><th>Origin</th><td>{card.origin === "from_record" ? "From the record" : "Added by a person"}</td></tr>
            <tr><th>Owner</th><td>{card.owner ? `${card.owner}, ${when(card.confirmed_at)}` : "–"}</td></tr>
            {card.kind === "hard_limit" && <tr><th>Check</th><td className="mono">{checkText(card.check) || `Draft: ${checkText(card.draft_check)}`}</td></tr>}
            <tr><th>Effect</th><td>{card.effect?.line || <span className="faint">Shown after evaluation.</span>}
              {card.effect?.evaluated && Object.entries(card.effect.per_agent).map(([a, e]) => (
                <div key={a} className="muted">{AGENT_LABEL[a]}: to a match {e.to_match.join(", ") || "none"}; away from a match {e.from_match.join(", ") || "none"}; blocked {e.blocked}</div>
              ))}</td></tr>
          </tbody>
        </table>
        <h3 style={{ marginTop: 14 }}>Evidence</h3>
        {card.evidence.length === 0 && <div className="faint">No quotes.</div>}
        {card.evidence.map((e) => (
          <div key={e.id} style={{ marginBottom: 8 }}>
            <a href={replayLink(e.dp_id)} onClick={onClose}>{e.incident_id} · {e.dp_id.split(":")[1]}</a>{" "}
            <span className="faint">{e.source}</span>
            {e.quote && <div className="quote">“{e.quote}”</div>}
          </div>
        ))}
        <div style={{ textAlign: "right" }}><button className="btn" onClick={onClose}>Close</button></div>
      </div>
    </div>
  );
}

function EditModal({ card, obs, confirm, vocab, onClose, onSaved }: {
  card?: Card; obs?: Observation; confirm?: boolean;
  vocab: CardsData["vocabulary"]; onClose: () => void; onSaved: () => void;
}) {
  const isNew = !card;
  const draft = card?.check || card?.draft_check || null;
  const [statement, setStatement] = useState(card?.statement || "");
  const [reason, setReason] = useState(card?.reason || "");
  const [kind, setKind] = useState(card?.kind || "guidance");
  const [action, setAction] = useState(draft?.action || "failover_database");
  const [target, setTarget] = useState(draft?.target || "payments-db");
  const [useWindow, setUseWindow] = useState(!!draft?.window);
  const [wStart, setWStart] = useState(draft?.window?.start || "16:00");
  const [wEnd, setWEnd] = useState(draft?.window?.end || "17:30");
  const [wTz, setWTz] = useState(draft?.window?.tz || "America/New_York");
  const [component, setComponent] = useState(card?.scope?.component || "");
  const [scopeWindow, setScopeWindow] = useState(card?.scope?.window || "");
  const [owner, setOwner] = useState(localStorage.getItem("lore-owner") || "");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setErr(null);
    setBusy(true);
    localStorage.setItem("lore-owner", owner);
    const check = kind === "hard_limit" ? { action, target, window: useWindow ? { start: wStart, end: wEnd, tz: wTz } : null } : null;
    const scope = { incident_type: card?.scope?.incident_type || "database connection exhaustion", component: component || null, window: scopeWindow || null };
    try {
      if (isNew) {
        await post("/api/cards", { statement, reason: reason || null, kind, check, scope, owner, observation_id: obs?.id || null });
      } else {
        await post(`/api/cards/${card!.id}`, { statement, reason, kind, check, scope, owner, ...(confirm ? { status: "confirmed" } : {}) });
      }
      onSaved();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };

  const title = isNew ? (obs ? `Create a rule card from ${obs.incident_id} ${obs.type}` : "Add a rule card") : confirm ? `Confirm ${card!.id}` : `Edit ${card!.id}`;
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        {obs && (
          <div className="notice">
            Agents decided {obs.agents.map((a) => `${a.agent}: ${decisionText(a)}`).join("; ")}. The team decided {decisionText(obs.team)}.
            Write what the team knows and the record never said.
          </div>
        )}
        <div className="field"><label>Statement</label>
          <textarea value={statement} onChange={(e) => setStatement(e.target.value)} placeholder="The rule, in one or two plain sentences." /></div>
        <div className="field"><label>Reason (optional)</label>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why the team does this." /></div>
        <div className="row2">
          <div className="field"><label>Scope: service, database or team</label>
            <input value={component} onChange={(e) => setComponent(e.target.value)} /></div>
          <div className="field"><label>Scope: time window</label>
            <input value={scopeWindow} onChange={(e) => setScopeWindow(e.target.value)} placeholder="e.g. 16:00-17:30 America/New_York" /></div>
        </div>
        <div className="field"><label>Kind</label>
          <span><Seg value={kind} options={["guidance", "hard_limit"]} labels={KIND_LABEL} onChange={setKind} /></span>
        </div>
        {kind === "hard_limit" && (
          <div className="notice">
            <strong>Hard-limit check.</strong> Code blocks any decision with this action and target{useWindow ? " inside the window" : ""}.
            {card?.draft_check && " Prefilled from the pattern finder's draft."}
            <div className="row2" style={{ marginTop: 8 }}>
              <div className="field"><label>Action</label>
                <select value={action} onChange={(e) => setAction(e.target.value)}>
                  {vocab.all_actions.map((a) => <option key={a}>{a}</option>)}
                </select></div>
              <div className="field"><label>Target</label>
                <select value={target} onChange={(e) => setTarget(e.target.value)}>
                  {vocab.names.map((n) => <option key={n}>{n}</option>)}
                </select></div>
            </div>
            <label><input type="checkbox" checked={useWindow} onChange={(e) => setUseWindow(e.target.checked)} /> Only inside a time window</label>
            {useWindow && (
              <div className="row2" style={{ marginTop: 6, gridTemplateColumns: "1fr 1fr 2fr" }}>
                <div className="field"><label>Start</label><input value={wStart} onChange={(e) => setWStart(e.target.value)} /></div>
                <div className="field"><label>End</label><input value={wEnd} onChange={(e) => setWEnd(e.target.value)} /></div>
                <div className="field"><label>Time zone</label><input value={wTz} onChange={(e) => setWTz(e.target.value)} /></div>
              </div>
            )}
          </div>
        )}
        {(confirm || isNew) && (
          <div className="field"><label>Your name (recorded as the card's owner)</label>
            <input value={owner} onChange={(e) => setOwner(e.target.value)} /></div>
        )}
        <ErrorNote error={err} />
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={busy || !statement.trim()} onClick={save}>
            {isNew ? "Create rule card" : confirm ? "Confirm" : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}
