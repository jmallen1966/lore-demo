"""The load of an approved replay onto the graph, line by line with an expert (owner's ask of 2026-12-18): a replay is
read as it is written, and each thing in it, the trigger it is a replay of, every timeline row, every Still open item
and every Referenced name, is one line of a load draft. A model proposes what a line becomes on the graph, in parts:
an entity, new or one already there; a link between two lines' entities; a lesson about one. The person accepts the
proposal, changes it or skips the line, and the draft keeps both the proposal and the decision. The core checks
every part against the schema and the graph before it is stored, and nothing lands on the graph until the draft is
approved, as the mapping's approval loads. The draft is a proposal in the workspace, under
loads/<number>/<replay id>.json, one per replay; creating it again before approval starts it afresh.
"""
from __future__ import annotations

import json
import uuid

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.stamps import now
from ..ports.graph import GraphStore, Scope
from ..ports.objectstore import ObjectStore
from ..ports.vector import Embedder, VectorStore
from ..registry import NamedError, Operation
from ..schema import Schema
from .descriptions import description
from .embedding import index_entities
from .trust import HUMAN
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
    key: str = Field(default="", description="For an entity, a key that makes it an extra node on the line, an end a link needs that no line stands for; the line's own entity has none.")
    fields: dict[str, str] = Field(default_factory=dict, description="For a new entity, other schema fields with their values.")
    relationship: str = Field(default="", description="For a link, the relationship type: STARTS, NEXT, BY, FIRES.")
    from_line: str = Field(default="", description="For a link, the end it goes from: a line id, a key on this line, or an entity id on the graph.")
    to_line: str = Field(default="", description="For a link or a lesson, the end it goes to or is about: a line id, a key on this line, or an entity id on the graph.")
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
    status: str                 # drafting, then approved
    created: str
    created_by: str
    lines: list[Line]
    decided: int
    proposed: int
    decided_by: str = ""        # who approved the load, and when
    decided_at: str = ""
    written: dict[str, int] = {}    # what the approval put on the graph: entities, kept, links, lessons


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
    key: str = Field(default="", description="For an entity the line needs besides its own, a short key of your choice, a word naming the entity, that a link on this line "
                     "then names as its end; blank for the line's own entity. Use it when a link's end is on no line of the draft and the search finds it nowhere "
                     "on the graph.")
    fields: str = Field(default="", description="For a new entity, other schema fields, one per line as field: value.")
    relationship: str = Field(default="", description="For a link, a relationship type the schema has, as it spells it; in a procedure STARTS, NEXT, BY or FIRES, and "
                              "ACTS_ON or LIMITS for the service a step acted on or the rule that held it.")
    from_line: str = Field(default="", description="For a link, the end it goes from: a line id of this draft, a key proposed on this line, or the id of an entity "
                           "on the graph; this line's own entity when blank.")
    to_line: str = Field(default="", description="For a link or a lesson, the end it goes to or is about: a line id of this draft, a key proposed on this line, "
                         "or the id of an entity on the graph; for a lesson, this line's own entity when blank.")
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


def _own(parts: list[Part]) -> Part | None:
    """A line's own entity: the first entity part without a key."""
    return next((p for p in parts if p.part == "entity" and not p.key), None)


def _is_line(d: LoadDraft, ref: str) -> bool:
    return any(ln.line_id == ref for ln in d.lines)


def _end(graph: GraphStore, scope: Scope, d: LoadDraft, line_id: str, here: list[Part], ref: str) -> Part:
    """What an end of a link or lesson is, as a part with type and kind: a line of the draft (its decision's own entity,
    else its proposal's), a keyed extra node proposed on this line, or an entity active on the graph. A line with no
    entity yet cannot be an end, and is refused until it has one."""
    if _is_line(d, ref):
        ln = _line(d, ref)
        parts = ln.decision.parts if ln.decision else ln.proposal.parts if ln.proposal else []
        own = _own(here if ref == line_id else parts) or (_own(parts) if ref == line_id else None)
        if own is None:
            raise OperationError("line_has_no_entity", f"Line {ref} puts no entity on the graph yet.")
        return own
    keyed = next((p for p in here if p.part == "entity" and p.key == ref), None)
    if keyed is not None:
        return keyed
    e = graph.get_entity(scope, ref)
    if e is None or e.fields.get("status", "active") != "active":
        raise OperationError("no_such_entity", f"{ref} is not a line of this draft, a key on line {line_id}, or an active entity on the graph.")
    return Part(part="entity", type=e.type, kind=str(e.fields.get("kind", "") or ""), name=str(e.fields.get("name", "")), entity_id=e.id)


def check_parts(graph: GraphStore, schema: Schema, scope: Scope, d: LoadDraft, line_id: str, parts: list[Part],
                have: list[Part] | None = None) -> list[Part]:
    """Every part against the schema and the graph: a type, kind and relationship the schema has; an existing entity
    that is on the graph, active and of the type; a link whose ends (a line, a key on this line, or an entity on the
    graph) the schema lets connect; a lesson about a trigger or an action. `have` is what the line already carries,
    so a key proposed earlier resolves. Returns the parts with an existing entity's name and kind filled from the graph."""
    out = []
    for p in parts:
        here = list(have or []) + out + [p]
        if p.part not in PARTS:
            raise OperationError("invalid_input", f"A part is one of {', '.join(PARTS)}, not {p.part!r}.")
        if p.key and (p.part != "entity" or _is_line(d, p.key)):
            raise OperationError("invalid_input", "A key names an extra entity on the line, and is not a line id.")
        if p.key and sum(1 for q in here if q.part == "entity" and q.key == p.key) > 1:
            raise OperationError("invalid_input", f"Line {line_id} already has an entity with the key {p.key}.")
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
            if not p.to_line:
                raise OperationError("invalid_input", "A link needs to_line, the end it goes to.")
            a, b = _end(graph, scope, d, line_id, here, p.from_line or line_id), _end(graph, scope, d, line_id, here, p.to_line)
            if not any(c.from_type == a.type and c.to == b.type and c.from_kind in (None, a.kind or None)
                       and c.to_kind in (None, b.kind or None) for c in r.connects):
                raise OperationError("invalid_input", f"{p.relationship} does not connect a {a.type} to a {b.type}.")
            if (p.when or p.confirms) and not r.properties:
                raise OperationError("invalid_input", f"{p.relationship} carries no when or confirms.")
        else:
            if not p.text.strip():
                raise OperationError("invalid_input", "A lesson needs its sentence.")
            about = _end(graph, scope, d, line_id, here, p.to_line or line_id)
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
            part = Part(part=inp.part, type=inp.type, kind=inp.kind, name=inp.name, entity_id=inp.entity_id, key=inp.key,
                        fields=_fields(inp.fields), relationship=inp.relationship, from_line=inp.from_line, to_line=inp.to_line,
                        when=inp.when, confirms=inp.confirms, text=inp.text)
            have = have + check_parts(graph, schema, Scope(ctx.client_id, ctx.scope), d, inp.line_id, [part], have)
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


def approve_load(workspace: ObjectStore, graph: GraphStore, schema: Schema, vectors: VectorStore | None = None,
                 embedder: Embedder | None = None):
    """The person's approval of the whole load, which makes the writes every decided line names, in draft order:
    first the entities (a new node under the source human with the line as its key, so approving the same line
    again updates it; an existing one looked up and kept), then the links between the lines' entities and the
    lessons, each lesson a sentence added to the one Knowledge node of kind lesson about its trigger or action,
    made with its ABOUT link when there is none. Every line must be decided first, since an undecided line may be
    the end of a link; a skipped line puts nothing on the graph, and a link to it is refused."""
    def run(ctx: RequestContext, inp: NumberIn) -> LoadDraft:
        d = _open_draft(workspace, inp.number)
        undecided = [ln.line_id for ln in d.lines if ln.decision is None]
        if undecided:
            raise OperationError("lines_undecided", f"{len(undecided)} lines are not decided yet, {undecided[0]} first.")
        scope, run_id = Scope(ctx.client_id, ctx.scope), now()
        parts = [(ln, p) for ln in d.lines for p in (ln.decision.parts if ln.decision else [])]
        # every check before any write, so a refused approval leaves the graph as it was: an end is a line with an
        # entity, a key on its own line, or an entity still active on the graph
        with_entity = {ln.line_id for ln, p in parts if p.part == "entity" and not p.key}
        keys = {(ln.line_id, p.key) for ln, p in parts if p.part == "entity" and p.key}
        for ln, p in parts:
            if p.part == "entity" and p.entity_id:
                e = graph.get_entity(scope, p.entity_id)
                if e is None or e.fields.get("status", "active") != "active":
                    raise OperationError("no_such_entity", f"Line {ln.line_id} names {p.entity_id}, which is no longer active on the graph.")
            ends = ((p.from_line or ln.line_id, p.to_line) if p.part == "link" else (p.to_line or ln.line_id,) if p.part == "lesson" else ())
            for ref in ends:
                if ref in with_entity or (ln.line_id, ref) in keys:
                    continue
                if any(l.line_id == ref for l in d.lines):
                    raise OperationError("line_has_no_entity", f"A {p.part} on line {ln.line_id} points at line {ref}, which puts no entity on the graph.")
                e = graph.get_entity(scope, ref)
                if e is None or e.fields.get("status", "active") != "active":
                    raise OperationError("no_such_entity", f"A {p.part} on line {ln.line_id} points at {ref}, which is not on the graph.")
        ids: dict[tuple[str, str], str] = {}        # (line, key) -> entity id; the line's own entity under key ""
        new: list[str] = []
        written = {"entities": 0, "kept": 0, "links": 0, "lessons": 0, "replays": 0}
        for ln, p in parts:
            if p.part != "entity" or (ln.line_id, p.key) in ids:
                continue
            if p.entity_id:
                ids[(ln.line_id, p.key)] = p.entity_id
                written["kept"] += 1
            else:
                key = f"replay/{d.number}/{ln.line_id}" + (f"/{p.key}" if p.key else "")
                eid = graph.find_by_source_key(scope, HUMAN, key) or uuid.uuid4().hex
                fields = {"name": p.name, **({"kind": p.kind} if p.kind else {}), **p.fields}
                graph.upsert_entity(scope, eid, p.type, fields, HUMAN, key, run_id)
                ids[(ln.line_id, p.key)] = eid
                new.append(eid)
                written["entities"] += 1

        def end(line_id: str, ref: str) -> str:
            """The entity id an end names: its own line or another line's entity, a key on its line, or the graph id itself."""
            if (ref, "") in ids:
                return ids[(ref, "")]
            if (line_id, ref) in ids:
                return ids[(line_id, ref)]
            return ref

        for ln in d.lines:
            for p in ln.decision.parts if ln.decision else []:
                if p.part == "link":
                    a, b = end(ln.line_id, p.from_line or ln.line_id), end(ln.line_id, p.to_line)
                    props = {k: v for k, v in (("when", p.when), ("confirms", p.confirms)) if v}
                    graph.link(scope, p.relationship, a, b, props, run_id, source=HUMAN)
                    written["links"] += 1
                elif p.part == "lesson":
                    about = end(ln.line_id, p.to_line or ln.line_id)
                    have = graph.find_by_fields(scope, "Knowledge", {"about": about, "kind": "lesson"})
                    node = graph.get_entity(scope, have[0]) if have else None
                    lessons = list(node.fields.get("lessons") or []) if node else []
                    if p.text not in lessons:
                        lessons.append(p.text)
                    kid = node.id if node else uuid.uuid4().hex
                    key = f"replay/{d.number}/{ln.line_id}/lesson"
                    graph.upsert_entity(scope, kid, "Knowledge", {"about": about, "kind": "lesson", "lessons": lessons}, HUMAN, key, run_id)
                    if node is None:
                        graph.link(scope, "ABOUT", kid, about, {}, run_id, source=HUMAN)
                    written["lessons"] += 1
        # the replay itself hangs off each trigger as Knowledge of kind link (2026-12-18): a fact, so the code writes it
        for ln, p in parts:
            if p.part == "entity" and not p.key and p.type == "Trigger" and (ln.line_id, "") in ids:
                tid = ids[(ln.line_id, "")]
                have = graph.find_by_fields(scope, "Knowledge", {"about": tid, "kind": "link"})
                node = graph.get_entity(scope, have[0]) if have else None
                replays = list(node.fields.get("replays") or []) if node else []
                if d.number not in replays:
                    replays.append(d.number)
                kid = node.id if node else uuid.uuid4().hex
                graph.upsert_entity(scope, kid, "Knowledge", {"about": tid, "kind": "link", "replays": replays}, HUMAN, f"replay/{d.number}/{ln.line_id}/link", run_id)
                if node is None:
                    graph.link(scope, "ABOUT", kid, tid, {}, run_id, source=HUMAN)
                written["replays"] = written.get("replays", 0) + 1
        if vectors is not None and embedder is not None and new:
            index_entities(vectors, embedder, schema, scope, list(graph.get_entities(scope, new).values()))
        return _save(workspace, d.model_copy(update={"status": "approved", "decided_by": ctx.user_id, "decided_at": now(), "written": written}))
    return run


def operations(workspace: ObjectStore, graph: GraphStore, schema: Schema, vectors: VectorStore | None = None,
               embedder: Embedder | None = None) -> list[Operation]:
    number_errors = (NamedError("bad_number", "Not a ServiceNow incident number."),)
    line_errors = (NamedError("no_load", "No load has been started for the incident."),
                   NamedError("already_loaded", "The replay is already loaded."),
                   NamedError("no_such_line", "The draft has no such line."),
                   NamedError("line_has_no_entity", "A link or lesson points at a line that puts no entity on the graph yet."),
                   NamedError("no_such_entity", "An entity named, or an end of a link, is not active on the graph."))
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
        Operation(
            name="incident_approve_load",
            version=1,
            group="Incidents",
            loading="deferred",
            description="A reviewer approves the load in the panel, once every line is decided: the entities, links and lessons the lines name are written to the graph.",
            input_model=NumberIn,
            output_model=LoadDraft,
            kind="write",
            risk_tier="direct",
            audit_event="load_approved",
            display_hint="load",
            exposure="panel",
            errors=number_errors + (NamedError("no_load", "No load has been started for the incident."),
                                    NamedError("already_loaded", "The replay is already loaded."),
                                    NamedError("lines_undecided", "A line is not decided yet."),
                                    NamedError("line_has_no_entity", "A link or lesson points at a line that puts no entity on the graph."),
                                    NamedError("no_such_entity", "An existing entity a line names is no longer active.")),
            handler=approve_load(workspace, graph, schema, vectors, embedder),
        ),
    ]
