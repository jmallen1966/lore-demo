"""explore_get_graph: a controlled picture of the graph for the canvas, never too many nodes.

Without a focus the view is the estate: the lines of business and their business services; the person drills from
there. When no line of business is loaded the estate starts at the highest level that is, business services, else
offerings, else technical services, platforms, infrastructure, and the result names where it started, so a graph
loaded bottom-up, or from a source that has no business layer, is a picture and not a blank.

With a focus the picture is its blast radius. Above the focus is its impact: what depends on it, DEPENDS_ON against
the arrow, and the whole it is part of, BELONGS_TO along the arrow, walked level by level up to the line of business.
Below it is what it needs: its dependencies, DEPENDS_ON along the arrow, and its parts, BELONGS_TO against it, walked
down to the hosts. So a business service shows its offerings, the services that deliver them, their platforms and
hosts, and a host shows everything that would go with it. Every dependency among the drawn nodes is drawn,
so a shared platform shows the other services that ride on it. The focus's own signals are a row beneath it, and a
signal in focus shows what carries it above; signals are drawn for the focus alone, since a service can have dozens,
and every other node carries its count. Each level is bounded per kind: past the width, the
rest of a kind at that level is one group node with a count and the top names, and the walk goes on through the
grouped members, so the offerings and business services at the top are always the true roll-up; the width is high, so a group is the
exception for a very wide level, and the canvas fits the whole picture to the screen. Each node carries its counts of dependents and dependencies, its owner, how many signals it has and whether a person has
confirmed it, so the picture reads without opening cards. Clicking a node moves the focus, a group opens in place.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Link, Scope
from ..ports.objectstore import ObjectStore
from ..registry import NamedError, Operation, OutputBudget
from .descriptions import description
from .work import _confirmations, _state

CONTAINS = "BELONGS_TO"
DEPENDS = "DEPENDS_ON"
FRAME = (CONTAINS, DEPENDS)
BUSINESS = ("business", "offering")
# the estate's levels, top down: the estate starts at the first one with anything loaded
LEVELS = (("LineOfBusiness", ""), ("Service", "business"), ("Service", "offering"), ("Service", "technical"),
          ("Service", "platform"), ("Service", "infrastructure"))


class GraphIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(default="", description="The entity in focus; blank for the estate: lines of business "
                                                   "and business services only.")
    up: int = Field(default=8, ge=0, le=8, description="Levels of impact drawn above the focus: what depends on it "
                                                       "and what it is part of, level by level up to the business.")
    down: int = Field(default=4, ge=0, le=8, description="Levels drawn below the focus: what it depends on and what "
                                                         "it contains, level by level down to the hosts.")
    width: int = Field(default=50, ge=1, le=200, description="Nodes drawn per kind at one level; past it, the rest "
                                                             "become one group node with a count, the exception on a "
                                                             "very wide level.")
    open: list[str] = Field(default_factory=list, description="Group node ids to draw in full this time.")
    limit: int = Field(default=80, ge=5, le=300, description="At most this many nodes in all.")


class Node(BaseModel):
    id: str
    type: str
    kind: str
    name: str
    tier: str = ""
    role: str                       # focus, up (impact or the chain above), down (a dependency), base (the estate),
                                    # signal (one of the focus's), group (the rest of a kind at one level)
    level: int = 0                  # rows from the focus: positive above it, negative below; the estate counts down
    dependents: int = 0             # how many depend on it in the graph, drawn or not
    dependencies: int = 0           # how many it depends on
    owner: str = ""                 # the owning team, or person when no team owns it
    signals: int = 0
    confirmed: str = ""             # "current": a person confirmed it and nothing moved since; "lapsed": something
    confirmed_by: str = ""          # moved since, or the confirmation is older than the confirmation age; blank: nobody has
    confirmed_at: str = ""
    members: int = 0                # a group: how many it stands for
    names: list[str] = Field(default_factory=list)   # a group: the top members by tier and name


class Edge(BaseModel):
    type: str
    from_id: str
    to_id: str
    role: str                       # frame: a containment step, drawn parent above child (BELONGS_TO: the parent is the
                                    # to end; DEPENDS_ON: the from end); depends: a dependency, along the arrow; has:
                                    # the focus to one of its signals, or what carries a signal in focus to it


class GraphViewOut(BaseModel):
    focus: str                      # the focus id, blank for the estate
    focus_name: str
    up: int
    down: int
    starts_at: str = ""             # the estate: the level it starts at, "lines of business" when they are loaded,
                                    # else the highest level that is; blank for an empty graph or a focus
    nodes: list[Node]
    edges: list[Edge]


def _name(e: EntityRecord) -> str:
    return str(e.fields.get("name", ""))


def _rank(e: EntityRecord) -> tuple[str, str]:
    return (str(e.fields.get("tier") or "~"), _name(e))        # a tier sorts before none; "1 - ..." before "2 - ..."


def _node(e: EntityRecord, role: str, level: int = 0) -> Node:
    f = e.fields
    return Node(id=e.id, type=e.type, kind=str(f.get("kind", "")), name=_name(e), tier=str(f.get("tier") or ""),
                role=role, level=level)


def _active(l: Link) -> bool:
    return l.other.fields.get("status", "active") == "active"


def _business(e: EntityRecord) -> bool:
    return e.type == "Service" and e.fields.get("kind") in BUSINESS


def _below(parent: EntityRecord, l: Link) -> bool:
    """Whether the link puts its far end one level beneath the entity in the estate."""
    if l.type == CONTAINS:
        return l.direction == "in"
    return l.direction == "out" and _business(parent) and l.other.type == "Service" and not _business(l.other)


def _children(graph: GraphStore, scope: Scope, of: list[EntityRecord]) -> dict[str, list[tuple[Link, EntityRecord]]]:
    """Each entity's estate links one level down, with the far end, by name."""
    out = {}
    links = graph.links(scope, [e.id for e in of], types=FRAME)
    for e in of:
        mine = [l for l in links.get(e.id, []) if _active(l) and _below(e, l)]
        out[e.id] = sorted(((l, l.other) for l in mine), key=lambda x: _name(x[1]))
    return out


class _View:
    def __init__(self, limit: int):
        self.limit = limit
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []

    def add(self, e: EntityRecord, role: str, level: int = 0) -> Node:
        if e.id not in self.nodes:
            self.nodes[e.id] = _node(e, role, level)
        return self.nodes[e.id]

    def edge(self, type: str, from_id: str, to_id: str, role: str) -> None:
        if from_id != to_id and not any(x.type == type and x.from_id == from_id and x.to_id == to_id for x in self.edges):
            self.edges.append(Edge(type=type, from_id=from_id, to_id=to_id, role=role))

    def frame_edge(self, e: EntityRecord, l: Link) -> None:
        self.edge(l.type, *((e.id, l.other.id) if l.direction == "out" else (l.other.id, e.id)), "frame")

    def room(self) -> int:
        return self.limit - len(self.nodes)


def _estate(graph: GraphStore, scope: Scope, workspace: ObjectStore, v: _View) -> str:
    """The lines of business and their business services, each with a count of what sits beneath; the person drills
    from there. An estate of any size starts small this way. With no line of business loaded, the top row is the
    highest level that is, by tier then name within the limit, and the row beneath is what those contain. Returns
    the top row's label, blank for an empty graph."""
    level: list[EntityRecord] = []
    starts_at = ""
    for type, kind in LEVELS:
        _, found = graph.list_entities(scope, type=type, kind=kind, limit=v.limit)
        if found:
            level, starts_at = sorted(found, key=_rank)[: v.limit], _label(type, kind)
            break
    for e in level:
        v.add(e, "base")
    kids = _children(graph, scope, level)
    services = list({k.id: k for e in level for _, k in kids.get(e.id, [])}.values())
    if not services and starts_at == "lines of business":           # lines of business with nothing hung beneath yet
        _, all = graph.list_entities(scope, type="Service", kind="business", limit=v.limit)
        services = sorted(all, key=_rank)
    for e in level:
        for l, k in kids.get(e.id, []):
            if k.id in v.nodes or v.room() > 0:
                v.add(k, "base", -1)
                v.frame_edge(e, l)
    for e in services:
        if e.id not in v.nodes and v.room() > 0:
            v.add(e, "base", -1)
    _decorate(graph, scope, workspace, v, [e for e in level + services if e.id in v.nodes])
    return starts_at


def _decorate(graph: GraphStore, scope: Scope, workspace: ObjectStore, v: _View, of: list[EntityRecord]) -> None:
    """Owner, signal count and confirmation on each real node: one bulk read of links, one listing of confirmations."""
    ids = [e.id for e in of]
    for id, ls in graph.links(scope, ids, types=("OWNED_BY", "HAS")).items():
        owners = [l.other for l in ls if l.type == "OWNED_BY" and l.direction == "out" and _active(l)]
        teams = [o for o in owners if o.fields.get("kind") == "team"]
        v.nodes[id].owner = _name((teams or owners)[0]) if owners else ""
        v.nodes[id].signals = len([l for l in ls if l.type == "HAS" and l.direction == "out" and _active(l)])
    confirmed = _confirmations(workspace)
    held = [e for e in of if e.id in confirmed]
    counts = graph.link_counts(scope, [e.id for e in held]) if held else {}
    for e in held:
        c = _state(confirmed[e.id], e, counts.get(e.id, 0))
        n = v.nodes[e.id]
        n.confirmed, n.confirmed_by, n.confirmed_at = ("lapsed" if c.changed or c.aged else "current"), c.by, c.at


class _Walk:
    """The dependency neighbourhood of a focus: reached entities, their links, and which hide inside a group."""

    def __init__(self, graph: GraphStore, scope: Scope, workspace: ObjectStore, v: _View, inp: GraphIn):
        self.graph, self.scope, self.workspace, self.v, self.inp = graph, scope, workspace, v, inp
        self.reached: dict[str, EntityRecord] = {}
        self.links: dict[str, dict[str, list[Link]]] = {}           # entity id -> relationship type -> its links
        self.hidden: dict[str, str] = {}                            # member id -> its group node id

    def read(self, of: list[EntityRecord], type: str) -> None:
        """One bulk read of the entities' links of one type, for those not read yet."""
        ids = [e.id for e in of if type not in self.links.get(e.id, {})]
        got = self.graph.links(self.scope, ids, types=(type,)) if ids else {}
        for id in ids:
            self.links.setdefault(id, {})[type] = [l for l in got.get(id, []) if _active(l)]

    def of(self, id: str, type: str) -> list[Link]:
        return self.links.get(id, {}).get(type, [])

    def walk(self, start: EntityRecord, direction: str, levels: int) -> None:
        """Level by level from the focus: "in" climbs to what depends on it, "out" descends to what it depends on.
        Each level is bounded per kind by the width, the rest grouped; the walk goes on through grouped members."""
        sign, role = (1, "up") if direction == "in" else (-1, "down")
        other = "out" if direction == "in" else "in"               # containment runs child -> parent: the whole is
        level = [start]                                             # impacted by its parts, and needs them
        for i in range(1, levels + 1):
            self.read(level, DEPENDS)
            self.read(level, CONTAINS)
            found = {l.other.id: l.other for e in level
                     for l in self.of(e.id, DEPENDS) + self.of(e.id, CONTAINS)
                     if l.direction == (direction if l.type == DEPENDS else other)}
            new = [e for id, e in found.items() if id not in self.reached and id != start.id]
            if not new:
                return
            by_kind: dict[tuple[str, str], list[EntityRecord]] = {}
            for e in sorted(new, key=_rank):
                by_kind.setdefault((e.type, str(e.fields.get("kind", ""))), []).append(e)
            drawn, groups = [], []
            for (type, kind), members in by_kind.items():
                gid = f"{role}{i}:{type}:{kind}"
                if len(members) <= self.inp.width or gid in self.inp.open:
                    drawn += members
                else:
                    drawn += members[: self.inp.width]
                    groups.append((gid, type, kind, members[self.inp.width:]))
            if len(drawn) + len(groups) > self.v.room():
                return                                              # the level would crowd it: the counts tell
            for e in new:
                self.reached[e.id] = e
            for e in drawn:
                self.v.add(e, role, sign * i)
            for gid, type, kind, rest in groups:
                label = f"{len(rest)} more {_label(type, kind)}"
                self.v.nodes[gid] = Node(id=gid, type=type, kind=kind, name=label, role="group", level=sign * i,
                                         members=len(rest), names=[_name(e) for e in rest[:3]])
                for e in rest:
                    self.hidden[e.id] = gid
            level = new

    def finish(self) -> None:
        """Every dependency among the drawn nodes, groups included; counts, owner and signals on each real node."""
        real = [self.reached[id] for id in self.v.nodes if id in self.reached]
        members = [self.reached[id] for id in self.hidden]
        self.read(real + members, DEPENDS)                          # the frontier's links too, for its counts
        self.read(real + members, CONTAINS)
        shown = lambda id: self.hidden.get(id, id) if (self.hidden.get(id, id) in self.v.nodes) else ""   # noqa: E731
        for e in real + members:
            for l in self.of(e.id, CONTAINS):
                if l.direction == "out" and shown(l.other.id):
                    self.v.edge(CONTAINS, shown(e.id), shown(l.other.id), "frame")
            ls = self.of(e.id, DEPENDS)
            if e.id in self.v.nodes:
                self.v.nodes[e.id].dependents = len([l for l in ls if l.direction == "in"])
                self.v.nodes[e.id].dependencies = len([l for l in ls if l.direction == "out"])
            for l in ls:
                if l.direction == "out" and shown(l.other.id):
                    self.v.edge(DEPENDS, shown(e.id), shown(l.other.id), "depends")
        _decorate(self.graph, self.scope, self.workspace, self.v, real)
        depends = {(e.from_id, e.to_id) for e in self.v.edges if e.role == "depends"}
        self.v.edges = [e for e in self.v.edges                      # a delivering service's own instance: one line
                        if not (e.role == "frame" and e.type == CONTAINS and (e.to_id, e.from_id) in depends)]


LABELS = {("Service", "business"): "business services", ("Service", "offering"): "offerings",
          ("Service", "technical"): "technical services", ("Service", "platform"): "platforms",
          ("Service", "infrastructure"): "infrastructure", ("LineOfBusiness", ""): "lines of business"}


def _label(type: str, kind: str) -> str:
    return LABELS.get((type, kind), f"{kind} {type}".strip().lower() + "s")


def _focus(graph: GraphStore, scope: Scope, workspace: ObjectStore, v: _View, e: EntityRecord, inp: GraphIn) -> None:
    v.add(e, "focus")
    w = _Walk(graph, scope, workspace, v, inp)
    w.reached[e.id] = e
    w.walk(e, "in", inp.up)
    w.walk(e, "out", inp.down)
    w.finish()
    _signals(graph, scope, v, e, inp)


SIGNALS = "HAS"


def _signals(graph: GraphStore, scope: Scope, v: _View, e: EntityRecord, inp: GraphIn) -> None:
    """The focus's signals, one row beneath it, by name, bounded by the width with the rest one group; and for a
    signal in focus, what carries it, one row above. Drawn for the focus alone: every other node carries its count."""
    ls = [l for l in graph.links(scope, [e.id], types=(SIGNALS,)).get(e.id, []) if _active(l)]
    mine = sorted((l.other for l in ls if l.direction == "out"), key=_name)
    for s in sorted((l.other for l in ls if l.direction == "in"), key=_rank):
        if v.room() > 0:
            v.add(s, "up", 1)
            v.edge(SIGNALS, s.id, e.id, "has")
    gid = f"signals:{e.id}"
    drawn, rest = (mine, []) if len(mine) <= inp.width or gid in inp.open else (mine[: inp.width], mine[inp.width:])
    if len(drawn) + (1 if rest else 0) > v.room():
        return                                                      # the row would crowd it: the count tells
    for s in drawn:
        v.add(s, "signal", -1)
        v.edge(SIGNALS, e.id, s.id, "has")
    if rest:
        kinds = {str(s.fields.get("kind", "")) for s in rest}
        kind = kinds.pop() if len(kinds) == 1 else ""
        v.nodes[gid] = Node(id=gid, type="Signal", kind=kind, name=f"{len(rest)} more signals", role="group", level=-1,
                            members=len(rest), names=[_name(s) for s in rest[:3]])
        v.edge(SIGNALS, e.id, gid, "has")


def get_graph(graph: GraphStore, workspace: ObjectStore):
    def run(ctx: RequestContext, inp: GraphIn) -> GraphViewOut:
        scope = Scope(ctx.client_id, ctx.scope)
        v = _View(inp.limit)
        if not inp.entity_id:
            starts_at = _estate(graph, scope, workspace, v)
            return GraphViewOut(focus="", focus_name="", up=0, down=0, starts_at=starts_at, nodes=list(v.nodes.values()), edges=v.edges)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
        _focus(graph, scope, workspace, v, e, inp)
        return GraphViewOut(focus=e.id, focus_name=_name(e), up=inp.up, down=inp.down,
                            nodes=list(v.nodes.values()), edges=v.edges)
    return run


def explore_get_graph(graph: GraphStore, workspace: ObjectStore) -> Operation:
    return Operation(
        name="explore_get_graph",
        version=1,
        group="Explore",
        loading="core",
        description=description("explore_get_graph"),
        input_model=GraphIn,
        output_model=GraphViewOut,
        kind="read",
        risk_tier="direct",
        audit_event="graph_viewed",
        display_hint="graph",
        output_budget=OutputBudget(limit=300),
        errors=(NamedError("no_such_entity", "No entity has that id."),),
        handler=get_graph(graph, workspace),
    )
