"""Findings: what is wrong with the graph as loaded, found by code and queued for a judge and then a person. One
read, nothing written; editors, reviewers and administrators see it. Four kinds, each with everything a judge needs
to say what to do with it packed in by code, so the judge reads and judges and never reads the graph for itself:

- duplicates: the pairs the match rules put together that nobody has judged, as review_list_candidates finds them,
  with the same item id the work list gives them.
- orphans: active entities with no relationship at all, each with its nearest neighbours in the vector index of any
  type, and for each neighbour the ways the schema could connect the two.
- conflicts: fields two sources disagree on, one finding per entity and field, with every source's value and which
  source's value stands.
- loose_ends: relationships the newest load of a dataset could not land because one end's key was not in the pull,
  with the end that is in the graph, the missing key, the type it was meant to be, and the nearest entities of that
  type in the index, found by embedding the key.

A finding a person dismissed on the work list stays out, by the same item id; a conflict whose values change comes
back, since its id carries them. A kind that needs the index is empty without one. The thresholds are the schema's:
duplicates come from its match rules, and the neighbours of an orphan or a loose end are the nearest few with their
scores, for the judge to weigh.

quality_propose_fix records a judgement on a finding that is not a pair (a pair's judgement is review_propose_match):
link the subject to one of its neighbours under a relationship the schema allows, same as one of its neighbours, which
source's value stands for a conflict, or leave it, each with a one-line reason. Code checks that the finding stands,
that the other entity is one the finding lists and that the way is one the schema allows, and records the proposal
as the person's via the assistant; a person decides it on the work list, and nothing is written to the graph here.
A finding carries its open proposal, so a pass judges each once.

quality_approve_fix is the person's decision, panel-only, and makes the write the fix names: a link is written under
the source "human", as a load writes one; a same merges the subject into the neighbour, the way an approved match
does, and records an approved match proposal beside it; a source lands as the person's correction with that
source's value as it stands now, which heads every trust order and so stands through later loads; a leave dismisses
the finding by its id. Turning a fix down is review_delete_work on its row, which rejects it."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ...shared.stamps import later_than, now
from ..ports.graph import EntityRecord, GraphStore, Scope, all_entities
from ..ports.objectstore import ObjectStore
from ..ports.vector import Embedder, VectorStore
from ..registry import NamedError, Operation, OutputBudget
from .descriptions import description
from ..schema import Schema
from .onboarding.ingest import newest_runs, run_key
from .embedding import index_entities
from .review import Side, _of, _proposal, _save, _side, _sources, find_candidates
from .work import DISMISSED, SourceValue, _dismissed, conflicts, latest_records, correct
from .trust import HUMAN, order, trust_table
from .typed import naming_types

KINDS = ("duplicates", "orphans", "conflicts", "loose_ends")
NEAR = 5                            # neighbours packed with an orphan or a loose end
FIXES = ("link", "same", "source", "leave")
FIXES_FOR = {"orphans": ("link", "same", "leave"), "loose_ends": ("link", "same", "leave"), "conflicts": ("source", "leave")}


class FixProposal(BaseModel):
    """A judgement on a finding, waiting on a person; the work list shows it and a person decides it."""
    proposal_id: str
    finding_id: str
    kind: str                       # the finding's kind
    type: str                       # the subject's entity type
    subject_id: str
    subject_name: str
    fix: str                        # link, same, source or leave
    other_id: str = ""              # link, same: the neighbour
    other_name: str = ""
    relationship: str = ""          # link: the relationship type
    direction: str = ""             # link: "out", the subject is the from end; "in", the to end
    field: str = ""                 # source: the conflicting field
    source: str = ""                # source: whose value stands
    reason: str
    judged_by: str                  # the user, and the agent that acted for them
    status: str                     # proposed, approved or rejected
    decided_by: str = ""
    decided_at: str = ""
    created: str


class Way(BaseModel):
    type: str                       # a relationship type of the schema
    direction: str                  # "out": the finding's subject would be the from end; "in": the to end


class Neighbour(BaseModel):
    id: str
    name: str
    type: str
    kind: str
    score: float                    # the index's similarity to the subject, or to the missing key
    ways: list[Way]                 # how the schema could connect the subject to it; empty when it cannot


class Finding(BaseModel):
    finding_id: str                 # the work list's item id for the same thing
    kind: str                       # one of KINDS
    type: str                       # the subject's entity type
    subject: Side
    other: Side | None = None       # duplicates: the other entity of the pair
    rule: list[str] = []            # duplicates: the match rule, or ["similar"] for the index's pair
    score: float = 0.0              # duplicates: the index's similarity, for a similar pair
    neighbours: list[Neighbour] = []    # orphans and loose ends: the nearest in the index
    field: str = ""                 # conflicts: the field
    values: list[SourceValue] = []  # conflicts: each source's value
    current: str = ""               # conflicts: the source whose value the entity carries
    relationship: str = ""          # loose ends: the relationship type the load meant to write
    end: str = ""                   # loose ends: which end is missing, "from" or "to"
    missing: str = ""               # loose ends: the key of the missing end, as the pull spells it
    target: str = ""                # loose ends: the entity type the missing end was meant to be
    source: str = ""                # loose ends: the source and dataset of the load
    dataset: str = ""
    proposal: FixProposal | None = None     # the judgement waiting on a person, when one has been given


class FindingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(default="", description="One kind of finding: duplicates, orphans, conflicts or loose_ends; blank for every kind.")
    type: str = Field(default="", description="One entity type of the schema; blank for every type.")
    limit: int = Field(default=50, ge=1, le=200, description="How many findings to return; the total found is reported.")
    offset: int = Field(default=0, ge=0, description="How many to skip, for the next page; the total is reported.")


class FindingsOut(BaseModel):
    kind: str
    type: str
    total: int                      # findings of the kind and type asked for, before the limit
    offset: int = 0
    counts: dict[str, int]          # findings by kind, every kind, of the type asked for
    findings: list[Finding]


def ways_between(schema: Schema, a: EntityRecord, b: EntityRecord) -> list[Way]:
    """Every relationship type the schema lets connect a to b, in either direction, a's side first."""
    out = []
    for name, r in schema.relationship_types.items():
        for c in r.connects:
            for x, y, direction in ((a, b, "out"), (b, a, "in")):
                if (c.from_type == x.type and c.to == y.type
                        and c.from_kind in (None, x.fields.get("kind")) and c.to_kind in (None, y.fields.get("kind"))):
                    way = Way(type=name, direction=direction)
                    if way not in out:
                        out.append(way)
    return out


def _neighbours(graph: GraphStore, schema: Schema, scope: Scope, subject: EntityRecord, hits: list, near: dict[str, EntityRecord]) -> list[Neighbour]:
    out = []
    for h in hits:
        e = near.get(h.id)
        if e is None or e.id == subject.id:
            continue
        out.append(Neighbour(id=e.id, name=str(e.fields.get("name", "")), type=e.type, kind=str(e.fields.get("kind", "")),
                             score=round(h.score, 3), ways=ways_between(schema, subject, e)))
        if len(out) == NEAR:
            break
    return out


class _Found:
    """The findings of a scope, counted in full, with the index read only for the page returned."""

    def __init__(self, graph: GraphStore, workspace: ObjectStore, schema: Schema, scope: Scope,
                 vectors: VectorStore | None, embedder: Embedder | None):
        self.graph, self.workspace, self.schema, self.scope = graph, workspace, schema, scope
        self.vectors, self.embedder = vectors, embedder
        self.entities = all_entities(graph, scope)
        self.by_source_key = {sk: e for e in self.entities for sk in e.fields.get("source_keys", [])}
        self.items: list[Finding] = []
        self.late: dict[str, Any] = {}      # finding id -> what the page needs from the index: (subject, vector or text, type)

    def _keep(self, f: Finding, later: Any = None) -> None:
        self.items.append(f)
        if later is not None:
            self.late[f.finding_id] = later

    def duplicates(self) -> None:
        for c in find_candidates(self.graph, self.workspace, self.schema, self.scope, vectors=self.vectors):
            if c.proposal is not None:          # judged: it waits on a person as a merge
                continue
            a, b = sorted((c.a, c.b), key=lambda s: s.id)
            self._keep(Finding(finding_id=f"duplicates:{a.id}:{b.id}", kind="duplicates", type=c.type,
                               subject=a, other=b, rule=c.rule, score=c.score))

    def orphans(self) -> None:
        counts = self.graph.link_counts(self.scope, [e.id for e in self.entities]) if self.entities else {}
        for e in self.entities:
            if not counts.get(e.id):
                self._keep(Finding(finding_id=f"orphans:{e.id}", kind="orphans", type=e.type, subject=_side(e)), (e, None, ""))

    def conflicts(self) -> None:
        records = None
        for e in self.entities:
            if len({s for s in _sources(e) if s != HUMAN}) < 2:
                continue
            if records is None:
                records = latest_records(self.workspace)
            for c in conflicts(e, records):
                cause = hashlib.sha1("|".join(f"{v.source}={v.value}" for v in c.values).encode()).hexdigest()[:8]
                self._keep(Finding(finding_id=f"conflicts:{e.id}:{c.field}:{cause}", kind="conflicts", type=e.type,
                                   subject=_side(e), field=c.field, values=c.values, current=c.current))

    def loose_ends(self) -> None:
        seen = set()
        for (source, dataset), run in sorted(newest_runs(self.workspace).items()):
            raw = (self.workspace.get(run_key(source, dataset, run, "relationships.jsonl")) or b"").decode("utf-8")
            for line in raw.splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                ends = {end: self.by_source_key.get(f"{source}:{r[f'{end}_key']}") for end in ("from", "to")}
                missing = [end for end, e in ends.items() if e is None]
                if len(missing) != 1:               # both ends landed, or neither: nothing in the graph to hang it on
                    continue
                end = missing[0]
                subject = ends["to" if end == "from" else "from"]
                key = str(r[f"{end}_key"])
                target = str(r.get(f"{end}_target") or "").partition("/")[0]
                id = f"loose_ends:{source}/{dataset}:{r['type']}:{end}:{key}"
                if id in seen:
                    continue
                seen.add(id)
                self._keep(Finding(finding_id=id, kind="loose_ends", type=subject.type, subject=_side(subject),
                                   relationship=str(r["type"]), end=end, missing=key, target=target,
                                   source=source, dataset=dataset), (subject, key, target))

    def page(self, chosen: list[Finding]) -> list[Finding]:
        """The page with its neighbours read from the index: the orphans' own vectors in one read, a loose end's
        missing key embedded, each searched once; nothing without an index and an embedder."""
        if self.vectors is None or self.embedder is None:
            return chosen
        tag = self.embedder.describe().tag
        orphans = [f for f in chosen if f.finding_id in self.late and f.kind == "orphans"]
        held = self.vectors.get(self.scope, [f.subject.id for f in orphans]) if orphans else {}
        hits: dict[str, list] = {}
        for f in chosen:
            if f.finding_id not in self.late:
                continue
            subject, key, target = self.late[f.finding_id]
            if f.kind == "orphans":
                entry = held.get(subject.id)
                if entry is None:
                    continue
                hits[f.finding_id] = self.vectors.search(self.scope, entry.vector, tag, NEAR + 1)
            else:
                vector = self.embedder.embed([key])[0]
                hits[f.finding_id] = self.vectors.search(self.scope, vector, tag, NEAR, target)
        near = self.graph.get_entities(self.scope, sorted({h.id for hs in hits.values() for h in hs})) if hits else {}
        for f in chosen:
            if f.finding_id in hits:
                f.neighbours = _neighbours(self.graph, self.schema, self.scope, self.late[f.finding_id][0], hits[f.finding_id], near)
        return chosen


def find_findings(graph: GraphStore, workspace: ObjectStore, schema: Schema, scope: Scope, kind: str = "", type: str = "",
                  vectors: VectorStore | None = None, embedder: Embedder | None = None) -> tuple[dict[str, int], list[Finding], _Found]:
    """Every finding of the scope, of one kind and one type when given, dismissed ones left out: the counts by kind
    and the findings in kind order, then by type, name and id. The index is not read here; page() reads it for the
    findings returned."""
    found = _Found(graph, workspace, schema, scope, vectors, embedder)
    for k in KINDS:                              # every kind is found, so the counts are whole
        getattr(found, k)()
    gone = _dismissed(workspace)
    open_by = {p.finding_id: p for p in all_fixes(workspace) if p.status == "proposed"}
    items = [f for f in found.items if f.finding_id not in gone and (not type or f.type == type)]
    for f in items:
        f.proposal = open_by.get(f.finding_id)
    counts = {k: sum(1 for f in items if f.kind == k) for k in KINDS}
    chosen = sorted((f for f in items if not kind or f.kind == kind),
                    key=lambda f: (KINDS.index(f.kind), f.type, f.subject.name, f.finding_id))
    return counts, chosen, found


def list_findings(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None,
                  embedder: Embedder | None = None):
    def run(ctx: RequestContext, inp: FindingsIn) -> FindingsOut:
        if inp.kind and inp.kind not in KINDS:
            raise OperationError("invalid_input", f"The kind is one of {', '.join(KINDS)}.")
        if inp.type and inp.type not in schema.entity_types:
            raise OperationError("no_such_type", f"{inp.type} is not an entity type; the types are {', '.join(schema.entity_types)}.")
        counts, chosen, found = find_findings(graph, workspace, schema, Scope(ctx.client_id, ctx.scope), inp.kind, inp.type, vectors, embedder)
        return FindingsOut(kind=inp.kind, type=inp.type, total=len(chosen), offset=inp.offset, counts=counts,
                           findings=found.page(chosen[inp.offset:inp.offset + inp.limit]))
    return run


# ---------- a judgement on a finding

def _fix_ids(workspace: ObjectStore) -> list[str]:
    return sorted(o.key[len("fixes/"):-len(".json")] for o in workspace.list("fixes/") if o.key.endswith(".json"))


def all_fixes(workspace: ObjectStore) -> list[FixProposal]:
    return [FixProposal.model_validate_json(workspace.get(f"fixes/{i}.json") or b"") for i in _fix_ids(workspace)]


def save_fix(workspace: ObjectStore, p: FixProposal) -> FixProposal:
    workspace.put(f"fixes/{p.proposal_id}.json", p.model_dump_json().encode())
    return p


class ProposeFixIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding_id: str = Field(description="The finding's id, as quality_list_findings gives it.")
    fix: str = Field(description="What settles it: link, the subject to one of its neighbours; same, the subject is one thing with a neighbour; source, whose value stands for a conflict; leave, nothing to do.")
    other_id: str = Field(default="", description="For link or same: the neighbour's id, one the finding lists.")
    relationship: str = Field(default="", description="For a link from an orphan: the relationship type, one the finding's ways give for that neighbour; a loose end's is fixed.")
    direction: str = Field(default="", description="For a link from an orphan: out when the subject is the from end, in when it is the to end, as the finding's ways give it.")
    source: str = Field(default="", description="For source: the source whose value stands, one of the conflict's.")
    reason: str = Field(description="One sentence a person reads beside the finding: the evidence that decided it.")


def propose_fix(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None,
                embedder: Embedder | None = None):
    def run(ctx: RequestContext, inp: ProposeFixIn) -> FixProposal:
        if inp.fix not in FIXES:
            raise OperationError("invalid_input", f"The fix is one of {', '.join(FIXES)}.")
        if not inp.reason.strip():
            raise OperationError("invalid_input", "A reason is needed: the person reads it to decide.")
        kind = inp.finding_id.partition(":")[0]
        if kind == "duplicates":
            raise OperationError("use_match", "A pair is judged with review_propose_match, same, different or unsure.")
        if kind not in FIXES_FOR:
            raise OperationError("no_such_finding", f"No finding {inp.finding_id}; list the findings first.")
        scope = Scope(ctx.client_id, ctx.scope)
        _, chosen, found = find_findings(graph, workspace, schema, scope, kind, "", vectors, embedder)
        f = next((x for x in chosen if x.finding_id == inp.finding_id), None)
        if f is None:
            raise OperationError("no_such_finding", f"No finding {inp.finding_id} stands now; list the findings again.")
        if f.proposal is not None:
            raise OperationError("already_proposed", f"Proposal {f.proposal.proposal_id} already settles it and waits on a person.")
        if inp.fix not in FIXES_FOR[kind]:
            raise OperationError("invalid_input", f"A finding of kind {kind} takes one of {', '.join(FIXES_FOR[kind])}.")
        found.page([f])
        other = next((n for n in f.neighbours if n.id == inp.other_id), None)
        p = FixProposal(proposal_id=later_than(max(_fix_ids(workspace), default="")), finding_id=f.finding_id, kind=kind,
                        type=f.type, subject_id=f.subject.id, subject_name=f.subject.name, fix=inp.fix, reason=inp.reason.strip(),
                        judged_by=ctx.user_id + (f" via {ctx.calling_agent}" if ctx.calling_agent else ""),
                        status="proposed", created=now())
        if inp.fix in ("link", "same"):
            if other is None:
                raise OperationError("invalid_input", "other_id must be one of the neighbours the finding lists.")
            p.other_id, p.other_name = other.id, other.name
        if inp.fix == "same":
            if other.type != f.type:
                raise OperationError("invalid_input", f"{other.name} is {other.type} and the subject is {f.type}; only entities of one type can be one thing.")
            if inp.other_id in f.subject.fields.get("not_this", []):
                raise OperationError("not_this", "A person has said these two are not one thing.")
        if inp.fix == "link":
            relationship, direction = (f.relationship, "out" if f.end == "to" else "in") if kind == "loose_ends" else (inp.relationship, inp.direction)
            if Way(type=relationship, direction=direction) not in other.ways:
                raise OperationError("invalid_input", f"The schema has no {relationship or 'such'} link {direction or ''} from {f.subject.name} to "
                                                      f"{other.name}; the finding's ways for that neighbour are what it allows.")
            p.relationship, p.direction = relationship, direction
        if inp.fix == "source":
            if inp.source not in {v.source for v in f.values}:
                raise OperationError("invalid_input", f"The source is one of {', '.join(v.source for v in f.values)}.")
            p.field, p.source = f.field, inp.source
        return save_fix(workspace, p)
    return run


class ApproveFixIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(description="The fix proposal to approve, as the work list's row names it.")


def approve_fix(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None,
                embedder: Embedder | None = None):
    def run(ctx: RequestContext, inp: ApproveFixIn) -> FixProposal:
        scope = Scope(ctx.client_id, ctx.scope)
        raw = workspace.get(f"fixes/{inp.proposal_id}.json")
        if raw is None:
            raise OperationError("no_such_proposal", f"No fix proposal {inp.proposal_id}.")
        p = FixProposal.model_validate_json(raw)
        if p.status != "proposed":
            raise OperationError("already_decided", f"Proposal {p.proposal_id} is {p.status}.")
        subject = graph.get_entity(scope, p.subject_id)
        if subject is None or subject.fields.get("status", "active") != "active":
            raise OperationError("no_such_entity", f"{p.subject_name} is no longer active in the graph; the fix cannot be made.")
        other = graph.get_entity(scope, p.other_id) if p.other_id else None
        if p.fix in ("link", "same") and (other is None or other.fields.get("status", "active") != "active"):
            raise OperationError("no_such_entity", f"{p.other_name} is no longer active in the graph; the fix cannot be made.")
        if p.fix == "link":
            a, b = (subject.id, other.id) if p.direction == "out" else (other.id, subject.id)
            graph.link(scope, p.relationship, a, b, {}, now(), source=HUMAN)
        elif p.fix == "same":                      # the orphan joins its neighbour, as an approved match merges
            graph.merge(scope, other.id, subject.id, order(trust_table(workspace), p.type))
            if vectors is not None and embedder is not None:
                vectors.delete(scope, [subject.id])
                kept = graph.get_entity(scope, other.id)
                index_entities(vectors, embedder, schema, scope, [kept] if kept else [])
            _save(workspace, _proposal(workspace, p.type, _of(other), _of(subject), [], "same", p.reason, p.judged_by)
                  .model_copy(update={"status": "approved", "decided_by": ctx.user_id, "decided_at": now()}))
        elif p.fix == "source":
            key = next((k.partition(":")[2] for k in subject.fields.get("source_keys", []) if k.startswith(p.source + ":")), None)
            value = latest_records(workspace).get((p.source, key or ""), {}).get(p.field) if key else None
            if value in (None, ""):
                raise OperationError("no_value", f"{p.source} no longer gives {p.field} for {p.subject_name}; nothing to take.")
            correct(graph, workspace, schema, scope, subject, {p.field: str(value)})
        else:                                      # leave: the finding is dismissed by its id, as a person would on the list
            gone = _dismissed(workspace)
            gone[p.finding_id] = {"by": ctx.user_id, "at": now()}
            workspace.put(DISMISSED, json.dumps(gone, indent=1).encode())
        return save_fix(workspace, p.model_copy(update={"status": "approved", "decided_by": ctx.user_id, "decided_at": now()}))
    return run


def operations(graph: GraphStore, workspace: ObjectStore, schema: Schema, vectors: VectorStore | None = None,
               embedder: Embedder | None = None) -> list[Operation]:
    return [
        Operation(
            name="quality_list_findings",
            version=1,
            group="Data quality",
            loading="deferred",
            description=description("quality_list_findings"),
            input_model=naming_types(FindingsIn, schema),
            output_budget=OutputBudget(limit=200),
            output_model=FindingsOut,
            kind="read",
            risk_tier="direct",
            audit_event="findings_read",
            display_hint="findings",
            errors=(NamedError("invalid_input", "The kind is not one of the four."),
                    NamedError("no_such_type", "The schema has no such entity type.")),
            leads_to=("quality_propose_fix", "review_propose_match"),
            handler=list_findings(graph, workspace, schema, vectors, embedder),
        ),
        Operation(
            name="quality_propose_fix",
            version=1,
            group="Data quality",
            loading="deferred",
            description=description("quality_propose_fix"),
            input_model=ProposeFixIn,
            output_model=FixProposal,
            kind="write",
            excluded_roles=frozenset({"editor"}),      # editors see the findings; a reviewer judges them
            risk_tier="direct",
            audit_event="fix_proposed",
            display_hint="",
            errors=(NamedError("no_such_finding", "No such finding stands now."),
                    NamedError("already_proposed", "A proposal already settles it."),
                    NamedError("use_match", "A pair is judged with review_propose_match."),
                    NamedError("not_this", "A person has said these are not one thing."),
                    NamedError("invalid_input", "The fix, the neighbour, the way or the source is not one the finding allows.")),
            handler=propose_fix(graph, workspace, schema, vectors, embedder),
        ),
        Operation(
            name="quality_approve_fix",
            version=1,
            group="Data quality decisions",
            loading="deferred",
            description=("A person approves a fix proposal and the write it names is made: a link under the source "
                         "human, a merge of the subject into its neighbour, a correction with the chosen source's value, "
                         "or the finding dismissed. Writes the proposal in workspace/fixes/ and the graph."),
            input_model=ApproveFixIn,
            output_model=FixProposal,
            kind="write",
            risk_tier="direct",
            audit_event="fix_approved",
            display_hint="work",
            exposure="panel",
            errors=(NamedError("no_such_proposal", "No fix proposal has that id."),
                    NamedError("already_decided", "The proposal is already approved or rejected."),
                    NamedError("no_such_entity", "An entity the fix needs is no longer active."),
                    NamedError("no_value", "The chosen source no longer gives the field.")),
            handler=approve_fix(graph, workspace, schema, vectors, embedder),
        ),
    ]
