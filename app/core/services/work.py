"""What waits on a person: one list across kinds, computed from where each thing already lives.

A merge to decide is an open match proposal (workspace/matches/). Rows a load keeps rejecting are the newest run's
rejects by reason. Where two sources give an entity different values for a field, the trust order's pick stands and
nothing asks: the entity read carries the other sources' values (conflicts, from the newest load of each dataset
under workspace/loads/) so the card can show them on the row with a pick. Nothing is copied into a queue: the list is recomputed on every read, and
the only state of its own is the dismissals, workspace/work/dismissed.json, keyed by item id. An item's id is made
from its kind, its subject and its cause, so a conflict whose values change comes back after a dismissal.

A person's confirmation, review_approve_entity, says an entity is right as it stands, under their name and the
time, with what they saw; a later change lapses it, and the entity comes back to the list to be confirmed again.
Critical services nobody has confirmed are on the list too.

A conflict is settled by a person's correction, review_update_field: the value is recorded under the source
"human", which heads every type's trust order (trust.order), so it stands through later loads until the person
changes it. Deciding, dismissing and correcting are a person's acts in the panel; the assistant lists.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import SYSTEM_FIELDS, EntityRecord, GraphStore, Scope, all_entities
from ..ports.objectstore import ObjectStore
from ..registry import PROPOSAL, NamedError, Operation, OutputBudget
from ..schema import Schema
from ..dispatcher.pending import mine as pending_mine
from .review import _all as all_proposals
from .trust import HUMAN, order, trust_table

DISMISSED = "work/dismissed.json"
CONFIRMATIONS = "confirmations/"    # one record per confirmed entity, by id
KINDS = ("pending", "merge", "confirm", "rejects")
CRITICAL = 2                        # a service of this tier or above is asked for a confirmation


class SourceValue(BaseModel):
    source: str
    value: str


class Conflict(BaseModel):
    field: str
    values: list[SourceValue]       # one per source that gives the field, in the order the entity's keys were added
    current: str                    # the source whose value the entity carries


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _text(v: Any) -> str:
    return "" if v is None else v if isinstance(v, str) else json.dumps(v, sort_keys=True)


def latest_records(workspace: ObjectStore) -> dict[tuple[str, str], dict[str, Any]]:
    """What each source last said about each of its records: (source, key) -> fields, from the newest run of every
    dataset under loads/."""
    newest: dict[tuple[str, str], str] = {}
    for o in workspace.list("loads/"):
        parts = o.key[len("loads/"):].split("/")
        if len(parts) == 4 and parts[3] == "entities.jsonl":
            source, dataset, run = parts[0], parts[1], parts[2]
            if run > newest.get((source, dataset), ""):
                newest[(source, dataset)] = run
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for (source, dataset), run in newest.items():
        raw = (workspace.get(f"loads/{source}/{dataset}/{run}/entities.jsonl") or b"").decode("utf-8")
        for line in raw.splitlines():
            if line.strip():
                rec = json.loads(line)
                out[(source, str(rec["key"]))] = dict(rec.get("fields", {}))
    return out


def conflicts(e: EntityRecord, records: dict[tuple[str, str], dict[str, Any]]) -> list[Conflict]:
    """The fields two of the entity's sources disagree on, leaving out a field a person has settled."""
    gave = dict(entry.rpartition(":")[::2] for entry in e.fields.get("field_sources", []))
    given: dict[str, list[SourceValue]] = {}
    for key in e.fields.get("source_keys", []):
        source, _, record_key = key.partition(":")
        if source == HUMAN:
            continue
        for field, value in records.get((source, record_key), {}).items():
            if field in ("kind",):
                continue
            given.setdefault(field, []).append(SourceValue(source=source, value=_text(value)))
    out = []
    for field, values in given.items():
        if gave.get(field) == HUMAN or len({v.value for v in values}) < 2:
            continue
        out.append(Conflict(field=field, values=values, current=gave.get(field, "")))
    return out


# ---------- a person's confirmation: this entity is right, as of what they saw

class Confirmation(BaseModel):
    entity_id: str
    by: str
    at: str
    fields: dict[str, str]          # every field as it was, as text
    links: int                      # how many relationships it had


class ConfirmationOut(BaseModel):
    by: str
    at: str
    changed: list[str]              # the fields that moved since, and "links" when relationships did; empty: current


def _snapshot(e: EntityRecord) -> dict[str, str]:
    return {k: _text(v) for k, v in e.fields.items() if k not in SYSTEM_FIELDS}


snapshot_of = _snapshot        # the fields a confirmation records, for anything that seeds one as the product would


def _confirmations(workspace: ObjectStore) -> dict[str, Confirmation]:
    out = {}
    for o in workspace.list(CONFIRMATIONS):
        if o.key.endswith(".json"):
            c = Confirmation.model_validate_json(workspace.get(o.key) or b"")
            out[c.entity_id] = c
    return out


def _state(c: Confirmation, e: EntityRecord, links: int) -> ConfirmationOut:
    now = _snapshot(e)
    changed = sorted(k for k in set(c.fields) | set(now) if c.fields.get(k) != now.get(k))
    if links != c.links:
        changed.append("links")
    return ConfirmationOut(by=c.by, at=c.at, changed=changed)


def confirmation_of(workspace: ObjectStore, e: EntityRecord, links: int) -> ConfirmationOut | None:
    """The entity's confirmation as it stands now: who gave it, when, and what has moved since."""
    raw = workspace.get(f"{CONFIRMATIONS}{e.id}.json")
    return _state(Confirmation.model_validate_json(raw), e, links) if raw else None


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, description="The entity's id.")


def approve_entity(graph: GraphStore, workspace: ObjectStore):
    """A person confirms the entity as it is now: its fields and its links. A later change lapses it."""
    def run(ctx: RequestContext, inp: ConfirmIn) -> ConfirmationOut:
        scope = Scope(ctx.client_id, ctx.scope)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
        links = graph.link_counts(scope, [e.id]).get(e.id, 0)
        c = Confirmation(entity_id=e.id, by=ctx.user_id, at=_now(), fields=_snapshot(e), links=links)
        workspace.put(f"{CONFIRMATIONS}{e.id}.json", c.model_dump_json().encode())
        return _state(c, e, links)
    return run


class Withdrawn(BaseModel):
    entity_id: str
    was_by: str                     # who had confirmed it
    was_at: str


class WouldWithdraw(BaseModel):
    """What review_delete_confirmation would do: whose confirmation of which entity goes."""
    title: str
    entity_id: str
    name: str
    was_by: str
    was_at: str


def _confirmed(graph: GraphStore, workspace: ObjectStore, ctx: RequestContext, inp: ConfirmIn):
    scope = Scope(ctx.client_id, ctx.scope)
    e = graph.get_entity(scope, inp.entity_id)
    if e is None:
        raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
    raw = workspace.get(f"{CONFIRMATIONS}{inp.entity_id}.json")
    if not raw:
        raise OperationError("not_confirmed", f"Nobody has confirmed {inp.entity_id}; there is nothing to withdraw.")
    return e, Confirmation.model_validate_json(raw)


def preview_delete_confirmation(graph: GraphStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: ConfirmIn) -> WouldWithdraw:
        e, c = _confirmed(graph, workspace, ctx, inp)
        name = str(e.fields.get("name", ""))
        return WouldWithdraw(title=f"Withdraw the confirmation of {name}", entity_id=e.id, name=name, was_by=c.by, was_at=c.at)
    return run


def delete_confirmation(graph: GraphStore, workspace: ObjectStore):
    """A person withdraws the entity's confirmation: proposed through the assistant, committed by the person."""
    def run(ctx: RequestContext, inp: ConfirmIn) -> Withdrawn:
        _, c = _confirmed(graph, workspace, ctx, inp)
        workspace.delete(f"{CONFIRMATIONS}{inp.entity_id}.json")
        return Withdrawn(entity_id=inp.entity_id, was_by=c.by, was_at=c.at)
    return run


# ---------- the list

class WorkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(default="", description="One kind only: pending, merge, confirm or rejects; every kind when blank.")
    limit: int = Field(default=100, ge=1, le=1000, description="At most this many items.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class WorkItem(BaseModel):
    item_id: str
    kind: str                       # pending, merge, confirm or rejects
    subject_id: str                 # the entity's id, or source/dataset for rejects
    subject_name: str
    type: str                       # the entity type, blank for rejects
    title: str
    detail: str
    since: str                      # when it arose: the proposal's time, the run's id
    tier: int                       # the entity's tier when it has one, 9 otherwise; lower first
    field: str = ""                 # the field, for a conflict
    reason: str = ""                # the reason, for rejects
    source: str = ""                # the source, for rejects
    dataset: str = ""


class WorkOut(BaseModel):
    kind: str
    total: int                      # items of the kinds asked for, before the limit
    offset: int = 0
    counts: dict[str, int]          # open items by kind, every kind
    items: list[WorkItem]


def _tier(fields: dict[str, Any]) -> int:
    t = str(fields.get("tier", "")).strip()
    return int(t[0]) if t and t[0].isdigit() else 9


def _dismissed(workspace: ObjectStore) -> dict[str, dict[str, str]]:
    raw = workspace.get(DISMISSED)
    return json.loads(raw) if raw else {}


def _items(graph: GraphStore, workspace: ObjectStore, scope: Scope, user_id: str = "") -> list[WorkItem]:
    items: list[WorkItem] = []
    for a in pending_mine(workspace, user_id):     # the person's own decisions, first: they expire
        items.append(WorkItem(item_id=f"pending:{a.id}", kind="pending", subject_id=a.id, subject_name=a.title, type="",
                              title=a.title, detail=f"asked for at {a.created_at[9:11]}:{a.created_at[11:13]} UTC, "
                                                    f"open until {a.expires_at[9:11]}:{a.expires_at[11:13]}",
                              since=a.created_at, tier=0))
    proposals = [p for p in all_proposals(workspace) if p.status == "proposed"]
    confirmed = _confirmations(workspace)
    by_id = graph.get_entities(scope, [p.a_id for p in proposals] + list(confirmed))
    for p in proposals:
        a = by_id.get(p.a_id)
        items.append(WorkItem(item_id=f"merge:{p.proposal_id}", kind="merge", subject_id=p.a_id, subject_name=p.a_name,
                              type=p.type, title=f"Are {p.a_name} and {p.b_name} the same {p.type.lower()}?",
                              detail=p.reason, since=p.created, tier=_tier(a.fields) if a else 9))
    counts = graph.link_counts(scope, [i for i in confirmed if i in by_id]) if confirmed else {}
    for id, c in confirmed.items():
        e = by_id.get(id)
        if e is None:
            continue
        state = _state(c, e, counts.get(id, 0))
        if not state.changed:
            continue
        name = str(e.fields.get("name", ""))
        moved = ", ".join(k.replace("_", " ") for k in state.changed)
        cause = hashlib.sha1("|".join(state.changed).encode()).hexdigest()[:8]
        items.append(WorkItem(item_id=f"confirm:{id}:{cause}", kind="confirm", subject_id=id, subject_name=name,
                              type=e.type, title=f"{name}: changed since {c.by} confirmed it: {moved}",
                              detail=f"confirmed {c.at}; confirm it again, or correct what moved",
                              since=str(e.fields.get("last_seen_run", "")), tier=_tier(e.fields)))
    for e in all_entities(graph, scope, type="Service"):         # every service, a page at a time, for the critical ones
        if e.id not in confirmed and _tier(e.fields) <= CRITICAL:
            name = str(e.fields.get("name", ""))
            items.append(WorkItem(item_id=f"confirm:{e.id}:new", kind="confirm", subject_id=e.id, subject_name=name,
                                  type=e.type, title=f"{name} has not been confirmed",
                                  detail=f"tier {_tier(e.fields)} service; nobody has said it is right yet",
                                  since=str(e.fields.get("last_seen_run", "")), tier=_tier(e.fields)))
    newest: dict[tuple[str, str], str] = {}
    for o in workspace.list("loads/"):
        parts = o.key[len("loads/"):].split("/")
        if len(parts) == 4 and parts[3] == "run.json" and parts[2] > newest.get((parts[0], parts[1]), ""):
            newest[(parts[0], parts[1])] = parts[2]
    for (source, dataset), run in sorted(newest.items()):
        summary = json.loads(workspace.get(f"loads/{source}/{dataset}/{run}/run.json") or b"{}")
        for r in summary.get("rejects", []):
            items.append(WorkItem(item_id=f"rejects:{source}/{dataset}:{r['reason']}", kind="rejects",
                                  subject_id=f"{source}/{dataset}", subject_name=f"{source}/{dataset}", type="",
                                  title=f"{r['count']} row{'s' if r['count'] != 1 else ''} of {source}/{dataset} rejected: {r['reason']}",
                                  detail="still rejected by the newest run; the mapping or the source needs a change",
                                  since=run, tier=9, reason=r["reason"], source=source, dataset=dataset))
    gone = _dismissed(workspace)
    return [i for i in items if i.item_id not in gone]


def list_work(graph: GraphStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: WorkIn) -> WorkOut:
        if inp.kind and inp.kind not in KINDS:
            raise OperationError("invalid_input", f"The kind is one of {', '.join(KINDS)}.")
        items = _items(graph, workspace, Scope(ctx.client_id, ctx.scope), ctx.user_id)
        counts = {k: sum(1 for i in items if i.kind == k) for k in KINDS}
        chosen = sorted((i for i in items if not inp.kind or i.kind == inp.kind),
                        key=lambda i: (KINDS.index(i.kind), i.tier, i.since, i.item_id))
        return WorkOut(kind=inp.kind, total=len(chosen), offset=inp.offset, counts=counts,
                       items=chosen[inp.offset:inp.offset + inp.limit])
    return run


# ---------- a person's acts

class DismissIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: str = Field(min_length=1, description="The item's id, as the work list gives it.")


class Dismissed(BaseModel):
    item_id: str
    by: str
    at: str


def dismiss_work(graph: GraphStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: DismissIn) -> Dismissed:
        if inp.item_id not in {i.item_id for i in _items(graph, workspace, Scope(ctx.client_id, ctx.scope))}:
            raise OperationError("no_such_item", "No open item has that id; list the work first.")
        gone = _dismissed(workspace)
        gone[inp.item_id] = {"by": ctx.user_id, "at": _now()}
        workspace.put(DISMISSED, json.dumps(gone, indent=1).encode())
        return Dismissed(item_id=inp.item_id, by=ctx.user_id, at=gone[inp.item_id]["at"])
    return run


class CorrectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, description="The entity's id.")
    field: str = Field(min_length=1, description="A field of the entity's type, as the schema names it.")
    value: str = Field(description="The value the person says is right.")


class Corrected(BaseModel):
    entity_id: str
    field: str
    value: str
    source: str                     # human
    fields: dict[str, str]          # every field the person has set on this entity, this one included


def known_field(schema: Schema, e: EntityRecord, field: str) -> None:
    """Refuses a field the entity's type (and kind) does not have; kind itself is never set this way."""
    kind = str(e.fields.get("kind", "")) or None
    known = schema.entity_types[e.type].field_names(kind) if e.type in schema.entity_types else []
    if field not in known or field == "kind":
        raise OperationError("no_such_field", f"{e.type} has no field {field}; its fields are {', '.join(known)}.")


def correct(graph: GraphStore, workspace: ObjectStore, schema: Schema, scope: Scope, e: EntityRecord,
            changes: dict[str, str]) -> dict[str, str]:
    """A person's correction of one or more fields: recorded under the source "human", which every trust order puts
    first, beside the fields the person set before. Returns every field the person has set, these included."""
    for field in changes:
        known_field(schema, e, field)
    gave = dict(entry.rpartition(":")[::2] for entry in e.fields.get("field_sources", []))
    mine = {k: _text(e.fields[k]) for k, s in gave.items() if s == HUMAN and k in e.fields}
    mine.update(changes)
    if "kind" in e.fields:
        mine["kind"] = str(e.fields["kind"])
    graph.upsert_entity(scope, e.id, e.type, mine, HUMAN, e.id, _now(), order(trust_table(workspace), e.type))
    return {k: v for k, v in mine.items() if k != "kind"}


def update_field(graph: GraphStore, workspace: ObjectStore, schema: Schema):
    """A person's correction from the panel's conflict row."""
    def run(ctx: RequestContext, inp: CorrectIn) -> Corrected:
        scope = Scope(ctx.client_id, ctx.scope)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
        mine = correct(graph, workspace, schema, scope, e, {inp.field: inp.value})
        return Corrected(entity_id=e.id, field=inp.field, value=inp.value, source=HUMAN, fields=mine)
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema) -> list[Operation]:
    return [
        Operation(
            name="review_list_work",
        leads_to=('review_list_candidates', 'review_propose_match'),
            version=1,
            group="My work",
            loading="core",
            description=("What already waits on a person, as one list: their own pending actions to commit or cancel "
                         "(pending), match proposals judged and waiting for a decision (merge), entities to confirm, a "
                         "critical service nobody has confirmed or one that changed since a person confirmed it "
                         "(confirm), and rows the newest load of a dataset rejected, by reason (rejects). Each item "
                         "names its subject and why it is there, most critical first. For when the user asks what needs "
                         "them, what is waiting, or what to work on; worth saying: the counts and the first few items. "
                         "Not here: pairs nobody has judged yet, which review_list_candidates finds, and the proposals' "
                         "own details, which review_get_matches gives. Each row opens where the decision is made."),
            input_model=WorkIn,
            output_model=WorkOut,
            kind="read",
            risk_tier="direct",
            audit_event="work_listed",
            display_hint="work",
            output_budget=OutputBudget(limit=1000),
            errors=(NamedError("invalid_input", "The kind is not pending, merge, confirm or rejects."),),
            handler=list_work(graph, workspace),
        ),
        Operation(
            name="review_delete_work",
            version=1,
            group="Match decisions",
            loading="deferred",
            description=("A person dismisses a work item: it leaves the list until its cause changes. Writes "
                         "workspace/work/dismissed.json."),
            input_model=DismissIn,
            output_model=Dismissed,
            kind="write",
            risk_tier="direct",
            audit_event="work_dismissed",
            display_hint="work",
            exposure="panel",
            errors=(NamedError("no_such_item", "No open item has that id."),),
            handler=dismiss_work(graph, workspace),
        ),
        Operation(
            name="review_update_field",
            version=1,
            group="Confirm",
            loading="deferred",
            description=("The panel's conflict row: the person picks a source's value for a field, recorded under "
                         "the source \"human\", which heads every trust order, so it stands through later loads. "
                         "A model proposes a field change with maintain_update_entity instead. Writes the graph."),
            input_model=CorrectIn,
            output_model=Corrected,
            kind="write",
            risk_tier="direct",
            audit_event="field_corrected",
            display_hint="entity",
            exposure="panel",
            errors=(NamedError("no_such_entity", "No entity has that id."),
                    NamedError("no_such_field", "The entity's type has no such field.")),
            handler=update_field(graph, workspace, schema),
        ),
        Operation(
            name="review_approve_entity",
            version=1,
            group="Confirm",
            loading="deferred",
            description=("A person confirms an entity is right as it stands: its fields and its links, under their "
                         "name and the time. The entity shows it until a load changes a field or a link, when the "
                         "confirmation lapses and the entity returns to review_list_work. Writes "
                         "workspace/confirmations/<entity id>.json."),
            input_model=ConfirmIn,
            output_model=ConfirmationOut,
            kind="write",
            risk_tier="direct",
            audit_event="entity_confirmed",
            display_hint="entity",
            exposure="panel",
            errors=(NamedError("no_such_entity", "No entity has that id."),),
            handler=approve_entity(graph, workspace),
        ),
        Operation(
            name="review_delete_confirmation",
            version=1,
            group="Confirm",
            loading="deferred",
            description=("Withdraws an entity's confirmation when the user says to unconfirm it or take their "
                         "confirmation back, so the entity is unconfirmed again and, if it is a critical service, "
                         "returns to review_list_work. Says who had confirmed it and when. " + PROPOSAL),
            input_model=ConfirmIn,
            output_model=Withdrawn,
            kind="write",
            risk_tier="confirm",
            preview=preview_delete_confirmation(graph, workspace),
            audit_event="confirmation_withdrawn",
            display_hint="entity",
            errors=(NamedError("no_such_entity", "No entity has that id."),
                    NamedError("not_confirmed", "Nobody has confirmed the entity.")),
            handler=delete_confirmation(graph, workspace),
        ),
    ]
