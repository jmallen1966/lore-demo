"""The load of an approved replay onto the graph, line by line with an expert (owner's ask of 2026-12-18): a replay is
read as it is written, and each thing in it, the trigger it is a replay of, every timeline row, every Still open item
and every Referenced name, is one line of a load draft. A model proposes what a line becomes on the graph, in parts:
an entity, new or one already there; a link between two lines' entities; a lesson about one. The person accepts the
proposal, changes it or skips the line, and the draft keeps both the proposal and the decision. The core checks
every part against the schema and the graph before it is stored, and nothing lands on the graph until the draft is
approved, in a later slice, as the mapping's approval loads. The draft is a proposal in the workspace, under
loads/<number>/<replay id>.json, one per replay; creating it again before approval starts it afresh.
"""
from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.stamps import now
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation
from ..schema import Schema
from .descriptions import description
from . import incidents
from .replays import NumberIn, Replay, _latest

LOADS = "loads/"
PARTS = ("entity", "link", "lesson")
DECISIONS = ("accepted", "changed", "skipped")
KNOWLEDGE_ABOUT = ("Trigger", "Action")


class Part(BaseModel):
    """One thing a line puts on the graph."""
    model_config = ConfigDict(extra="forbid")
    part: str = Field(description="entity, link or lesson.")
    type: str = Field(default="", description="For an entity, its schema type: Trigger, Signal, Action, Role, Service, Contact, Rule.")
    kind: str = Field(default="", description="For an entity whose type has kinds, the kind.")
    name: str = Field(default="", description="For a new entity, its name as it goes on the graph.")
    entity_id: str = Field(default="", description="For an entity already on the graph, its id; the name is then its own.")
    fields: dict[str, str] = Field(default_factory=dict, description="For a new entity, other schema fields with their values.")
    relationship: str = Field(default="", description="For a link, the relationship type: STARTS, NEXT, BY, FIRES.")
    from_line: str = Field(default="", description="For a link, the line whose entity the link goes from.")
    to_line: str = Field(default="", description="For a link or a lesson, the line whose entity it goes to or is about.")
    when: str = Field(default="", description="For a NEXT link, the condition for taking this path; blank when it is the only one.")
    confirms: str = Field(default="", description="For a NEXT link, what shows the action before it worked.")
    text: str = Field(default="", description="For a lesson, the sentence people know and nobody wrote down.")


class Proposal(BaseModel):
    parts: list[Part]
    reason: str
    proposed_by: str
    proposed_at: str


class Decision(BaseModel):
    status: str                 # accepted, changed or skipped
    parts: list[Part]           # what the line puts on the graph, after the decision; empty when skipped
    decided_by: str
    decided_at: str


class Line(BaseModel):
    line_id: str                # trigger, step:<n>, open:<i>, ref:<i>
    source: str                 # trigger, step, open or referenced
    text: str                   # the replay's own words for it
    step: str = ""              # a timeline row's step number
    time: str = ""
    kind: str = ""              # a timeline row's kind; a referenced name's type
    ref_id: str = ""            # a referenced name's ids, as the replay gives them
    steps: str = ""             # a referenced name's steps
    proposal: Proposal | None = None
    decision: Decision | None = None


class LoadDraft(BaseModel):
    load_id: str
    number: str
    replay_id: str
    status: str                 # drafting, then approved in a later slice
    created: str
    created_by: str
    lines: list[Line]
    decided: int
    proposed: int


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str = Field(description="The incident number, INC followed by seven digits.")
    line_id: str = Field(description="The line, as the draft names it: trigger, step:<step number>, open:<n> or ref:<n>.")


class ProposePartIn(LineIn):
    """One part of a line's proposal, flat, since a model fills it; parts add up on the line, and none starts it over."""
    part: str = Field(description="entity, link or lesson; or none, which says the line puts nothing on the graph and clears any parts proposed before.")
    type: str = Field(default="", description="For an entity, its schema type, one of Service, Contact, Role, Rule, Agreement, "
                      "LineOfBusiness, Signal, Action, Trigger, Knowledge, spelled exactly so.")
    kind: str = Field(default="", description="For an entity of a type that has kinds (Service, Contact, Rule, Signal, Knowledge), the kind as the "
                      "schema spells it; blank for the others.")
    name: str = Field(default="", description="For a new entity, its name as it goes on the graph.")
    entity_id: str = Field(default="", description="For an entity already on the graph, its id; the core fills name and kind from the graph, so leave them blank.")
    fields: str = Field(default="", description="For a new entity, other schema fields, one per line as field: value.")
    relationship: str = Field(default="", description="For a link, a relationship type the schema has, as it spells it; in a procedure STARTS, NEXT, BY or FIRES.")
    from_line: str = Field(default="", description="For a link, the line whose entity the link goes from; this line when blank.")
    to_line: str = Field(default="", description="For a link or a lesson, the line whose entity it goes to or is about; for a lesson, this line when blank.")
    when: str = Field(default="", description="For a NEXT link, the condition for taking this path; blank when it is the only one.")
    confirms: str = Field(default="", description="For a NEXT link, what shows that the action before it worked.")
    text: str = Field(default="", description="For a lesson, the sentence people know and nobody wrote down.")
    reason: str = Field(min_length=1, description="Why the line becomes this, in a line, for the person deciding it.")


def _fields(text: str) -> dict[str, str]:
    out = {}
    for ln in text.splitlines():
        if ln.strip():
            if ":" not in ln:
                raise OperationError("invalid_input", f"A field is written field: value, not {ln.strip()!r}.")
            k, v = ln.split(":", 1)
            out[k.strip()] = v.strip()
    return out


class DecideIn(LineIn):
    decision: str = Field(description="accepted takes the proposal as it is; changed takes the parts given here; skipped puts nothing on the graph.")
    parts: list[Part] = Field(default_factory=list, description="For changed, the parts the person wants instead.")


def lines_of(r: Replay) -> list[Line]:
    """The replay as lines, in reading order: the trigger first, then the timeline, Still open, Referenced."""
    out = [Line(line_id="trigger", source="trigger", text=r.title)]
    for s in r.timeline:
        out.append(Line(line_id=f"step:{s.step}", source="step", text=s.what, step=s.step, time=s.time, kind=s.kind))
    for i, item in enumerate(r.still_open):
        out.append(Line(line_id=f"open:{i}", source="open", text=item))
    for i, ref in enumerate(r.referenced):
        out.append(Line(line_id=f"ref:{i}", source="referenced", text=ref.name, kind=ref.type, ref_id=ref.id, steps=ref.steps))
    return out


def _key(number: str, replay_id: str) -> str:
    return f"{LOADS}{number}/{replay_id}.json"


def _load(workspace: ObjectStore, number: str) -> LoadDraft | None:
    keys = sorted(i.key for i in workspace.list(f"{LOADS}{number}/") if i.key.endswith(".json"))
    if not keys:
        return None
    raw = workspace.get(keys[-1])
    return LoadDraft.model_validate_json(raw) if raw else None


def _counted(d: LoadDraft) -> LoadDraft:
    return d.model_copy(update={"decided": sum(1 for ln in d.lines if ln.decision), "proposed": sum(1 for ln in d.lines if ln.proposal)})


def _save(workspace: ObjectStore, d: LoadDraft) -> LoadDraft:
    d = _counted(d)
    workspace.put(_key(d.number, d.replay_id), json.dumps(d.model_dump()).encode())
    return d


def _line(d: LoadDraft, line_id: str) -> Line:
    for ln in d.lines:
        if ln.line_id == line_id:
            return ln
    raise OperationError("no_such_line", f"The draft has no line {line_id}.")


def _entity_of(d: LoadDraft, line_id: str) -> Part:
    """The entity a line puts on the graph: its decision's, else its proposal's. A link or a lesson that points at a
    line with no entity yet cannot be checked, and is refused until that line has one."""
    ln = _line(d, line_id)
    parts = ln.decision.parts if ln.decision else ln.proposal.parts if ln.proposal else []
    for p in parts:
        if p.part == "entity":
            return p
    raise OperationError("line_has_no_entity", f"Line {line_id} puts no entity on the graph yet.")


def check_parts(graph: GraphStore, schema: Schema, scope: Scope, d: LoadDraft, line_id: str, parts: list[Part]) -> list[Part]:
    """Every part against the schema and the graph: a type, kind and relationship the schema has; an existing entity
    that is on the graph, active and of the type; a link whose ends the schema lets connect; a lesson about a trigger
    or an action. Returns the parts with an existing entity's name and kind filled from the graph."""
    out = []
    for p in parts:
        if p.part not in PARTS:
            raise OperationError("invalid_input", f"A part is one of {', '.join(PARTS)}, not {p.part!r}.")
        if p.part == "entity":
            t = schema.entity_types.get(p.type)
            if t is None:
                raise OperationError("invalid_input", f"{p.type!r} is not a type in the schema.")
            if p.entity_id:
                e = graph.get_entity(scope, p.entity_id)
                if e is None or e.fields.get("status", "active") != "active":
                    raise OperationError("no_such_entity", f"No active entity {p.entity_id} is on the graph.")
                if e.type != p.type:
                    raise OperationError("invalid_input", f"{p.entity_id} is a {e.type}, not a {p.type}.")
                p = p.model_copy(update={"name": str(e.fields.get("name", "")), "kind": str(e.fields.get("kind", "") or "")})
            else:
                if not p.name.strip():
                    raise OperationError("invalid_input", "A new entity needs a name.")
                values = t.kind_values()
                if values and p.kind not in values:
                    raise OperationError("invalid_input", f"A {p.type} is one of {', '.join(values)}, not {p.kind!r}.")
                unknown = [f for f in p.fields if f not in t.field_names(p.kind or None)]
                if unknown:
                    raise OperationError("invalid_input", f"{p.type} has no field {', '.join(unknown)}.")
        elif p.part == "link":
            r = schema.relationship_types.get(p.relationship)
            if r is None:
                raise OperationError("invalid_input", f"{p.relationship!r} is not a relationship in the schema.")
            a, b = _entity_of(d, p.from_line or line_id), _entity_of(d, p.to_line)
            if not any(c.from_type == a.type and c.to == b.type and c.from_kind in (None, a.kind or None)
                       and c.to_kind in (None, b.kind or None) for c in r.connects):
                raise OperationError("invalid_input", f"{p.relationship} does not connect a {a.type} to a {b.type}.")
            if (p.when or p.confirms) and not r.properties:
                raise OperationError("invalid_input", f"{p.relationship} carries no when or confirms.")
        else:
            if not p.text.strip():
                raise OperationError("invalid_input", "A lesson needs its sentence.")
            about = _entity_of(d, p.to_line or line_id)
            if about.type not in KNOWLEDGE_ABOUT:
                raise OperationError("invalid_input", f"A lesson is about a trigger or an action, not a {about.type}.")
        out.append(p)
    return out


def _check_number(number: str) -> None:
    if not incidents.TICKET_ID.match(number):
        raise OperationError("bad_number", f"{number} is not a ServiceNow incident number; they look like INC0010005.")


def create_load(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: NumberIn) -> LoadDraft:
        _check_number(inp.number)
        r = _latest(workspace, inp.number)
        if r is None or r.status != "approved":
            raise OperationError("no_approved_replay", f"{inp.number} has no approved replay to load.")
        have = _load(workspace, inp.number)
        if have is not None and have.status == "approved":
            raise OperationError("already_loaded", f"The replay of {inp.number} is already loaded.")
        stamp = now()
        return _save(workspace, LoadDraft(load_id=stamp, number=inp.number, replay_id=r.replay_id, status="drafting",
                                          created=stamp, created_by=ctx.user_id, lines=lines_of(r), decided=0, proposed=0))
    return run


def get_load(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: NumberIn) -> LoadDraft:
        _check_number(inp.number)
        d = _load(workspace, inp.number)
        if d is None:
            raise OperationError("no_load", f"No load has been started for {inp.number}.")
        return d
    return run


def _open_draft(workspace: ObjectStore, number: str) -> LoadDraft:
    _check_number(number)
    d = _load(workspace, number)
    if d is None:
        raise OperationError("no_load", f"No load has been started for {number}.")
    if d.status != "drafting":
        raise OperationError("already_loaded", f"The replay of {number} is already loaded.")
    return d


def propose_part(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: ProposePartIn) -> Line:
        d = _open_draft(workspace, inp.number)
        ln = _line(d, inp.line_id)
        if ln.decision is not None:
            raise OperationError("already_decided", f"Line {inp.line_id} is {ln.decision.status}.")
        have = ln.proposal.parts if ln.proposal and inp.part != "none" else []
        if inp.part != "none":
            part = Part(part=inp.part, type=inp.type, kind=inp.kind, name=inp.name, entity_id=inp.entity_id, fields=_fields(inp.fields),
                        relationship=inp.relationship, from_line=inp.from_line, to_line=inp.to_line, when=inp.when,
                        confirms=inp.confirms, text=inp.text)
            have = have + check_parts(graph, schema, Scope(ctx.client_id, ctx.scope), d, inp.line_id, [part])
        ln.proposal = Proposal(parts=have, reason=inp.reason, proposed_by=ctx.user_id, proposed_at=now())
        _save(workspace, d)
        return ln
    return run


def decide_line(workspace: ObjectStore, graph: GraphStore, schema: Schema):
    def run(ctx: RequestContext, inp: DecideIn) -> Line:
        if inp.decision not in DECISIONS:
            raise OperationError("invalid_input", f"A decision is one of {', '.join(DECISIONS)}, not {inp.decision!r}.")
        d = _open_draft(workspace, inp.number)
        ln = _line(d, inp.line_id)
        if inp.decision == "accepted":
            if ln.proposal is None:
                raise OperationError("nothing_proposed", f"Line {inp.line_id} has no proposal to accept.")
            parts = ln.proposal.parts
        elif inp.decision == "changed":
            parts = check_parts(graph, schema, Scope(ctx.client_id, ctx.scope), d, inp.line_id, inp.parts)
        else:
            parts = []
        ln.decision = Decision(status=inp.decision, parts=parts, decided_by=ctx.user_id, decided_at=now())
        _save(workspace, d)
        return ln
    return run


def operations(workspace: ObjectStore, graph: GraphStore, schema: Schema) -> list[Operation]:
    number_errors = (NamedError("bad_number", "Not a ServiceNow incident number."),)
    line_errors = (NamedError("no_load", "No load has been started for the incident."),
                   NamedError("already_loaded", "The replay is already loaded."),
                   NamedError("no_such_line", "The draft has no such line."),
                   NamedError("line_has_no_entity", "A link or lesson points at a line that puts no entity on the graph yet."),
                   NamedError("no_such_entity", "An existing entity named is not active on the graph."))
    return [
        Operation(
            name="incident_create_load",
            version=1,
            group="Incidents",
            loading="deferred",
            description="A reviewer starts loading the incident's approved replay onto the graph, in the panel: the draft's lines, undecided.",
            input_model=NumberIn,
            output_model=LoadDraft,
            kind="write",
            risk_tier="direct",
            audit_event="load_created",
            display_hint="load",
            exposure="panel",
            errors=number_errors + (NamedError("no_approved_replay", "The incident has no approved replay."),
                                    NamedError("already_loaded", "The replay is already loaded.")),
            handler=create_load(workspace),
        ),
        Operation(
            name="incident_get_load",
            version=1,
            group="Incidents",
            loading="deferred",
            description=description("incident_get_load"),
            input_model=NumberIn,
            output_model=LoadDraft,
            kind="read",
            risk_tier="direct",
            audit_event="load_read",
            display_hint="load",
            errors=number_errors + (NamedError("no_load", "No load has been started for the incident."),),
            handler=get_load(workspace),
        ),
        Operation(
            name="incident_propose_load_part",
            version=1,
            group="Incidents",
            loading="deferred",
            description=description("incident_propose_load_part"),
            input_model=ProposePartIn,
            output_model=Line,
            kind="write",
            risk_tier="direct",
            audit_event="load_line_proposed",
            display_hint="load",
            errors=number_errors + line_errors + (NamedError("already_decided", "The line is already decided."),),
            handler=propose_part(workspace, graph, schema),
        ),
        Operation(
            name="incident_update_load_line",
            version=1,
            group="Incidents",
            loading="deferred",
            description="A reviewer decides a line of the load in the panel: accepts the proposal, changes it, or skips the line.",
            input_model=DecideIn,
            output_model=Line,
            kind="write",
            risk_tier="direct",
            audit_event="load_line_decided",
            display_hint="load",
            exposure="panel",
            errors=number_errors + line_errors + (NamedError("nothing_proposed", "The line has no proposal to accept."),),
            handler=decide_line(workspace, graph, schema),
        ),
    ]
