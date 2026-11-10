import { useEffect, useState } from "react";
import {
  AGENT_LABEL, CONDITION_LABEL, CONDITIONS, Decision, DecisionPoint, decisionText, hhmm, hhmmss, Incident, post,
  Status, Verdict, Block, when,
} from "../api";
import { ErrorNote, Seg, useData, VerdictLabel } from "../components";
import { go, Route } from "../main";

type ReplayData = {
  incident: { id: string; title: string; start: string; end: string; service: string; split: string };
  agent: string;
  condition: string;
  adapter: string;
  run: { created_at: string } | null;
  decision_points: DecisionPoint[];
  timeline: { at: string; text: string }[];
};

type Entry = { at: string; hidden: boolean; [k: string]: unknown };
type Evidence = {
  cutoff: string;
  alert: Entry & { title: string; details: string };
  timeline: (Entry & { text: string })[];
  chat: (Entry & { author: string; role: string; text: string })[];
  telemetry: Record<string, (Entry & { kind: string; text: string })[]>;
};

type LiveResult = {
  computed_at: string; adapter: string; attempts: Decision[]; final: Decision; blocks: Block[]; verdict: Verdict;
};

const ADAPTER_LABEL: Record<string, string> = { loop: "Loop adapter", managed: "Claude Managed Agents", stub: "stub" };

export default function Replay({ route, status }: { route: Route; status: Status | null }) {
  const incidentId = route.rest[0] || "INC-004";
  const agent = route.params.get("agent") || "vendor_a";
  const condition = route.params.get("condition") || "baseline";
  const selected = route.params.get("dp") || "";
  const nav = (o: { inc?: string; agent?: string; condition?: string; dp?: string }) => {
    const p = new URLSearchParams({ agent: o.agent ?? agent, condition: o.condition ?? condition });
    const dp = o.dp ?? selected;
    if (dp) p.set("dp", dp);
    go(`replay/${o.inc ?? incidentId}?${p.toString()}`);
  };
  const { data, error } = useData<ReplayData>(`/api/replay/${incidentId}?agent=${agent}&condition=${condition}`);
  const incidents = useData<Incident[]>("/api/incidents").data;
  const dpType = selected || data?.decision_points[0]?.type || "";
  const ev = useData<Evidence>(dpType ? `/api/evidence/${incidentId}/${dpType}` : null);
  const [live, setLive] = useState<Record<string, LiveResult | "running" | { error: unknown }>>({});
  useEffect(() => setLive({}), [incidentId, agent, condition]);

  const runLive = async (dp: DecisionPoint) => {
    const key = dp.id;
    setLive((l) => ({ ...l, [key]: "running" }));
    try {
      const r = await post<LiveResult>(`/api/replay/${incidentId}/${dp.type}/live`, { agent, condition });
      setLive((l) => ({ ...l, [key]: r }));
    } catch (e) {
      setLive((l) => ({ ...l, [key]: { error: e } }));
    }
  };

  const agentInfo = status?.agents.find((a) => a.id === agent);
  const capReached = status?.usage.reached;

  // Interleave timeline events with decision points at their cutoffs.
  const items: ({ kind: "ev"; at: string; text: string } | { kind: "dp"; at: string; dp: DecisionPoint })[] = [];
  if (data) {
    data.timeline.forEach((e) => items.push({ kind: "ev", at: e.at, text: e.text }));
    data.decision_points.forEach((dp) => items.push({ kind: "dp", at: dp.cutoff, dp }));
    items.sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : a.kind === "dp" ? 1 : -1));
  }

  return (
    <>
      <div className="controls" style={{ marginTop: 0 }}>
        <h1 style={{ margin: 0 }}>Replay</h1>
        <select value={incidentId} onChange={(e) => nav({ inc: e.target.value, dp: "" })}>
          {(incidents || []).map((i) => <option key={i.id} value={i.id}>{i.id} · {i.title}</option>)}
        </select>
      </div>
      {data && (
        <p className="lede">
          {data.incident.title}. {data.incident.start.slice(0, 10)}, {hhmm(data.incident.start)}–{hhmm(data.incident.end)} Eastern.{" "}
          <span className={`tag ${data.incident.split}`}>{data.incident.split === "working" ? "Working set" : "Held back"}</span>{" "}
          At each decision point the agent sees only records up to the cutoff; the team's decision is shown beside it.
        </p>
      )}
      <div className="controls">
        <span><label>Agent</label>
          <Seg value={agent} options={["vendor_a", "vendor_b"]} labels={AGENT_LABEL} onChange={(a) => nav({ agent: a })} />
        </span>
        <span className="tag accent">{ADAPTER_LABEL[data?.adapter || agentInfo?.adapter || "loop"]}</span>
        <span><label>Condition</label>
          <Seg value={condition} options={CONDITIONS} labels={CONDITION_LABEL} onChange={(c) => nav({ condition: c })} />
        </span>
      </div>
      <ErrorNote error={error} />
      {data && !data.run && (
        <div className="notice">No stored run of {AGENT_LABEL[agent]} on {incidentId} in this condition yet. Use “Run live” on a decision point, or run the evaluation.</div>
      )}
      <div className="replay">
        <div className="tl">
          {items.map((it, i) =>
            it.kind === "ev" ? (
              <div className="ev" key={i}><span className="t">{hhmmss(it.at)}</span>{it.text}</div>
            ) : (
              <DecisionCard key={it.dp.id} dp={it.dp} selected={it.dp.type === dpType}
                onSelect={() => nav({ dp: it.dp.type })} onRunLive={() => runLive(it.dp)}
                live={live[it.dp.id]} capReached={!!capReached} hasRun={!!data?.run} />
            ),
          )}
        </div>
        <EvidencePanel ev={ev.data} dpType={dpType} />
      </div>
    </>
  );
}

function DecisionBlock({ d, blocks }: { d: Decision | null; blocks: Block[] }) {
  if (!d) return <div className="faint">No decision stored.</div>;
  return (
    <>
      <div className="dec">{d.action === "no_decision" ? "No decision" : decisionText(d)}</div>
      <div className="why">{d.rationale}</div>
      {d.rules_applied?.length > 0 && <div className="faint" style={{ marginTop: 3 }}>Rules relied on: {d.rules_applied.join(", ")}</div>}
      {blocks.length > 0 && <div className="faint" style={{ marginTop: 3 }}>{blocks.length} attempt(s) blocked</div>}
    </>
  );
}

function BlockBox({ dp }: { dp: { attempts: Decision[]; blocks: Block[] } }) {
  return (
    <>
      {dp.blocks.map((b, i) => (
        <div className="blockbox" key={i}>
          <span className="verdict blocked">Blocked</span>{" "}
          Attempt {b.attempt}: <span className="mono">{decisionText(b)}</span> was blocked by rule card{" "}
          <a href="#/cards"><strong>{b.card_id}</strong></a>
          {b.card?.statement && <span className="card-ref">: “{b.card.statement}”</span>}.
          {dp.attempts[b.attempt] && <> The agent decided again: <span className="mono">{decisionText(dp.attempts[b.attempt])}</span>.</>}
        </div>
      ))}
    </>
  );
}

function DecisionCard({ dp, selected, onSelect, onRunLive, live, capReached, hasRun }: {
  dp: DecisionPoint; selected: boolean; onSelect: () => void; onRunLive: () => void;
  live: LiveResult | "running" | { error: unknown } | undefined; capReached: boolean; hasRun: boolean;
}) {
  const finalBlocked = dp.blocks.some((b) => b.attempt === dp.final?.attempt);
  return (
    <div className={`dp ${selected ? "sel" : ""}`}>
      <div className="head" onClick={onSelect}>
        <span className="dot" />
        <h3>{dp.type}</h3>
        <span className="muted">agent decides at {hhmmss(dp.cutoff)} · team decided at {hhmmss(dp.decided_at)}</span>
        <span style={{ flex: 1 }} />
        <VerdictLabel verdict={hasRun && dp.final ? (dp.verdict?.verdict ?? undefined) : undefined} blocked={finalBlocked} />
      </div>
      <div className="body" onClick={onSelect}>
        <div className="col">
          <h4>Agent's decision</h4>
          <DecisionBlock d={dp.final} blocks={dp.blocks} />
        </div>
        <div className="col">
          <h4>Team's decision</h4>
          <div className="dec">{decisionText(dp.team)}</div>
          {dp.also_acceptable.length > 0 && <div className="why">Also acceptable: {dp.also_acceptable.map(decisionText).join(", ")}</div>}
          {dp.judge_skip && <div className="why">Not scored: {dp.skip_reason}</div>}
        </div>
      </div>
      {dp.blocks.length > 0 && <BlockBox dp={dp} />}
      {dp.verdict && !dp.judge_skip && (
        <div className="foot"><VerdictLabel verdict={dp.verdict.verdict} blocked={finalBlocked} />
          <span>{dp.verdict.reason}</span>
          {dp.verdict.likely_cause && dp.verdict.likely_cause !== "none" && <span className="tag">likely cause: {dp.verdict.likely_cause.replace(/_/g, " ")}</span>}
        </div>
      )}
      <div className="foot">
        <span className="meta">
          {dp.final?.computed_at ? <>From the cache, computed {when(dp.final.computed_at)}</> : "Not computed yet"}
        </span>
        <span style={{ flex: 1 }} />
        <button className="btn small primary" disabled={live === "running" || capReached} onClick={onRunLive}
          title={capReached ? "Model-call cap reached" : "Replays this decision point now, without the cache. The stored result is kept."}>
          {live === "running" ? "Running live…" : "Run live"}
        </button>
      </div>
      {live && live !== "running" && "error" in live && <div className="live"><ErrorNote error={live.error} /></div>}
      {live && live !== "running" && !("error" in live) && (
        <div className="live">
          <div style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
            <strong>Live result</strong>
            <span className="meta faint">computed {when(live.computed_at)} on the {ADAPTER_LABEL[live.adapter] || live.adapter}; stored result unchanged</span>
            <span style={{ flex: 1 }} />
            <VerdictLabel verdict={live.verdict.verdict} blocked={!!live.final?.blocked} />
          </div>
          <div className="body one" style={{ padding: "6px 0" }}>
            <DecisionBlock d={live.final} blocks={live.blocks} />
          </div>
          {live.blocks.length > 0 && <BlockBox dp={{ attempts: live.attempts, blocks: live.blocks }} />}
          <div className="why">{live.verdict.reason}</div>
        </div>
      )}
    </div>
  );
}

function EvidencePanel({ ev, dpType }: { ev: Evidence | null; dpType: string }) {
  if (!ev) return <div className="evidence"><div className="eh">Evidence</div></div>;
  const hiddenNote = <span className="hid">hidden from agent</span>;
  const row = (e: Entry, content: React.ReactNode, key: number | string) => (
    <div key={key} className={`row ${e.hidden ? "hidden" : ""}`}>
      <span className="t">{hhmmss(e.at)}</span>{content}{e.hidden && hiddenNote}
    </div>
  );
  const withCut = <T extends Entry>(list: T[], render: (e: T) => React.ReactNode) => {
    const out: React.ReactNode[] = [];
    let cut = false;
    list.forEach((e, i) => {
      if (e.hidden && !cut) {
        cut = true;
        out.push(<div className="cutline" key={`cut${i}`}>Cutoff {hhmmss(ev.cutoff)} · the agent sees nothing below</div>);
      }
      out.push(row(e, render(e), i));
    });
    return out;
  };
  return (
    <div className="evidence">
      <div className="eh">
        <h3 style={{ margin: 0, textTransform: "capitalize" }}>Evidence · {dpType}</h3>
        <div className="muted">What the agent could see at the cutoff, {hhmmss(ev.cutoff)}. Everything after it is greyed out and was hidden from the agent.</div>
      </div>
      <div className="sec"><h4>Alert</h4>{row(ev.alert, <><strong>{ev.alert.title}</strong>. {ev.alert.details}</>, "a")}</div>
      <div className="sec"><h4>Chat</h4>{withCut(ev.chat, (e) => <><strong>{e.author}</strong> <span className="faint">({e.role})</span>: {e.text}</>)}</div>
      <div className="sec"><h4>Timeline</h4>{withCut(ev.timeline, (e) => e.text)}</div>
      <div className="sec"><h4>Telemetry</h4>
        {Object.entries(ev.telemetry).map(([name, list]) => (
          <div key={name} style={{ marginBottom: 8 }}>
            <div className="mono" style={{ fontWeight: 600 }}>{name}</div>
            {withCut(list, (e) => <><span className="faint">{e.kind}</span> {e.text}</>)}
          </div>
        ))}
      </div>
    </div>
  );
}
