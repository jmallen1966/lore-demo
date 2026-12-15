"""Review: matching entities across sources, as decisions people and the assistant make and the graph records
(architecture.md, sections 7 and 13). No load ever joins two sources' records; this is the only way they meet.

review_list_candidates: pairs of active entities of one type that the schema's match rules find equal (the name
compared folded), from different sources, not marked "not this", and not already proposed. Found by code; never
decided by it.

review_propose_match: a judgement on a pair, same, different or unsure, with a one-line reason. The assistant makes
these; the record says who judged and through which agent. Nothing merges.

review_get_matches: the proposals, by status, or those touching one entity.

review_approve_match and review_reject_match: a person, in the panel, decides a proposal, or matches or parts a
pair by hand with no proposal before. Approve merges the second entity into the first; reject marks both "not
this" so the pair is never asked again. Never offered to a model.

review_delete_match: a person splits one source's record out of a merged entity, the override. The two are then
"not this" to each other.

Proposals live in the lake's workspace under matches/<proposal id>.json until the operational store exists.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import SYSTEM_FIELDS, EntityRecord, GraphStore, Scope, fold_name
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, OutputBudget, PROPOSAL
from ..schema import Schema
from .typed import naming_types
from .trust import order, trust_table

JUDGEMENTS = ("same", "different", "unsure")


class Side(BaseModel):
    id: str
    name: str
    type: str
    kind: str
    sources: list[str]
    fields: dict[str, Any]          # the schema fields it carries, beyond kind and name


class Candidate(BaseModel):
    type: str
    rule: list[str]                 # the fields the schema rule compares
    a: Side
    b: Side
    proposal: Proposal | None = None    # the assistant's judgement, when it has given one; a person decides it


class CandidatesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(default="", description="One entity type of the schema; blank for every type with match rules.")
    limit: int = Field(default=50, ge=1, le=200, description="How many pairs to return; the total found is reported.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class CandidatesOut(BaseModel):
    type: str
    total: int                      # pairs found, of which up to `limit` are listed from `offset` on
    offset: int = 0
    candidates: list[Candidate]


class Proposal(BaseModel):
    proposal_id: str
    type: str
    a_id: str
    a_name: str
    a_sources: list[str]
    b_id: str
    b_name: str
    b_sources: list[str]
    rule: list[str]                 # the schema rule that pairs them, or [] when a person paired them by hand
    judgement: str                  # same, different or unsure
    reason: str
    judged_by: str                  # the user, and the agent that acted for them
    status: str                     # proposed, approved or rejected
    decided_by: str = ""
    decided_at: str = ""
    created: str


Candidate.model_rebuild()
CandidatesOut.model_rebuild()


class ProposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    a_id: str = Field(description="One entity's id.")
    b_id: str = Field(description="The other entity's id; the same type.")
    judgement: str = Field(description="same, different or unsure.")
    reason: str = Field(min_length=1, description="One line on why: the evidence in their names, fields and links.")


class GetMatchesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(default="proposed", description="proposed, approved, rejected, or blank for all.")
    entity_id: str = Field(default="", description="Only proposals touching this entity.")


class MatchesOut(BaseModel):
    status: str
    entity_id: str
    proposals: list[Proposal]


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(default="", description="The proposal to decide; blank to decide a pair by hand.")
    a_id: str = Field(default="", description="By hand: one entity's id.")
    b_id: str = Field(default="", description="By hand: the other entity's id.")
    reason: str = Field(default="", description="By hand: why.")


class SplitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(description="The merged entity.")
    source: str = Field(description="The source whose record comes out, as its source key names it.")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _later_than(stamp: str) -> str:
    now = _now()
    if now > stamp:
        return now
    return (datetime.strptime(stamp, "%Y%m%dT%H%M%SZ") + timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ")


def _sources(e: EntityRecord) -> list[str]:
    return list(dict.fromkeys(k.split(":")[0] for k in e.fields.get("source_keys", [])))


def _side(e: EntityRecord) -> Side:
    return Side(id=e.id, name=str(e.fields.get("name", "")), type=e.type, kind=str(e.fields.get("kind", "")),
                sources=_sources(e), fields={k: v for k, v in e.fields.items() if k not in SYSTEM_FIELDS + ("kind", "name")})


def _ids(workspace: ObjectStore) -> list[str]:
    return sorted(o.key[len("matches/"):-len(".json")] for o in workspace.list("matches/") if o.key.endswith(".json"))


def _all(workspace: ObjectStore) -> list[Proposal]:
    return [Proposal.model_validate_json(workspace.get(f"matches/{i}.json") or b"") for i in _ids(workspace)]


def _save(workspace: ObjectStore, p: Proposal) -> Proposal:
    workspace.put(f"matches/{p.proposal_id}.json", p.model_dump_json().encode())
    return p


def _open(workspace: ObjectStore, a_id: str, b_id: str) -> Proposal | None:
    """The proposal, proposed or approved, that pairs these two in either order."""
    for p in _all(workspace):
        if p.status != "rejected" and {p.a_id, p.b_id} == {a_id, b_id}:
            return p
    return None


def open_proposals(workspace: ObjectStore, entity_id: str) -> list[Proposal]:
    """The proposals touching the entity that no person has decided."""
    return [p for p in _all(workspace) if p.status == "proposed" and entity_id in (p.a_id, p.b_id)]


def decided_between(workspace: ObjectStore, a_id: str, b_id: str) -> Proposal | None:
    """The proposal a person decided on this pair, if the decision came through a proposal (a hand match in the panel
    leaves the not_this mark alone)."""
    return next((p for p in _all(workspace) if p.status in ("approved", "rejected") and {p.a_id, p.b_id} == {a_id, b_id}), None)


def open_proposals_among(workspace: ObjectStore, ids: list[str]) -> list[Proposal]:
    """The undecided proposals whose both entities are among the ids."""
    return [p for p in _all(workspace) if p.status == "proposed" and p.a_id in ids and p.b_id in ids]


def unjudged_pairs(workspace: ObjectStore, schema: Schema, entities: list[EntityRecord]) -> list[tuple[str, str, list[str]]]:
    """Pairs among the entities that a schema rule makes look alike, from different sources, with no proposal and
    no "not this" between them: what the assistant has not judged yet."""
    taken = {frozenset((p.a_id, p.b_id)) for p in _all(workspace) if p.status != "rejected"}
    out = []
    for i, a in enumerate(entities):
        for b in entities[i + 1:]:
            if (a.type != b.type or set(_sources(a)) & set(_sources(b)) or frozenset((a.id, b.id)) in taken
                    or b.id in a.fields.get("not_this", []) or a.id in b.fields.get("not_this", [])):
                continue
            rule = pair_rule(schema, a, b)
            if rule:
                out.append((min(a.id, b.id), max(a.id, b.id), rule))
    return sorted(out)


def pair_rule(schema: Schema, a: EntityRecord, b: EntityRecord) -> list[str]:
    """The first schema rule under which the two hold equal, non-empty values."""
    for rule in schema.entity_types[a.type].match:
        values = []
        for f in rule.fields:
            x, y = a.fields.get(f), b.fields.get(f)
            if f == "name":
                x, y = fold_name(x), fold_name(y)
            values.append(x not in (None, "") and x == y)
        if values and all(values):
            return list(rule.fields)
    return []


def _pair(graph: GraphStore, scope: Scope, a_id: str, b_id: str) -> tuple[EntityRecord, EntityRecord]:
    a, b = graph.get_entity(scope, a_id), graph.get_entity(scope, b_id)
    if a is None or b is None or a_id == b_id:
        raise OperationError("no_such_entity", "Both ids must name entities in the graph; search for them first.")
    if a.type != b.type:
        raise OperationError("different_types", f"{a.fields.get('name')} is {a.type} and {b.fields.get('name')} is "
                                                f"{b.type}; only entities of one type can be one thing.")
    return a, b


def find_candidates(graph: GraphStore, workspace: ObjectStore, schema: Schema, scope: Scope, only: str = "") -> list[Candidate]:
    """Every pair the match rules put together that nobody has judged: of one type when given, else of every type
    with rules. Shared with the quality list of duplicates."""
    taken = {frozenset((p.a_id, p.b_id)) for p in _all(workspace) if p.status == "approved"}
    proposed = {frozenset((p.a_id, p.b_id)): p for p in _all(workspace) if p.status == "proposed"}
    out, seen = [], set()
    for type, t in schema.entity_types.items():
        if only and type != only:
            continue
        for rule in t.match:
            groups = graph.duplicates(scope, type, rule.fields)
            entities = graph.get_entities(scope, [id for group in groups for id in group])
            for group in groups:
                for i, a_id in enumerate(group):
                    for b_id in group[i + 1:]:
                        pair = frozenset((a_id, b_id))
                        if pair in seen or pair in taken:
                            continue
                        a, b = entities[a_id], entities[b_id]
                        if (set(_sources(a)) & set(_sources(b)) or b_id in a.fields.get("not_this", [])
                                or a_id in b.fields.get("not_this", [])):
                            continue
                        seen.add(pair)
                        out.append(Candidate(type=type, rule=list(rule.fields), a=_side(a), b=_side(b),
                                             proposal=proposed.get(pair)))
    return out


def list_candidates(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: CandidatesIn) -> CandidatesOut:
        if inp.type and inp.type not in schema.entity_types:
            raise OperationError("no_such_type", f"{inp.type} is not an entity type; the types are "
                                                 f"{', '.join(schema.entity_types)}.")
        found = find_candidates(graph, workspace, schema, Scope(ctx.client_id, ctx.scope), inp.type)
        return CandidatesOut(type=inp.type, total=len(found), offset=inp.offset,
                             candidates=found[inp.offset:inp.offset + inp.limit])
    return run


def propose_match(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: ProposeIn) -> Proposal:
        if inp.judgement not in JUDGEMENTS:
            raise OperationError("invalid_input", f"The judgement is one of {', '.join(JUDGEMENTS)}.")
        scope = Scope(ctx.client_id, ctx.scope)
        a, b = _pair(graph, scope, inp.a_id, inp.b_id)
        have = _open(workspace, a.id, b.id)
        if have is not None:
            raise OperationError("already_proposed", f"Proposal {have.proposal_id} already pairs them and is "
                                                     f"{have.status}.")
        if b.id in a.fields.get("not_this", []):
            raise OperationError("not_this", "A person has said these two are not one thing.")
        rule = pair_rule(schema, a, b)
        if not rule:            # ruling of 2026-12-15: only a pair the schema puts together reaches the reviewer's queue
            raise OperationError("no_rule_pairs_them", "No match rule pairs these two: they are not a candidate, so the "
                                                       "answer is no, with nothing to record. A person may still match "
                                                       "a pair by hand in the panel.")
        who = ctx.user_id + (f" via {ctx.calling_agent}" if ctx.calling_agent else "")
        return _save(workspace, Proposal(
            proposal_id=_later_than(max(_ids(workspace), default="")), type=a.type, a_id=a.id,
            a_name=str(a.fields.get("name", "")), a_sources=_sources(a), b_id=b.id, b_name=str(b.fields.get("name", "")),
            b_sources=_sources(b), rule=rule, judgement=inp.judgement, reason=inp.reason,
            judged_by=who, status="proposed", created=_now()))
    return run


def get_matches(workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GetMatchesIn) -> MatchesOut:
        found = [p for p in _all(workspace) if (not inp.status or p.status == inp.status)
                 and (not inp.entity_id or inp.entity_id in (p.a_id, p.b_id))]
        return MatchesOut(status=inp.status, entity_id=inp.entity_id, proposals=found)
    return run


def _to_decide(graph: GraphStore, workspace: ObjectStore, schema: Schema, ctx: RequestContext, inp: DecideIn,
               judgement: str) -> Proposal:
    """The proposal a person is deciding: the one named, or one made now for a pair chosen by hand."""
    scope = Scope(ctx.client_id, ctx.scope)
    if inp.proposal_id:
        raw = workspace.get(f"matches/{inp.proposal_id}.json")
        if raw is None:
            raise OperationError("no_such_proposal", f"No proposal {inp.proposal_id}.")
        p = Proposal.model_validate_json(raw)
        if p.status != "proposed":
            raise OperationError("already_decided", f"Proposal {p.proposal_id} is {p.status}.")
        _pair(graph, scope, p.a_id, p.b_id)
        return p
    if not inp.a_id or not inp.b_id:
        raise OperationError("invalid_input", "Name a proposal, or both entities.")
    a, b = _pair(graph, scope, inp.a_id, inp.b_id)
    have = _open(workspace, a.id, b.id)
    if have is not None and have.status == "approved":
        raise OperationError("already_decided", f"Proposal {have.proposal_id} already joined them.")
    if have is not None:
        return have
    return _save(workspace, Proposal(
        proposal_id=_later_than(max(_ids(workspace), default="")), type=a.type, a_id=a.id,
        a_name=str(a.fields.get("name", "")), a_sources=_sources(a), b_id=b.id, b_name=str(b.fields.get("name", "")),
        b_sources=_sources(b), rule=pair_rule(schema, a, b), judgement=judgement,
        reason=inp.reason or f"decided by hand by {ctx.user_id}", judged_by=ctx.user_id, status="proposed",
        created=_now()))


def approve_match(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: DecideIn) -> Proposal:
        p = _to_decide(graph, workspace, schema, ctx, inp, "same")
        graph.merge(Scope(ctx.client_id, ctx.scope), p.a_id, p.b_id, order(trust_table(workspace), p.type))
        return _save(workspace, p.model_copy(update={"status": "approved", "decided_by": ctx.user_id,
                                                     "decided_at": _now()}))
    return run


def reject_match(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    def run(ctx: RequestContext, inp: DecideIn) -> Proposal:
        p = _to_decide(graph, workspace, schema, ctx, inp, "different")
        graph.mark_not_this(Scope(ctx.client_id, ctx.scope), p.a_id, p.b_id)
        return _save(workspace, p.model_copy(update={"status": "rejected", "decided_by": ctx.user_id,
                                                     "decided_at": _now()}))
    return run


def split_entity(graph: GraphStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: SplitIn) -> Proposal:
        scope = Scope(ctx.client_id, ctx.scope)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph.")
        sources = _sources(e)
        if inp.source not in sources or len(sources) < 2:
            raise OperationError("not_merged", f"{e.fields.get('name')} is loaded from {', '.join(sources)}; the "
                                               "source to split out must be one of several.")
        new_id = uuid.uuid4().hex
        graph.split(scope, e.id, inp.source, new_id)
        new = graph.get_entity(scope, new_id)
        return _save(workspace, Proposal(
            proposal_id=_later_than(max(_ids(workspace), default="")), type=e.type, a_id=e.id,
            a_name=str(e.fields.get("name", "")), a_sources=[s for s in sources if s != inp.source], b_id=new_id,
            b_name=str(new.fields.get("name", "")) if new else "", b_sources=[inp.source], rule=[], judgement="different",
            reason=f"split out by {ctx.user_id}", judged_by=ctx.user_id, status="rejected", decided_by=ctx.user_id,
            decided_at=_now(), created=_now()))
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> list[Operation]:
    pair_errors = (NamedError("no_such_entity", "An id names no entity in the graph."),
                   NamedError("different_types", "The two entities are of different types."))
    return [
        Operation(
            name="review_list_candidates",
        leads_to=('review_propose_match',),
            version=1,
            group="Match",
            loading="deferred",
            description=("Lists pairs of entities that may be one thing loaded from two sources: of one type, equal "
                         "under one of the schema's match rules (names compared ignoring case and punctuation), from "
                         "different sources, not yet decided by a person and not marked as not the same. Each side "
                         "comes with its name, sources and fields; a pair already judged carries the proposal waiting "
                         "on the person. Use when asked what is duplicated, which entities may be one thing, or to "
                         "match, reconcile or de-duplicate across sources; judge each pair without a proposal yourself "
                         "and propose the judgement, where you have the tool for it."),
            input_model=naming_types(CandidatesIn, schema),
            output_model=CandidatesOut,
            kind="read",
            risk_tier="direct",
            audit_event="match_candidates_listed",
            display_hint="candidates",
            errors=(NamedError("no_such_type", "The type is not in the schema."),),
            output_budget=OutputBudget(limit=200),
            handler=list_candidates(graph, workspace, schema),
        ),
        Operation(
            name="review_propose_match",
            version=1,
            group="Match",
            loading="deferred",   # core from the ruling of 2026-12-15 (nine of twelve judging turns never searched and
                                  # judged in words) until the same day's core rule: the work list and the candidates read
                                  # now lead to it by reference, so the criteria are in hand when a pair is in front
            description=("Records your judgement on whether two entities are one thing: same, different or unsure, "
                         "with a one-line reason. Judge from evidence, not from the look of the names: a shared id "
                         "from a common source, or one source's key appearing in the other's record, is strong; "
                         "matching owners, environments and links support it; a similar name alone is weak, and an "
                         "identical name with no shared id, owner or link is unsure, not same; the same name on two "
                         "types that model different things, a host and the service on it, a team and its product, is "
                         "different, not same; when the fields conflict, say unsure and name the conflict."
                         " "
                         + PROPOSAL
                         + " Nothing is merged until a person approves it. Only a pair one of the schema's match rules "
                         "puts together can be proposed; two entities no rule pairs are simply not one thing, and the "
                         "answer is no with nothing recorded. Refused when the pair is already proposed or a person has "
                         "said they are not the same."),
            input_model=ProposeIn,
            output_model=Proposal,
            kind="write",
            excluded_roles=frozenset({"editor"}),      # editors see the pairs; a reviewer judges them
            risk_tier="direct",
            audit_event="match_proposed",
            display_hint="",
            errors=pair_errors + (NamedError("already_proposed", "A proposal already pairs them."),
                                  NamedError("not_this", "A person has said these are not one thing."),
                                  NamedError("no_rule_pairs_them", "No match rule pairs the two; they are not a candidate."),
                                  NamedError("invalid_input", "The judgement is not same, different or unsure.")),
            handler=propose_match(graph, workspace, schema),
        ),
        Operation(
            name="review_get_matches",
            version=1,
            group="Match",
            loading="deferred",
            description=("The match proposals: those still proposed unless a status is named, or those touching one "
                         "entity. Each says who judged it, how and why, and who decided it. Use when asked for the "
                         "pending or proposed matches, what is waiting for review, or what was decided about an entity."),
            input_model=GetMatchesIn,
            output_model=MatchesOut,
            kind="read",
            risk_tier="direct",
            audit_event="matches_read",
            display_hint="matches",
            handler=get_matches(workspace),
        ),
        Operation(
            name="review_approve_match",
            version=1,
            group="Match decisions",
            loading="deferred",
            description=("A person approves a match proposal, or matches two entities by hand: the second joins "
                         "the first, with its source keys, fields and links. Writes the proposal in "
                         "workspace/matches/ and the graph."),
            input_model=DecideIn,
            output_model=Proposal,
            kind="write",
            risk_tier="direct",
            audit_event="match_approved",
            display_hint="matches",
            exposure="panel",
            errors=pair_errors + (NamedError("no_such_proposal", "No proposal has that id."),
                                  NamedError("already_decided", "The proposal was decided already.")),
            handler=approve_match(graph, workspace, schema),
        ),
        Operation(
            name="review_reject_match",
            version=1,
            group="Match decisions",
            loading="deferred",
            description=("A person rejects a match proposal, or parts two entities by hand: each is marked as not "
                         "the other, so the pair is never proposed again. Writes the proposal in "
                         "workspace/matches/ and the marks in the graph."),
            input_model=DecideIn,
            output_model=Proposal,
            kind="write",
            risk_tier="direct",
            audit_event="match_rejected",
            display_hint="matches",
            exposure="panel",
            errors=pair_errors + (NamedError("no_such_proposal", "No proposal has that id."),
                                  NamedError("already_decided", "The proposal was decided already.")),
            handler=reject_match(graph, workspace, schema),
        ),
        Operation(
            name="review_delete_match",
            version=1,
            group="Match decisions",
            loading="deferred",
            description=("A person splits one source's record out of a merged entity into an entity of its own, "
                         "with the fields and links that source gave; the two are then not the same. Writes the "
                         "graph and a rejected proposal in workspace/matches/."),
            input_model=SplitIn,
            output_model=Proposal,
            kind="write",
            risk_tier="direct",
            audit_event="match_split",
            display_hint="matches",
            exposure="panel",
            errors=(NamedError("no_such_entity", "The id names no entity."),
                    NamedError("not_merged", "The source is not one of several on the entity.")),
            handler=split_entity(graph, workspace),
        ),
    ]
