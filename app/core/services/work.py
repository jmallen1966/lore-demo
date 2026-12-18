"""What waits on a person: one list across kinds, computed from where each thing already lives.

A merge to decide is an open match proposal (workspace/matches/). Rows a load keeps rejecting are the newest run's
rejects by reason. Where two sources give an entity different values for a field, the trust order's pick stands and
nothing asks: the entity read carries the other sources' values (conflicts, from the newest load of each dataset
under workspace/loads/) so the card can show them on the row with a pick. Nothing is copied into a queue: the list is recomputed on every read, and
the only state of its own is the dismissals, workspace/work/dismissed.json, keyed by item id. An item's id is made
from its kind, its subject and its cause, so a conflict whose values change comes back after a dismissal.

A person's confirmation, review_approve_entity, says an entity is right as it stands, under their name and the
time, with what they saw; a later change lapses it, and the entity comes back to the list to be confirmed again.
Critical services nobody has confirmed are on the list too, and so, since 2026-12-17, is every confirmation older
than the confirmation age (reconfirm): a confirmation says the entity was right then, and after long enough a person
should look again even when nothing moved. The list also holds the pairs the match rules put together that nobody
has judged (duplicates), the same pairs the candidates read gives: before, a possible duplicate was nowhere a person
looked unless the assistant happened to propose it. Nothing proposes them: the list says they exist.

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
from ...shared.stamps import STAMP, now
from ..ports.graph import SYSTEM_FIELDS, EntityRecord, GraphStore, Scope, all_entities, field_sources
from ..ports.objectstore import ObjectStore
from ..ports.vector import VectorStore
from ..registry import NamedError, Operation, OutputBudget
from .descriptions import description
from ..schema import Schema
from ..dispatcher.pending import mine as pending_mine
from .onboarding.ingest import Run, newest_runs, run_key
from .review import _all as all_proposals
from .review import SIMILAR
from .trust import HUMAN, order, trust_table

DISMISSED = "work/dismissed.json"
CONFIRMATIONS = "confirmations/"    # one record per confirmed entity, by id
KINDS = ("pending", "merge", "fix", "duplicates", "orphans", "conflicts", "loose_ends", "confirm", "reconfirm", "rejects")
CRITICAL = 2                        # a service of this tier or above is asked for a confirmation
CONFIRM_DAYS = 180                  # the confirmation age: older than this, a confirmation is asked for again


class SourceValue(BaseModel):
    source: str
    value: str


class Conflict(BaseModel):
    field: str
    values: list[SourceValue]       # one per source that gives the field, in the order the entity's keys were added
    current: str                    # the source whose value the entity carries


def _text(v: Any) -> str:
    return "" if v is None else v if isinstance(v, str) else json.dumps(v, sort_keys=True)


def latest_records(workspace: ObjectStore) -> dict[tuple[str, str], dict[str, Any]]:
    """What each source last said about each of its records: (source, key) -> fields, from the newest run of every
    dataset under loads/."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for (source, dataset), run in newest_runs(workspace).items():
        raw = (workspace.get(run_key(source, dataset, run, "entities.jsonl")) or b"").decode("utf-8")
        for line in raw.splitlines():
            if line.strip():
                rec = json.loads(line)
                out[(source, str(rec["key"]))] = dict(rec.get("fields", {}))
    return out


def conflicts(e: EntityRecord, records: dict[tuple[str, str], dict[str, Any]]) -> list[Conflict]:
    """The fields two of the entity's sources disagree on, leaving out a field a person has settled."""
    gave = field_sources(e.fields)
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
    days: int = 0                   # how old the confirmation is
    aged: bool = False              # older than the confirmation age: asked for again even when nothing moved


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


def _days(stamp: str) -> int:
    try:
        then = datetime.strptime(stamp, STAMP).replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    return max(0, (datetime.now(timezone.utc) - then).days)


def _state(c: Confirmation, e: EntityRecord, links: int) -> ConfirmationOut:
    current = _snapshot(e)
    changed = sorted(k for k in set(c.fields) | set(current) if c.fields.get(k) != current.get(k))
    if links != c.links:
        changed.append("links")
    days = _days(c.at)
    return ConfirmationOut(by=c.by, at=c.at, changed=changed, days=days, aged=days > CONFIRM_DAYS)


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
        c = Confirmation(entity_id=e.id, by=ctx.user_id, at=now(), fields=_snapshot(e), links=links)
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
    kind: str = Field(default="", description="One kind only: pending, merge, fix, duplicates, orphans, conflicts, loose_ends, "
                                              "confirm, reconfirm or rejects; every kind when blank.")
    limit: int = Field(default=100, ge=1, le=1000, description="At most this many items.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class WorkItem(BaseModel):
    item_id: str
    kind: str                       # one of KINDS
    subject_id: str                 # the entity's id, or source/dataset for rejects
    subject_name: str
    type: str                       # the entity type, blank for rejects
    title: str
    detail: str
    since: str                      # when it arose: the proposal's time, the run's id
    tier: int                       # the entity's tier when it has one, 9 otherwise; lower first
    field: str = ""                 # the field, for a conflict
    other_id: str = ""              # the other entity, for a duplicate pair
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


def merge_groups(proposals: list[Any]) -> list[list[Any]]:
    """The open proposals as groups: every pair the judge called same that shares an entity with another joins one
    group, since the person decides one thing, not each pair of its records; a different or unsure judgement is a
    group of one. Each group is sorted by proposal id, and the groups by their first."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for p in proposals:
        if p.judgement == "same":
            parent[find(p.a_id)] = find(p.b_id)
    groups: dict[str, list[Any]] = {}
    for p in sorted(proposals, key=lambda p: p.proposal_id):
        key = find(p.a_id) if p.judgement == "same" else f"one:{p.proposal_id}"
        groups.setdefault(key, []).append(p)
    return sorted(groups.values(), key=lambda g: g[0].proposal_id)


def _fix_title(p: Any) -> str:
    """A fix proposal as a question the person answers, as a merge is."""
    if p.fix == "link":
        return f"Link {p.subject_name} to {p.other_name} by {p.relationship}?"
    if p.fix == "same":
        return f"Is {p.subject_name} the same {p.type.lower()} as {p.other_name}?"
    if p.fix == "source":
        return f"{p.subject_name}: take {p.source}'s {p.field.replace('_', ' ')}?"
    return f"Leave {p.subject_name} as it is?"


def _dismissed(workspace: ObjectStore) -> dict[str, dict[str, str]]:
    raw = workspace.get(DISMISSED)
    return json.loads(raw) if raw else {}


def _items(graph: GraphStore, workspace: ObjectStore, schema: Schema, scope: Scope, user_id: str = "",
           vectors: VectorStore | None = None) -> list[WorkItem]:
    items: list[WorkItem] = []
    for a in pending_mine(workspace, user_id):     # the person's own decisions, first: they expire
        items.append(WorkItem(item_id=f"pending:{a.id}", kind="pending", subject_id=a.id, subject_name=a.title, type="",
                              title=a.title, detail=f"asked for at {a.created_at[9:11]}:{a.created_at[11:13]} UTC, "
                                                    f"open until {a.expires_at[9:11]}:{a.expires_at[11:13]}",
                              since=a.created_at, tier=0))
    proposals = [p for p in all_proposals(workspace) if p.status == "proposed"]
    confirmed = _confirmations(workspace)
    by_id = graph.get_entities(scope, [p.a_id for p in proposals] + [p.b_id for p in proposals] + list(confirmed))
    for group in merge_groups(proposals):                            # one row per thing, not per pair (2026-12-17)
        first = group[0]
        names, sources = [], []
        for p in group:
            for name, srcs in ((p.a_name, p.a_sources), (p.b_name, p.b_sources)):
                if name not in names:
                    names.append(name)
                sources += [x for x in srcs if x not in sources]
        tier = min((_tier(by_id[i].fields) for p in group for i in (p.a_id, p.b_id) if i in by_id), default=9)
        if len(group) == 1:
            title = f"Are {first.a_name} and {first.b_name} the same {first.type.lower()}?"
        else:
            title = f"Are {', '.join(names[:-1])} and {names[-1]} one {first.type.lower()}, from {', '.join(sources)}?"
        items.append(WorkItem(item_id="merge:" + "+".join(p.proposal_id for p in group), kind="merge", subject_id=first.a_id,
                              subject_name=first.a_name, type=first.type, title=title,
                              detail="; ".join(dict.fromkeys(p.reason for p in group)), since=min(p.created for p in group),
                              tier=tier, other_id=first.b_id if len(group) == 1 else ""))
    from .findings import all_fixes, find_findings   # here, not at the top: the findings read this module's conflicts and dismissals
    fixes = [p for p in all_fixes(workspace) if p.status == "proposed"]
    subjects = graph.get_entities(scope, [p.subject_id for p in fixes]) if fixes else {}
    for p in fixes:                                                  # a judgement on a finding, waiting on a person
        e = subjects.get(p.subject_id)
        items.append(WorkItem(item_id=f"fix:{p.proposal_id}", kind="fix", subject_id=p.subject_id, subject_name=p.subject_name,
                              type=p.type, title=_fix_title(p), detail=p.reason, since=p.created,
                              tier=_tier(e.fields) if e else 9, other_id=p.other_id, field=p.field))
    _, findings, _ = find_findings(graph, workspace, schema, scope, vectors=vectors, embedder=None)
    for f in findings:                                               # what code found that nobody has judged
        if f.proposal is not None:                                   # judged: a fix above
            continue
        a = f.subject
        if f.kind == "duplicates":
            b = f.other
            how = (f"names alike, {f.score:.2f}" if f.rule == [SIMILAR]
                   else f"same {' and '.join(x.replace('_', ' ') for x in f.rule)}")
            items.append(WorkItem(item_id=f.finding_id, kind="duplicates", subject_id=a.id, subject_name=a.name,
                                  type=f.type, title=f"{a.name} and {b.name} may be one {f.type.lower()}",
                                  detail=f"{how}, from {', '.join(a.sources)} and {', '.join(b.sources)}; nobody has judged them",
                                  since="", tier=min(_tier(a.fields), _tier(b.fields)), other_id=b.id))
        elif f.kind == "orphans":
            items.append(WorkItem(item_id=f.finding_id, kind="orphans", subject_id=a.id, subject_name=a.name, type=f.type,
                                  title=f"{a.name} has no relationship",
                                  detail=f"a {f.type.lower()}{' ' + a.kind if a.kind else ''} from {', '.join(a.sources)}; nobody has judged what it belongs to",
                                  since="", tier=_tier(a.fields)))
        elif f.kind == "conflicts":
            items.append(WorkItem(item_id=f.finding_id, kind="conflicts", subject_id=a.id, subject_name=a.name, type=f.type,
                                  title=f"{a.name}: {f.field.replace('_', ' ')} given differently by {' and '.join(v.source for v in f.values)}",
                                  detail="; ".join(f"{v.source} says {v.value or 'nothing'}" for v in f.values) + f"; {f.current}'s stands by the trust order",
                                  since="", tier=_tier(a.fields), field=f.field))
        elif f.kind == "loose_ends":
            items.append(WorkItem(item_id=f.finding_id, kind="loose_ends", subject_id=a.id, subject_name=a.name, type=f.type,
                                  title=f"{a.name}: {f.relationship} {'to' if f.end == 'to' else 'from'} a {f.target.lower()} the pull did not carry",
                                  detail=f"key {f.missing} in {f.source}/{f.dataset}; nobody has judged where it points",
                                  since="", tier=_tier(a.fields), source=f.source, dataset=f.dataset))
    counts = graph.link_counts(scope, [i for i in confirmed if i in by_id]) if confirmed else {}
    for id, c in confirmed.items():
        e = by_id.get(id)
        if e is None:
            continue
        state = _state(c, e, counts.get(id, 0))
        name = str(e.fields.get("name", ""))
        if state.changed:
            moved = ", ".join(k.replace("_", " ") for k in state.changed)
            cause = hashlib.sha1("|".join(state.changed).encode()).hexdigest()[:8]
            items.append(WorkItem(item_id=f"confirm:{id}:{cause}", kind="confirm", subject_id=id, subject_name=name,
                                  type=e.type, title=f"{name}: changed since {c.by} confirmed it: {moved}",
                                  detail=f"confirmed {c.at}; confirm it again, or correct what moved",
                                  since=str(e.fields.get("last_seen_run", "")), tier=_tier(e.fields)))
        elif state.aged:                                             # confirming again gives a new time, a new cause
            items.append(WorkItem(item_id=f"reconfirm:{id}:{c.at}", kind="reconfirm", subject_id=id, subject_name=name,
                                  type=e.type, title=f"{name}: confirmed by {c.by} {state.days} days ago",
                                  detail=f"older than the confirmation age, {CONFIRM_DAYS} days; look again and confirm it",
                                  since=c.at, tier=_tier(e.fields)))
    for e in all_entities(graph, scope, type="Service"):         # every service, a page at a time, for the critical ones
        if e.id not in confirmed and _tier(e.fields) <= CRITICAL:
            name = str(e.fields.get("name", ""))
            items.append(WorkItem(item_id=f"confirm:{e.id}:new", kind="confirm", subject_id=e.id, subject_name=name,
                                  type=e.type, title=f"{name} has not been confirmed",
                                  detail=f"tier {_tier(e.fields)} service; nobody has said it is right yet",
                                  since=str(e.fields.get("last_seen_run", "")), tier=_tier(e.fields)))
    for (source, dataset), run in sorted(newest_runs(workspace).items()):
        raw = workspace.get(run_key(source, dataset, run, "run.json"))
        for r in (Run.model_validate_json(raw).rejects if raw else []):
            items.append(WorkItem(item_id=f"rejects:{source}/{dataset}:{r.reason}", kind="rejects",
                                  subject_id=f"{source}/{dataset}", subject_name=f"{source}/{dataset}", type="",
                                  title=f"{r.count} row{'s' if r.count != 1 else ''} of {source}/{dataset} rejected: {r.reason}",
                                  detail="still rejected by the newest run; the mapping or the source needs a change",
                                  since=run, tier=9, reason=r.reason, source=source, dataset=dataset))
    gone = _dismissed(workspace)
    return [i for i in items if i.item_id not in gone]


def list_work(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None):
    def run(ctx: RequestContext, inp: WorkIn) -> WorkOut:
        if inp.kind and inp.kind not in KINDS:
            raise OperationError("invalid_input", f"The kind is one of {', '.join(KINDS)}.")
        items = _items(graph, workspace, schema, Scope(ctx.client_id, ctx.scope), ctx.user_id, vectors)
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


def dismiss_work(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None):
    def run(ctx: RequestContext, inp: DismissIn) -> Dismissed:
        if inp.item_id not in {i.item_id for i in _items(graph, workspace, schema, Scope(ctx.client_id, ctx.scope), vectors=vectors)}:
            raise OperationError("no_such_item", "No open item has that id; list the work first.")
        if inp.item_id.startswith("fix:"):                           # a judgement a person turns down: rejected, the finding comes back
            from .findings import all_fixes, save_fix
            at = now()
            p = next(p for p in all_fixes(workspace) if p.proposal_id == inp.item_id[len("fix:"):])
            save_fix(workspace, p.model_copy(update={"status": "rejected", "decided_by": ctx.user_id, "decided_at": at}))
            return Dismissed(item_id=inp.item_id, by=ctx.user_id, at=at)
        gone = _dismissed(workspace)
        gone[inp.item_id] = {"by": ctx.user_id, "at": now()}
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
    gave = field_sources(e.fields)
    mine = {k: _text(e.fields[k]) for k, s in gave.items() if s == HUMAN and k in e.fields}
    mine.update(changes)
    if "kind" in e.fields:
        mine["kind"] = str(e.fields["kind"])
    graph.upsert_entity(scope, e.id, e.type, mine, HUMAN, e.id, now(), order(trust_table(workspace), e.type))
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


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None) -> list[Operation]:
    return [
        Operation(
            name="review_list_work",
        leads_to=('review_list_candidates', 'review_propose_match'),
            version=1,
            group="My work",
            loading="core",
            description=description("review_list_work"),
            input_model=WorkIn,
            output_model=WorkOut,
            kind="read",
            risk_tier="direct",
            audit_event="work_listed",
            display_hint="work",
            output_budget=OutputBudget(limit=1000),
            errors=(NamedError("invalid_input", "The kind is not one of those listed."),),
            handler=list_work(graph, workspace, schema, vectors),
        ),
        Operation(
            name="review_delete_work",
            version=1,
            group="Match decisions",
            loading="deferred",
            description=("A person dismisses a work item: it leaves the list until its cause changes, and a fix "
                         "proposal is rejected. Writes workspace/work/dismissed.json or the proposal."),
            input_model=DismissIn,
            output_model=Dismissed,
            kind="write",
            risk_tier="direct",
            audit_event="work_dismissed",
            display_hint="work",
            exposure="panel",
            errors=(NamedError("no_such_item", "No open item has that id."),),
            handler=dismiss_work(graph, workspace, schema, vectors),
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
            description=description("review_delete_confirmation"),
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
