"""explore_get_graph: a controlled picture of the graph for the canvas, never too many nodes.

The frame is containment: BELONGS_TO, as a line of business holds business services, an offering belongs to its
business service, and a technical service holds the platforms, applications and machines that deliver it; and the
one step a CMDB models the other way round, a business service or offering DEPENDS_ON the technical services that
deliver it, which the frame reads as those services sitting beneath it. Without a
focus the view is the estate: the lines of business, then each level below while the whole stays under the limit,
with counts on the last level for what is beneath. With a focus the view is its chain up to the line of business
(always, it is one path), and through a lens: its children one level down with counts (contains), what it depends
on, level by level down the dependency layers while the view stays under the limit, and what depends on it
(depends), who owns it (owns), or its signals (signals). Clicking a node moves the focus, which is how a person drills
up and down a level at a time.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ...shared.context import RequestContext
from ...shared.errors import OperationError
from ..ports.graph import EntityRecord, GraphStore, Link, Scope
from ..registry import NamedError, Operation

CONTAINS = "BELONGS_TO"
DELIVERS = "DEPENDS_ON"              # from a business service or offering down to what delivers it
FRAME = (CONTAINS, DELIVERS)
BUSINESS = ("business", "offering")
LENSES = {"contains": FRAME, "depends": ("DEPENDS_ON",), "owns": ("OWNED_BY",), "signals": ("HAS",)}
UP = 6                      # levels of containment walked up at most; the chain is one path, so this is cheap
DOWN = 4                    # levels of dependencies walked down at most: technical to technical, platform, infrastructure
SCAN = 100_000


class GraphIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(default="", description="The entity in focus; blank for the estate: lines of business "
                                                   "and business services.")
    lens: str = Field(default="contains", description="What to show around the focus: contains (one level down, "
                                                      "the default), depends (what it depends on, down the layers, and "
                                                      "what depends on it), owns or signals. Ignored without a focus.")
    limit: int = Field(default=40, ge=5, le=200, description="At most this many nodes.")


class Node(BaseModel):
    id: str
    type: str
    kind: str
    name: str
    tier: str = ""
    role: str                       # focus, up (the chain above it), down (one level below), base (the estate), lens
    below: int = 0                  # entities beneath it that are not drawn
    more: int = 0                   # of its own children or lens neighbours, how many the limit left out


class Edge(BaseModel):
    type: str
    from_id: str
    to_id: str
    role: str                       # frame: a containment step, drawn parent above child (BELONGS_TO: the parent is the
                                    # to end; DEPENDS_ON: the from end); lens: as the relationship runs, with its name


class GraphViewOut(BaseModel):
    focus: str                      # the focus id, blank for the estate
    focus_name: str
    lens: str
    nodes: list[Node]
    edges: list[Edge]


def _node(e: EntityRecord, role: str) -> Node:
    f = e.fields
    return Node(id=e.id, type=e.type, kind=str(f.get("kind", "")), name=str(f.get("name", "")), tier=str(f.get("tier", "")),
                role=role)


def _active(l: Link) -> bool:
    return l.other.fields.get("status", "active") == "active"


def _business(e: EntityRecord) -> bool:
    return e.type == "Service" and e.fields.get("kind") in BUSINESS


def _below(parent: EntityRecord, l: Link) -> bool:
    """Whether the link puts its far end one level beneath the entity in the frame."""
    if l.type == CONTAINS:
        return l.direction == "in"
    return l.direction == "out" and _business(parent) and l.other.type == "Service" and not _business(l.other)


def _above(child: EntityRecord, l: Link) -> bool:
    if l.type == CONTAINS:
        return l.direction == "out"
    return l.direction == "in" and _business(l.other) and child.type == "Service" and not _business(child)


def _frame(graph: GraphStore, scope: Scope, of: list[EntityRecord], down: bool) -> dict[str, list[tuple[Link, EntityRecord]]]:
    """Each entity's frame links one level down (its children) or up (its parents), with the far end, by name."""
    out = {}
    links = graph.links(scope, [e.id for e in of], types=FRAME)
    for e in of:
        mine = [l for l in links.get(e.id, []) if _active(l) and (_below(e, l) if down else _above(e, l))]
        out[e.id] = sorted(((l, l.other) for l in mine), key=lambda x: str(x[1].fields.get("name", "")))
    return out


def _children(graph: GraphStore, scope: Scope, of: list[EntityRecord]) -> dict[str, list[tuple[Link, EntityRecord]]]:
    return _frame(graph, scope, of, down=True)


class _View:
    def __init__(self, limit: int):
        self.limit = limit
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []

    def add(self, e: EntityRecord, role: str) -> Node:
        if e.id not in self.nodes:
            self.nodes[e.id] = _node(e, role)
        return self.nodes[e.id]

    def edge(self, type: str, from_id: str, to_id: str, role: str) -> None:
        if not any(x.type == type and x.from_id == from_id and x.to_id == to_id for x in self.edges):
            self.edges.append(Edge(type=type, from_id=from_id, to_id=to_id, role=role))

    def frame_edge(self, e: EntityRecord, l: Link) -> None:
        self.edge(l.type, *((e.id, l.other.id) if l.direction == "out" else (l.other.id, e.id)), "frame")

    def lens_edge(self, e: EntityRecord, l: Link) -> None:
        self.edge(l.type, *((e.id, l.other.id) if l.direction == "out" else (l.other.id, e.id)), "lens")

    def room(self) -> int:
        return self.limit - len(self.nodes)

    def counts_below(self, graph: GraphStore, scope: Scope, of: list[EntityRecord]) -> None:
        for id, kids in _children(graph, scope, of).items():
            self.nodes[id].below = len(kids)


def _estate(graph: GraphStore, scope: Scope, v: _View) -> None:
    _, lobs = graph.search(scope, "", type="LineOfBusiness", limit=SCAN)
    level = sorted(lobs, key=lambda e: str(e.fields.get("name", "")))
    if not level:                                                   # no lines of business loaded: business services
        _, services = graph.search(scope, "", type="Service", limit=SCAN)
        level = sorted((e for e in services if e.fields.get("kind") == "business"), key=lambda e: str(e.fields.get("name", "")))
    for e in level[: v.limit]:
        v.add(e, "base")
    while level:
        kids = _children(graph, scope, level)
        next_level = list({k.id: k for e in level for _, k in kids.get(e.id, [])}.values())
        if not next_level or len([k for k in next_level if k.id not in v.nodes]) > v.room():
            for e in level:                                         # the next level would crowd it: counts instead
                v.nodes[e.id].below = len(kids.get(e.id, []))
            return
        for e in level:
            for l, k in kids.get(e.id, []):
                v.add(k, "base")
                v.frame_edge(e, l)
        level = next_level


def _focus(graph: GraphStore, scope: Scope, v: _View, e: EntityRecord, lens: str) -> None:
    focus = v.add(e, "focus")
    level = [e]                                                     # up: the chain to the line of business, which may
    for _ in range(UP):                                             # fan where several offerings run on one service
        parents = _frame(graph, scope, level, down=False)
        above = []
        for c in level:
            for l, pa in parents.get(c.id, []):
                if pa.id not in v.nodes and v.room() <= 0:
                    continue
                if pa.id not in v.nodes:
                    above.append(pa)
                v.add(pa, "up")
                v.frame_edge(c, l)
        if not above:
            break
        level = above
    if lens == "contains":
        kids = _children(graph, scope, [e]).get(e.id, [])
        shown = kids[: max(v.room(), 0)]
        focus.more = len(kids) - len(shown)
        for l, k in shown:
            v.add(k, "down")
            v.frame_edge(e, l)
        v.counts_below(graph, scope, [k for _, k in shown])
        return
    shown = []
    for l in (l for l in graph.links(scope, [e.id], types=LENSES[lens]).get(e.id, []) if _active(l)):
        if l.other.id in v.nodes or v.room() > 0:
            v.add(l.other, "lens")
            v.lens_edge(e, l)
            shown.append(l)
        else:
            focus.more += 1
    if lens == "depends":
        _dependencies(graph, scope, v, [l.other for l in shown if l.direction == "out"])


def _dependencies(graph: GraphStore, scope: Scope, v: _View, level: list[EntityRecord]) -> None:
    """Down the dependency layers from what the focus depends on: each level's own dependencies, while they fit, with
    every dependency among the drawn nodes drawn, so a chain such as an application on a platform on its hosts
    reads as one. The level that would crowd the view gets counts of what is beneath instead."""
    for _ in range(DOWN):
        links = graph.links(scope, [e.id for e in level], types=("DEPENDS_ON",))
        deps = {e.id: sorted((l for l in links.get(e.id, []) if l.direction == "out" and _active(l)),
                             key=lambda l: str(l.other.fields.get("name", ""))) for e in level}
        new = list({l.other.id: l.other for e in level for l in deps[e.id] if l.other.id not in v.nodes}.values())
        if len(new) > v.room():
            for e in level:
                v.nodes[e.id].below = len([l for l in deps[e.id] if l.other.id not in v.nodes])
            return
        for e in level:
            for l in deps[e.id]:
                v.add(l.other, "lens")
                v.lens_edge(e, l)
        if not new:
            return
        level = new


def get_graph(graph: GraphStore):
    def run(ctx: RequestContext, inp: GraphIn) -> GraphViewOut:
        scope = Scope(ctx.client_id, ctx.scope)
        if inp.lens not in LENSES:
            raise OperationError("invalid_input", f"The lens is not one of {', '.join(LENSES)}.")
        v = _View(inp.limit)
        if not inp.entity_id:
            _estate(graph, scope, v)
            return GraphViewOut(focus="", focus_name="", lens="contains", nodes=list(v.nodes.values()), edges=v.edges)
        e = graph.get_entity(scope, inp.entity_id)
        if e is None:
            raise OperationError("no_such_entity", f"No entity {inp.entity_id} in the graph; search for it first.")
        _focus(graph, scope, v, e, inp.lens)
        return GraphViewOut(focus=e.id, focus_name=str(e.fields.get("name", "")), lens=inp.lens,
                            nodes=list(v.nodes.values()), edges=v.edges)
    return run


def explore_get_graph(graph: GraphStore) -> Operation:
    return Operation(
        name="explore_get_graph",
        version=1,
        group="Explore",
        description=("A picture of the graph for the canvas, kept small. Without an entity: the estate, lines of "
                     "business and business services, with counts of what sits beneath. With an entity: its chain up "
                     "to the line of business and, by lens, what it contains one level down (contains), what it "
                     "depends on down the layers, technical services, platforms, infrastructure, and what depends on "
                     "it (depends), who owns it (owns), or its signals (signals). Use "
                     "when the user asks to see the graph, the map, where something sits, what is under it, or what "
                     "depends on it. The person then drills by clicking nodes. Reads the graph."),
        input_model=GraphIn,
        output_model=GraphViewOut,
        kind="read",
        risk_tier="direct",
        audit_event="graph_viewed",
        display_hint="graph",
        errors=(NamedError("no_such_entity", "No entity has that id."),
                NamedError("invalid_input", "The lens is not contains, depends, owns or signals.")),
        handler=get_graph(graph),
    )
