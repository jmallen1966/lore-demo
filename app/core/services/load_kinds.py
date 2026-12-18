"""The kind tools of a replay's load (owner's design of 2026-12-18): one tool per kind of line, each proposing the
line's node and the links it takes, so the mapping of a replay's kinds onto the graph lives in the tools rather than
in the assistant's prompt. A tool looks up what is a fact: the service a step touched and the KPI an alert fired are
found by the source ids the replay carries, the action before is the draft's order, the result rows between two
actions are the confirms of the link between them. A judgement stays the model's: whether a trigger, a team or a
role already on the graph is the one the replay means, which the tool helps by returning lookalikes, and the words
of a name, a problem, a when or a lesson. Every tool writes a proposal in the parts the load already shows and the
person decides; the general part tool stays for a line none of these fits.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.stamps import now
from ..ports.graph import EntityRecord, GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation
from ..schema import Schema
from .descriptions import description
from . import incidents
from .loads import Line, LineIn, LoadDraft, Part, Proposal, _line, _load, _own, _save, check_parts
from .replays import Reference, Replay, _latest

ACTION_KINDS = ("Check", "Action", "Call")
LESSON_KINDS = ("Caveat", "Rule")
REFERENCE_TYPES = {"Service": "Service", "Measure": "Signal", "Team": "Contact", "Role": "Role"}   # the rest put nothing
DEFAULT_KIND = {"Signal": "kpi", "Service": "technical", "Contact": "team"}    # a new referenced node's kind when none is given
TOOL_FOR = {"trigger": "incident_propose_trigger", "Alert": "incident_propose_signal", "Result": "incident_propose_result",
            **{k: "incident_propose_action" for k in ACTION_KINDS}, **{k: "incident_propose_lesson" for k in LESSON_KINDS},
            "open": "incident_propose_lesson", "referenced": "incident_propose_reference"}


class Lookalike(BaseModel):
    id: str
    type: str
    name: str
    kind: str
    sources: list[str]


class Proposed(BaseModel):
    """A kind tool's answer: the line with its proposal, what on the graph looks like a new node proposed (for the
    model to judge and, when one is the thing, propose again by its id), and a note on what was looked up."""
    line: Line
    lookalikes: list[Lookalike] = []
    note: str = ""


class TriggerIn(LineIn):
    name: str = Field(default="", description="For a new trigger, the service and its symptom in a few words, as a post-mortem names a problem on a system.")
    problem: str = Field(default="", description="For a new trigger, what is going wrong when it fires, in a paragraph, with what made this incident worth replaying.")
    entity_id: str = Field(default="", description="A trigger already on the graph for this problem, by its id, when the lookalikes or a search show one; name and problem then stay blank.")
    fires: str = Field(default="", description="The graph ids of the signals that fire it, comma separated; blank takes every measure the replay references that is on the graph.")
    reason: str = Field(min_length=1, description="Why the trigger is this, in a line, for the person deciding it.")


class SignalIn(LineIn):
    name: str = Field(default="", description="For a signal the graph does not have, its name; blank when the alert's KPI is on the graph, which the tool finds by the id the replay carries.")
    kind: str = Field(default="", description="For a new signal, one of kpi, state, change, report, spelled exactly so.")
    entity_id: str = Field(default="", description="A signal already on the graph, by its id, when the tool did not find it by the replay's id; name and kind then stay blank.")
    reason: str = Field(min_length=1, description="Why the alert becomes this, in a line, for the person deciding it.")


class ActionIn(LineIn):
    name: str = Field(min_length=1, description="The step as a procedure names it, a verb and its object, in a few words.")
    description: str = Field(default="", description="What the step does, in a sentence or two, when the name alone does not say.")
    when: str = Field(default="", description="The condition under which this step follows the one before, when the replay states one; blank when it is the only path. Not used on the first action, which has no step before.")
    confirms: str = Field(default="", description="What showed the step before worked; blank takes the result rows the replay puts between the two steps. Not used on the first action.")
    role: str = Field(default="", description="The role that did it, as a procedure names it, such as the on-call of a team; the tool uses a role of that name on the graph and proposes a new one otherwise.")
    role_id: str = Field(default="", description="A role already on the graph, by its id, in place of a name.")
    reason: str = Field(min_length=1, description="Why the step becomes this, in a line, for the person deciding it.")


class ResultIn(LineIn):
    reason: str = Field(min_length=1, description="Why the result puts nothing of its own on the graph, in a line.")


class LessonIn(LineIn):
    text: str = Field(min_length=1, description="The lesson as a sentence people would say, the strongest form of it.")
    about: str = Field(default="", description="The id of the line the lesson is about, such as step:3; blank takes the action above a caveat or rule, or the trigger when none is above, and the trigger for an item still open.")
    reason: str = Field(min_length=1, description="Why the line is this lesson, in a line, for the person deciding it.")


class ReferenceIn(LineIn):
    entity_id: str = Field(default="", description="The entity on the graph the name means, by its id, when the tool's lookalikes or a search show it; name and kind then stay blank.")
    name: str = Field(default="", description="For a new node, its name as it goes on the graph; blank takes the replay's name.")
    kind: str = Field(default="", description="For a new node of a type with kinds: a team is a Contact of kind team; a measure is a Signal of kind kpi, state, change or report, kpi when blank; a service is one of business, offering, technical, platform, infrastructure, network, api, technical when blank.")
    reason: str = Field(min_length=1, description="Why the name becomes this, in a line, for the person deciding it.")


def _replay(workspace: ObjectStore, d: LoadDraft) -> Replay:
    r = _latest(workspace, d.number)
    if r is None or r.replay_id != d.replay_id:
        raise OperationError("no_load", f"The replay the load of {d.number} was drafted from is no longer the latest.")
    return r


def _ids(text: str) -> list[str]:
    """The ids in a referenced name's id text, "cmdb_ci: X; itsi_kpi_id: Y" or a bare id."""
    out = []
    for piece in text.replace(";", "\n").splitlines():
        v = piece.split(":", 1)[1] if ":" in piece else piece
        v = v.strip()
        if v and v != "—":
            out.append(v)
    return out


def _by_key(graph: GraphStore, scope: Scope, id_text: str, type: str) -> EntityRecord | None:
    """The entity a source id names, by the source key that ends in it, exactly; None when no id is on the graph."""
    for value in _ids(id_text):
        _, hits = graph.search(scope, value, type=type, limit=3)
        for e in hits:
            if any(str(k).endswith(":" + value) for k in e.fields.get("source_keys", [])):
                return e
    return None


def _steps_of(ref: Reference) -> set[str]:
    return {s.strip() for s in ref.steps.split(",") if s.strip()}


def _refs_for(replay: Replay, step: str, type: str) -> list[Reference]:
    """The referenced names of a type the replay ties to this step, or to the step it sits under."""
    parent = step.split(".")[0]
    return [r for r in replay.referenced if r.type == type and (step in _steps_of(r) or parent in _steps_of(r))]


def _lookalikes(graph: GraphStore, scope: Scope, name: str, type: str) -> list[Lookalike]:
    """What on the graph is named like this, by the whole name and then by its longest word, for the model to judge."""
    seen: dict[str, Lookalike] = {}
    words = sorted((w for w in name.replace("-", " ").split() if len(w) >= 3), key=len, reverse=True)
    for text in [name] + words[:2]:
        _, hits = graph.search(scope, text, type=type, limit=5)
        for e in hits:
            seen.setdefault(e.id, Lookalike(id=e.id, type=e.type, name=str(e.fields.get("name", "")), kind=str(e.fields.get("kind", "") or ""),
                                            sources=sorted({str(k).split(":")[0] for k in e.fields.get("source_keys", [])})))
    return list(seen.values())[:5]


def _existing(e: EntityRecord) -> Part:
    return Part(part="entity", type=e.type, entity_id=e.id)


def _parts_of(ln: Line) -> list[Part]:
    return ln.decision.parts if ln.decision else ln.proposal.parts if ln.proposal else []


def _before(d: LoadDraft, line_id: str, type: str) -> Line | None:
    """The nearest line before this one whose own entity is of the type, decided or proposed."""
    found = None
    for ln in d.lines:
        if ln.line_id == line_id:
            return found
        own = _own(_parts_of(ln))
        if own is not None and own.type == type and (ln.decision is None or ln.decision.status != "skipped"):
            found = ln
    return found


def _between(d: LoadDraft, a: str, b: str, kind: str) -> list[Line]:
    """The lines of a timeline kind between two lines of the draft, a line the person skipped left out."""
    out, inside = [], False
    for ln in d.lines:
        if ln.line_id == b:
            break
        if inside and ln.source == "step" and ln.kind == kind and not (ln.decision is not None and ln.decision.status == "skipped"):
            out.append(ln)
        if ln.line_id == a:
            inside = True
    return out


def _open_line(workspace: ObjectStore, number: str, line_id: str, tool: str) -> tuple[LoadDraft, Line]:
    """The draft and the line a kind tool works on: a load that is drafting, a line it has, undecided, and of a kind
    this tool is for."""
    if not incidents.TICKET_ID.match(number):
        raise OperationError("bad_number", f"{number} is not a ServiceNow incident number; they look like INC0010005.")
    d = _load(workspace, number)
    if d is None:
        raise OperationError("no_load", f"No load has been started for {number}.")
    if d.status == "approved":
        raise OperationError("already_loaded", f"The replay of {number} is already loaded; its load takes no more proposals.")
    ln = next((ln for ln in d.lines if ln.line_id == line_id), None)
    if ln is None:
        raise OperationError("no_such_line", f"The load of {number} has no line {line_id}.")
    if ln.decision is not None:
        raise OperationError("already_decided", f"Line {line_id} is {ln.decision.status}.")
    right = TOOL_FOR.get(ln.source if ln.source != "step" else ln.kind)
    if right != tool:
        raise OperationError("wrong_kind", f"Line {line_id} is {ln.kind or ln.source}; " + (f"{right} proposes it." if right else "the general part tool proposes it."))
    return d, ln


def _propose(workspace: ObjectStore, graph: GraphStore, schema: Schema, ctx: RequestContext, d: LoadDraft, ln: Line,
             parts: list[Part], reason: str) -> Line:
    """The line's proposal becomes these parts, checked as the general tool checks them, and the draft is saved."""
    parts = check_parts(graph, schema, Scope(ctx.client_id, ctx.scope), d, ln.line_id, parts, [])
    ln.proposal = Proposal(parts=parts, reason=reason, proposed_by=ctx.user_id, proposed_at=now())
    _save(workspace, d)
    return ln


def _active(graph: GraphStore, scope: Scope, entity_id: str, type: str) -> EntityRecord:
    e = graph.get_entity(scope, entity_id)
    if e is None or e.fields.get("status", "active") != "active" or e.type != type:
        raise OperationError("no_such_entity", f"No active {type} {entity_id} is on the graph.")
    return e


def propose_trigger(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: TriggerIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_trigger")
        scope = Scope(ctx.client_id, ctx.scope)
        lookalikes: list[Lookalike] = []
        if inp.entity_id:
            parts = [_existing(_active(graph, scope, inp.entity_id, "Trigger"))]
        else:
            if not inp.name.strip():
                raise OperationError("needs_name", "A new trigger needs its name; or give entity_id for one already on the graph.")
            lookalikes = _lookalikes(graph, scope, inp.name, "Trigger")
            parts = [Part(part="entity", type="Trigger", name=inp.name.strip(), fields={"problem": inp.problem.strip()} if inp.problem.strip() else {})]
        if inp.fires.strip():
            signals = [s.strip() for s in inp.fires.split(",") if s.strip()]
        else:
            found = {e.id: e for r in _replay(workspace, d).referenced if r.type == "Measure" for e in [_by_key(graph, scope, r.id, "Signal")] if e}
            signals = list(found)
        parts += [Part(part="link", relationship="FIRES", from_line=s, to_line=ln.line_id) for s in signals]
        line = _propose(workspace, graph, schema, ctx, d, ln, parts, inp.reason)
        note = (f"{len(signals)} signal{'s' if len(signals) != 1 else ''} the replay references are on the graph and fire it."
                if signals else "No measure the replay references is on the graph, so no signal fires it yet; the alert lines may bring new ones.")
        if lookalikes:
            note += f" {len(lookalikes)} trigger{'s' if len(lookalikes) != 1 else ''} on the graph are named like it; if one is this problem, propose again with its id."
        return Proposed(line=line, lookalikes=lookalikes, note=note)
    return run


def propose_signal(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: SignalIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_signal")
        scope = Scope(ctx.client_id, ctx.scope)
        replay = _replay(workspace, d)
        measures = _refs_for(replay, ln.step, "Measure")
        found = next((e for r in measures for e in [_by_key(graph, scope, r.id, "Signal")] if e), None)
        trigger = _line(d, "trigger")
        trigger_has = _own(_parts_of(trigger)) is not None and (trigger.decision is None or trigger.decision.status != "skipped")
        if inp.entity_id:
            found = _active(graph, scope, inp.entity_id, "Signal")
        if found is not None:
            parts = [_existing(found)]
            already = any(p.part == "link" and p.relationship == "FIRES" and p.from_line == found.id for p in _parts_of(trigger))
            if trigger_has and not already:
                parts.append(Part(part="link", relationship="FIRES", to_line="trigger"))
            note = f"The alert's KPI is on the graph as {found.fields.get('name', '')}" + (", already proposed as firing the trigger." if already else ".")
        else:
            if not inp.name.strip() or not inp.kind.strip():
                raise OperationError("needs_name", f"No signal the replay ties to step {ln.step} is on the graph; call again with name and kind for a new one, or entity_id for one that is.")
            parts = [Part(part="entity", type="Signal", kind=inp.kind.strip(), name=inp.name.strip())]
            services = {e.id for r in _refs_for(replay, ln.step, "Service") for e in [_by_key(graph, scope, r.id, "Service")] if e}
            parts += [Part(part="link", relationship="HAS", from_line=s, to_line=ln.line_id) for s in sorted(services)]
            if trigger_has:
                parts.append(Part(part="link", relationship="FIRES", to_line="trigger"))
            note = f"A new signal on {len(services)} service{'s' if len(services) != 1 else ''} the replay ties to this step."
        line = _propose(workspace, graph, schema, ctx, d, ln, parts, inp.reason)
        return Proposed(line=line, note=note + ("" if trigger_has else " The trigger line has no entity yet, so nothing fires it."))
    return run


def propose_action(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: ActionIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_action")
        scope = Scope(ctx.client_id, ctx.scope)
        replay = _replay(workspace, d)
        fields = {"description": inp.description.strip()} if inp.description.strip() else {}
        parts = [Part(part="entity", type="Action", name=inp.name.strip(), fields=fields)]
        before = _before(d, ln.line_id, "Action")
        notes = []
        if before is None:
            trigger = _line(d, "trigger")
            if _own(_parts_of(trigger)) is not None and (trigger.decision is None or trigger.decision.status != "skipped"):
                parts.append(Part(part="link", relationship="STARTS", from_line="trigger", to_line=ln.line_id))
                notes.append("The first step: the trigger starts it.")
            else:
                notes.append("The first step, but the trigger line has no entity yet, so nothing starts it.")
        else:
            confirms = inp.confirms.strip() or "; ".join(r.text for r in _between(d, before.line_id, ln.line_id, "Result"))
            parts.append(Part(part="link", relationship="NEXT", from_line=before.line_id, to_line=ln.line_id, when=inp.when.strip(), confirms=confirms))
            notes.append(f"Follows line {before.line_id}" + (", confirmed by the result rows between them." if confirms and not inp.confirms.strip() else "."))
        lookalikes: list[Lookalike] = []
        if inp.role_id.strip():
            parts.append(Part(part="link", relationship="BY", to_line=_active(graph, scope, inp.role_id.strip(), "Role").id))
        elif inp.role.strip():
            lookalikes = _lookalikes(graph, scope, inp.role, "Role")
            same = [l for l in lookalikes if l.name.strip().lower() == inp.role.strip().lower()]
            if same:
                parts.append(Part(part="link", relationship="BY", to_line=same[0].id))
                notes.append(f"By the role {same[0].name}, already on the graph.")
            else:
                parts.append(Part(part="entity", type="Role", name=inp.role.strip(), key="role"))
                parts.append(Part(part="link", relationship="BY", to_line="role"))
                notes.append("By a new role, since none of that name is on the graph.")
        services = sorted({e.id for r in _refs_for(replay, ln.step, "Service") for e in [_by_key(graph, scope, r.id, "Service")] if e})
        parts += [Part(part="link", relationship="ACTS_ON", to_line=s) for s in services]
        notes.append(f"Acts on {len(services)} service{'s' if len(services) != 1 else ''} the replay ties to this step.")
        line = _propose(workspace, graph, schema, ctx, d, ln, parts, inp.reason)
        return Proposed(line=line, lookalikes=lookalikes, note=" ".join(notes))
    return run


def propose_result(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: ResultIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_result")
        line = _propose(workspace, graph, schema, ctx, d, ln, [], inp.reason)
        return Proposed(line=line, note="A result puts nothing of its own on the graph; the next step's link carries it as what confirmed the step before.")
    return run


def propose_lesson(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: LessonIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_lesson")
        about = inp.about.strip()
        if not about:
            before = _before(d, ln.line_id, "Action") if ln.source == "step" else None
            about = before.line_id if before is not None else "trigger"
        target = next((l for l in d.lines if l.line_id == about), None)
        if target is not None and (_own(_parts_of(target)) is None or (target.decision is not None and target.decision.status == "skipped")):
            raise OperationError("line_has_no_entity", f"Line {about} puts no entity on the graph, so nothing is there for the lesson to be about.")
        line = _propose(workspace, graph, schema, ctx, d, ln, [Part(part="lesson", to_line=about, text=inp.text.strip())], inp.reason)
        return Proposed(line=line, note=f"A lesson about line {about}.")
    return run


def propose_reference(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: ReferenceIn) -> Proposed:
        d, ln = _open_line(workspace, inp.number, inp.line_id, "incident_propose_reference")
        scope = Scope(ctx.client_id, ctx.scope)
        type = REFERENCE_TYPES.get(ln.kind)
        if type is None:
            line = _propose(workspace, graph, schema, ctx, d, ln, [], inp.reason)
            return Proposed(line=line, note=f"A referenced {ln.kind.lower()} puts nothing on the graph of its own.")
        lookalikes: list[Lookalike] = []
        with_step = next((l for l in d.lines if l.line_id != ln.line_id and not (l.decision is not None and l.decision.status == "skipped")
                          and any(p.part == "entity" and p.key and p.type == type and p.name.strip().lower() == ln.text.strip().lower() for p in _parts_of(l))), None)
        if inp.entity_id.strip():
            parts = [_existing(_active(graph, scope, inp.entity_id.strip(), type))]
            note = "The entity named by its id."
        elif with_step is not None:
            line = _propose(workspace, graph, schema, ctx, d, ln, [], inp.reason)
            return Proposed(line=line, note=f"Already proposed as a new {type} with the step on line {with_step.line_id}, so this line adds nothing.")
        else:
            found = _by_key(graph, scope, ln.ref_id, type)
            if found is not None:
                parts = [_existing(found)]
                note = f"On the graph by the id the replay carries, as {found.fields.get('name', '')}."
            else:
                name = inp.name.strip() or ln.text
                lookalikes = _lookalikes(graph, scope, name, type)
                kind = inp.kind.strip() or DEFAULT_KIND.get(type, "")
                parts = [Part(part="entity", type=type, kind=kind, name=name)]
                note = (f"Not on the graph by any id the replay carries; a new {type} is proposed. {len(lookalikes)} named like it are on the graph: "
                        "if one is this thing, propose again with its id." if lookalikes else
                        f"Not on the graph by any id the replay carries and nothing is named like it; a new {type} is proposed.")
        line = _propose(workspace, graph, schema, ctx, d, ln, parts, inp.reason)
        return Proposed(line=line, lookalikes=lookalikes, note=note)
    return run


def operations(workspace: ObjectStore, graph: GraphStore, schema: Schema) -> list[Operation]:
    common = (NamedError("bad_number", "Not a ServiceNow incident number."),
              NamedError("no_load", "No load has been started for the incident, or its replay is no longer the latest."),
              NamedError("already_loaded", "The replay is already loaded."),
              NamedError("no_such_line", "The draft has no such line."),
              NamedError("already_decided", "The line is already decided."),
              NamedError("wrong_kind", "The line is of another kind; the message names the tool for it."),
              NamedError("no_such_entity", "An entity named by its id is not active on the graph, or not of the type."),
              NamedError("line_has_no_entity", "A link's end is a line that puts no entity on the graph yet."))
    needs_name = (NamedError("needs_name", "A new node needs its name, or entity_id for one on the graph."),)

    def op(name: str, model, handler, errors=()) -> Operation:
        return Operation(name=name, version=1, group="Incidents", loading="deferred", description=description(name), input_model=model,
                         output_model=Proposed, kind="write", risk_tier="direct", audit_event="load_line_proposed", display_hint="load",
                         errors=common + errors, handler=handler)

    return [
        op("incident_propose_trigger", TriggerIn, propose_trigger(workspace, graph, schema), needs_name),
        op("incident_propose_signal", SignalIn, propose_signal(workspace, graph, schema), needs_name),
        op("incident_propose_action", ActionIn, propose_action(workspace, graph, schema)),
        op("incident_propose_result", ResultIn, propose_result(workspace, graph, schema)),
        op("incident_propose_lesson", LessonIn, propose_lesson(workspace, graph, schema)),
        op("incident_propose_reference", ReferenceIn, propose_reference(workspace, graph, schema), needs_name),
    ]
