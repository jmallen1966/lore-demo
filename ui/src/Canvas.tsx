import { CanvasTools } from "./slot";
import { Component, ReactNode, useEffect, useState } from "react";
import { Judge, judgePairs, runOperation, writeMapping, writeReplays, ViewRef } from "./api";
import { Map } from "./views/Preview";
import { Sources, SourcesData } from "./views/Sources";
import { Profile, ProfileData } from "./views/Profile";
import { Schema, SchemaData } from "./views/Schema";
import { MappingDraft, DraftData } from "./views/MappingDraft";
import { Preview, PreviewData } from "./views/Preview";
import { Rejects, RejectsData } from "./views/Rejects";
import { Status, StatusData } from "./views/Status";
import { Workspace, WorkspaceData } from "./views/Workspace";
import { Entities, EntitiesData } from "./views/Entities";
import { Entity, EntityData } from "./views/Entity";
import { Matches, MatchesData } from "./views/Matches";
import { Candidates, CandidatesData } from "./views/Candidates";
import { Trust, TrustData } from "./views/Trust";
import { Guide, GuideData } from "./views/Guide";
import { About, AboutData } from "./views/About";
import { Work, WorkData } from "./views/Work";
import { Pending, PendingData } from "./views/Pending";
import { Decisions, DecisionsData } from "./views/Decisions";
import { Coverage, CoverageData } from "./views/Coverage";
import { Tickets, TicketsData } from "./views/Tickets";
import { Incident, IncidentData, Write } from "./views/Incident";
import { Replay, ReplayData } from "./views/Replay";
import { Graph, GraphData } from "./views/Graph";
import { GraphView, GraphViewData, GraphArgs } from "./views/GraphView";
import { Generic } from "./views/Generic";
import { LoadView, LoadData } from "./views/Load";
import { Runbook, RunbookData, Runbooks, RunbooksData } from "./views/Runbooks";

/** A view to open, and what to say in the chat about it: the person's words, or from "assistant" the mapping
 *  model's own words when its job ended. Empty says nothing. */
/** A view a page opens, with what the person did as their own words; `from` "assistant" puts the words in the chat as
 *  the mapping model's instead; `done` says the conversation about a mapping is over, the mapping approved and loaded. */
export type OnView = (view: ViewRef, said: string, from?: "assistant", done?: boolean) => void;

type State = { status: "empty" } | { status: "loading" } | { status: "error"; message: string }
  | { status: "ready"; view: ViewRef; data: unknown };   // the data is kept with the view it answers

export function Canvas({ view, token, onSaid, onClear, onView, onBack, onForward }: { view: ViewRef | null; token: string;
  onSaid?: (text: string, from?: "assistant") => void; onClear?: () => void; onView?: OnView;
  onBack?: () => void; onForward?: () => void }) {
  const [state, setState] = useState<State>({ status: "empty" });
  const [fetched, setFetched] = useState(0);         // bumped after a panel action, to fetch the view again
  const [tools, setTools] = useState<HTMLElement | null>(null);   // the header slot views portal their controls into

  useEffect(() => {
    if (!view) { setState({ status: "empty" }); return; }
    let cancelled = false;
    if (fetched === 0) setState({ status: "loading" });
    runOperation(view, token)
      .then((data) => !cancelled && setState({ status: "ready", view, data }))
      .catch((e) => !cancelled && setState({ status: "error", message: String(e.message ?? e) }));
    return () => { cancelled = true; };
  }, [view, token, fetched]);

  // An action a person takes on the canvas, as themselves: the operation runs through the API with their token,
  // never through the assistant. The view is then fetched again so it shows the outcome, and what they did goes
  // into the conversation in their own words, so the assistant can carry on with what they asked for.
  // A read a view makes for itself, as the signed-in user, to show more of what it already lists.
  const load = (operation: string, args: Record<string, unknown>) => runOperation({ kind: "", operation, arguments: args }, token);

  const act = async (operation: string, args: Record<string, unknown>, said?: string, from?: "assistant") => {
    await runOperation({ kind: "", operation, arguments: args }, token);
    setFetched((n) => n + 1);
    if (said) onSaid?.(said, from);
    if (operation === "ingest_run_loads") void judge({ kind: "all" }).catch(() => undefined);   // the judging pass over every kind follows a load
  };
  // The judging pass, run by the assistant service as the signed-in user via the assistant: after a load, or asked
  // for on the decisions list or the candidates. The view is fetched again when it ends, so the proposals show.
  const judge: Judge = (ask, onProgress) => judgePairs(ask, token, onProgress).finally(() => setFetched((n) => n + 1));
  // The replay job, run by the assistant service as the signed-in user; the view asks for it and follows it.
  const write: Write = (ask, onProgress) => writeReplays(ask, token, onProgress);
  // The mapping job, run by the assistant service as the signed-in user: the tick on the inventory list, Map, Remap
  // against a pull, or a change asked on the mapping page; the view asks for it and follows it.
  const map: Map = (ask, onProgress) => writeMapping(ask, token, onProgress);

  return (
    <main className="canvas">
      <header className="panel-head">
        <span className="head-title">
          <span className="nav">
            <button type="button" className="clear" onClick={onBack} disabled={!onBack} title="Back to the view before">◀</button>
            <button type="button" className="clear" onClick={onForward} disabled={!onForward} title="Forward again">▶</button>
          </span>
          {view ? title(view, state.status === "ready" ? state.data : undefined) : "Canvas"}
        </span>
        <span className="head-tools" ref={setTools} />
        <span className="head-actions">
          {view && <button type="button" className="clear" onClick={onClear}>Clear</button>}
        </span>
      </header>
      <div className={`canvas-body ${state.status === "ready" ? "filled" : ""}`}>
        {state.status === "empty" && <p className="hint">Views the assistant brings back appear here.</p>}
        {state.status === "loading" && <p className="hint">…</p>}
        {state.status === "error" && <p className="hint error">{state.message}</p>}
        {state.status === "ready" && <Guard key={state.view.operation + JSON.stringify(state.view.arguments)}>
          <CanvasTools.Provider value={tools}>{render(state.view.kind, state.data, act, onView, load, token, write, map, judge)}</CanvasTools.Provider>
        </Guard>}
      </div>
    </main>
  );
}

/** The view's kind and what it is of: the shown thing's name when the data has one, else the arguments that name
 * it: "entity · Payments API", "preview · servicenow/cmdb". */
function title(view: ViewRef, data?: unknown): string {
  const d = (data && typeof data === "object" ? data : {}) as { name?: unknown; focus_name?: unknown; focus?: unknown };
  const name = typeof d.name === "string" ? d.name : typeof d.focus_name === "string" ? d.focus_name : "";
  if (view.kind === "graph") return name ? `estate · ${name}` : d.focus === "" ? "estate" : "estate";
  if (view.kind === "runbooks") return "runbooks";
  if (view.kind === "runbook") return name ? `runbook · ${name}` : "runbook";
  if (view.kind === "sources") return "inventory data";
  const named = Object.values(view.arguments).filter((v): v is string => typeof v === "string" && v !== "");
  const of = name || named.join("/");
  return of ? `${view.kind} · ${of}` : view.kind;
}

/** The pages a person reaches several times a session, opened with a click and no model call (2026-12-17): each is a
 *  view the assistant also opens on request, and the chat is told, so "it" in the next question is the page. The row
 *  sits in the app bar beside the name and the role, the one on view lit. */
export function Openers({ view, onView }: { view: ViewRef | null; onView: OnView }) {
  return (
    <span className="openers" aria-label="Open a page">
      {OPENERS.map((o) => (
        <button key={o.kind} type="button" className={`clear${view?.kind === o.kind ? " on" : ""}`}
                onClick={() => onView({ kind: o.kind, operation: o.operation, arguments: o.arguments }, `I opened the ${o.said} on the canvas.`)}>
          {o.label}
        </button>
      ))}
    </span>
  );
}

const OPENERS: { label: string; kind: string; operation: string; arguments: Record<string, unknown>; said: string }[] = [
  { label: "Inventory", kind: "sources", operation: "explore_list_inventory", arguments: {}, said: "inventory" },
  { label: "Trust", kind: "trust", operation: "admin_get_trust", arguments: {}, said: "trust table" },
  { label: "Schema", kind: "schema", operation: "explore_get_schema", arguments: {}, said: "schema" },
  { label: "Work", kind: "work", operation: "review_list_work", arguments: { limit: 1000 }, said: "work list" },   // the whole queue in one read
  { label: "Estate", kind: "graph", operation: "explore_get_graph", arguments: { entity_id: "" }, said: "graph of the estate" },
  { label: "Runbooks", kind: "runbooks", operation: "explore_list_runbooks", arguments: {}, said: "runbooks" },
  { label: "Incidents", kind: "tickets", operation: "incident_list_tickets", arguments: { limit: 200 }, said: "incident tickets" },
];

/** A view that throws shows a message in the canvas instead of taking the whole page down. */
class Guard extends Component<{ children: ReactNode }, { message: string | null }> {
  state = { message: null };
  static getDerivedStateFromError(e: unknown) { return { message: String((e as Error)?.message ?? e) }; }
  render() {
    return this.state.message ? <p className="hint error">This view could not be shown: {this.state.message}</p> : this.props.children;
  }
}

type Act = (operation: string, args: Record<string, unknown>, said?: string, from?: "assistant") => Promise<void>;
type Load = (operation: string, args: Record<string, unknown>) => Promise<unknown>;

function render(kind: string, data: unknown, act: Act, onView?: OnView, load?: Load, me?: string,
                write?: Write, map?: Map, judge?: Judge) {
  const open = (id: string, name: string) => onView?.(
    { kind: "entity", operation: "explore_get_entity", arguments: { entity_id: id } }, `I opened ${name} on the canvas.`);
  const graph = (id: string, name: string) => onView?.(
    { kind: "graph", operation: "explore_get_graph", arguments: { entity_id: id } }, `I opened the graph around ${name} on the canvas.`);
  switch (kind) {
    case "sources": return <Sources data={data as SourcesData} onView={onView} act={act} map={map} />;
    case "profile": return <Profile data={data as ProfileData} />;
    case "schema": return <Schema data={data as SchemaData} />;
    case "mapping": return <MappingDraft data={data as DraftData} act={act} load={load} onView={onView} />;
    case "preview": return <Preview data={data as PreviewData} act={act} onView={onView} />;
    case "rejects": return <Rejects data={data as RejectsData} load={load} />;
    case "status": return <Status data={data as StatusData} />;
    case "workspace": return <Workspace data={data as WorkspaceData} />;
    case "entities": return <Entities data={data as EntitiesData} act={act} open={open} load={load} />;
    case "entity": return <Entity data={data as EntityData} act={act} open={open} me={me} graph={onView ? graph : undefined} />;
    case "matches": return <Matches data={data as MatchesData} act={act} />;
    case "candidates": return <Candidates data={data as CandidatesData} act={act} judge={judge} />;
    case "trust": return <Trust data={data as TrustData} act={act} load={load} />;
    case "guide": {
      const page = (process: string, title: string) => onView?.(
        { kind: "guide", operation: "explore_get_guide", arguments: { process } }, `I opened the manual page ${title} on the canvas.`);
      return <Guide data={data as GuideData} open={onView ? page : undefined} />;
    }
    case "about": return <About data={data as AboutData} />;
    case "work": return <Work data={data as WorkData} act={act} onView={onView} judge={judge} load={load} />;
    case "pending": return <Pending data={data as PendingData} act={act} />;
    case "decisions": return <Decisions data={data as DecisionsData} open={open} />;
    case "coverage": return <Coverage data={data as CoverageData} />;
    case "tickets": {
      const pick = (number: string) => onView?.(
        { kind: "incident", operation: "incident_get_records", arguments: { number } }, `I opened ${number} on the canvas.`);
      return <Tickets data={data as TicketsData} pick={onView ? pick : undefined} load={load} write={write} />;
    }
    case "incident": return <Incident data={data as IncidentData} load={load} act={act} write={write} onView={onView} />;
    case "replay": return <Replay data={data as ReplayData} act={act} onView={onView} />;
    case "load": return <LoadView data={data as LoadData} act={act} />;
    case "runbooks": return <Runbooks data={data as RunbooksData} pick={onView ? (id, name) =>
      onView({ kind: "runbook", operation: "explore_get_runbook", arguments: { trigger_id: id } }, `I opened the runbook for ${name} on the canvas.`) : undefined} />;
    case "runbook": return <Runbook data={data as RunbookData} open={open} />;
    case "counts": {
      const list = (type: string) => onView?.(
        { kind: "entities", operation: "explore_search_entities", arguments: { query: "", type, limit: 200 } },
        `I listed the ${type} entities on the canvas.`);
      return <Graph data={data as GraphData} list={onView ? list : undefined} />;
    }
    case "graph": {
      const go = (args: GraphArgs, say: string) => onView?.({ kind: "graph", operation: "explore_get_graph", arguments: args }, say);
      return <GraphView data={data as GraphViewData} go={onView ? go : undefined} open={open} />;
    }
    default: return <Generic data={data} />;
  }
}
