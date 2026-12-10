"""explore_search_entities: every role may search; the result carries the paired source keys and names."""
import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.schema import load
from app.shared.context import RequestContext
from app.shared.errors import OperationError
from app.wiring import build_registry


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def test_a_viewer_searches_and_sees_paired_sources():
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    graph.upsert_entity(scope, "p1", "Service", {"kind": "business", "name": "Payments"}, "servicenow", "1234567", "r1")
    graph.upsert_entity(scope, "p1", "Service", {"kind": "business", "name": "Payments"}, "itsi", "tfgrg", "r2")
    graph.upsert_entity(scope, "c1", "Contact", {"kind": "team", "name": "Payments Team"}, "workday", "w-77", "r2")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_search_entities", {"query": "payments"})
    assert out["total"] == 2 and [e["name"] for e in out["entities"]] == ["Payments", "Payments Team"]
    assert out["entities"][0] == {"id": "p1", "type": "Service", "kind": "business", "name": "Payments", "status": "active",
                                  "source_keys": ["servicenow:1234567", "itsi:tfgrg"], "source_names": ["Payments", "Payments"],
                                  "links": 0}
    assert out["proposals"] == [] and out["pairs"] == []                      # a Service and a Contact never pair
    assert [e["id"] for e in d.run(viewer(), "explore_search_entities", {"query": "pay", "type": "Contact"})["entities"]] == ["c1"]
    assert d.run(viewer(), "explore_search_entities", {"query": "tfgrg"})["entities"][0]["id"] == "p1"
    assert d.run(viewer(), "explore_search_entities", {"query": "nothing"}) == {"query": "nothing", "total": 0, "entities": [],
                                                                                "proposals": [], "pairs": []}
    with pytest.raises(OperationError) as e:
        d.run(viewer(), "explore_search_entities", {"query": "pay", "type": "Thing"})
    assert e.value.code == "no_such_type" and "Service" in str(e.value)


def test_get_entity_returns_every_field_and_both_directions_of_relationships():
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    graph.upsert_entity(scope, "api", "Service", {"kind": "technical", "name": "payments-api", "description": "Public API"},
                        "servicenow", "1", "r1")
    graph.upsert_entity(scope, "db", "Service", {"kind": "technical", "name": "payments-db"}, "servicenow", "2", "r1")
    graph.upsert_entity(scope, "team", "Contact", {"kind": "team", "name": "Payments Team"}, "workday", "t1", "r1")
    graph.link(scope, "DEPENDS_ON", "api", "db", {}, "r1")
    graph.link(scope, "OWNED_BY", "api", "team", {"role": "accountable"}, "r1")
    graph.link(scope, "OWNED_BY", "db", "team", {}, "r1")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_entity", {"entity_id": "api"})
    assert (out["name"], out["type"], out["kind"], out["status"], out["last_seen_run"]) == ("payments-api", "Service", "technical", "active", "r1")
    assert out["source_keys"] == ["servicenow:1"] and out["fields"] == {"description": "Public API"}
    assert out["field_sources"] == {"kind": "servicenow", "name": "servicenow", "description": "servicenow"}
    assert out["missing"] == ["lifecycle_state", "tier", "last_deployed_at", "repo"]      # the schema's technical service
    assert out["relationships"] == [
        {"type": "DEPENDS_ON", "direction": "out", "other_id": "db", "other_type": "Service", "other_name": "payments-db",
         "other_sources": ["servicenow"], "sources": [], "properties": {}},
        {"type": "OWNED_BY", "direction": "out", "other_id": "team", "other_type": "Contact", "other_name": "Payments Team",
         "other_sources": ["workday"], "sources": [], "properties": {"role": "accountable"}}]
    team = d.run(viewer(), "explore_get_entity", {"entity_id": "team"})
    assert [(r["direction"], r["other_name"]) for r in team["relationships"]] == [("in", "payments-api"), ("in", "payments-db")]
    with pytest.raises(OperationError) as e:
        d.run(viewer(), "explore_get_entity", {"entity_id": "nope"})
    assert e.value.code == "no_such_entity"


def test_a_search_names_the_look_alikes_nobody_has_judged_and_the_proposals_waiting():
    from app.shared.context import RequestContext as Ctx
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    graph.upsert_entity(scope, "p1", "Service", {"kind": "technical", "name": "payments-api"}, "servicenow", "1", "r1")
    graph.upsert_entity(scope, "p2", "Service", {"kind": "technical", "name": "Payments API"}, "itsi", "9", "r2")
    graph.upsert_entity(scope, "p3", "Service", {"kind": "business", "name": "Payments API"}, "itsi", "8", "r2")
    graph.upsert_entity(scope, "db", "Service", {"kind": "technical", "name": "payments-db"}, "servicenow", "2", "r1")
    graph.link(scope, "DEPENDS_ON", "p1", "db", {}, "r1", source="servicenow")
    work = InMemoryObjectStore()
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_search_entities", {"query": "payments"})
    assert {e["id"]: e["links"] for e in out["entities"]} == {"p1": 1, "p2": 0, "p3": 0, "db": 1}
    assert out["pairs"] == [{"a_id": "p1", "b_id": "p2", "rule": ["kind", "name"]}]        # p3 differs in kind
    admin = Ctx(user_id="a", roles=("administrator",), client_id="c", channel="t", calling_agent="assistant")
    p = d.run(admin, "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "same", "reason": "same name and kind"})
    out = d.run(viewer(), "explore_search_entities", {"query": "payments"})
    assert out["pairs"] == [] and [x["proposal_id"] for x in out["proposals"]] == [p["proposal_id"]]


def test_the_graph_is_counted_by_type_kind_and_source_and_a_type_can_be_listed_without_a_query():
    graph, work, scope = InMemoryGraphStore(load()), InMemoryObjectStore(), Scope("c", "all")
    graph.upsert_entity(scope, "a", "Service", {"kind": "technical", "name": "api"}, "servicenow", "1", "r1")
    graph.upsert_entity(scope, "a", "Service", {"kind": "technical", "name": "API"}, "itsi", "k1", "r2")
    graph.upsert_entity(scope, "b", "Service", {"kind": "platform", "name": "db"}, "servicenow", "2", "r1")
    graph.upsert_entity(scope, "t", "Contact", {"kind": "team", "name": "Team"}, "servicenow", "g", "r1")
    work.put("loads/servicenow/cmdb/r1/run.json", b"{}")
    work.put("loads/itsi/services/r2/run.json", b"{}")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_count_entities", {})
    assert (out["entities"], out["last_load"]) == (3, "r2")
    assert [(t["type"], t["count"], t["kinds"], t["sources"]) for t in out["types"]] == [
        ("Service", 2, [{"kind": "technical", "count": 1}, {"kind": "platform", "count": 1}], ["servicenow", "itsi"]),
        ("Contact", 1, [{"kind": "team", "count": 1}], ["servicenow"])]
    listed = d.run(viewer(), "explore_search_entities", {"query": "", "type": "Contact"})
    assert [e["name"] for e in listed["entities"]] == ["Team"]
    from app.shared.errors import InvalidInput
    with pytest.raises(InvalidInput):                           # neither text nor a type is not a search
        d.run(viewer(), "explore_search_entities", {"query": " "})


def test_the_graph_view_shows_the_estate_then_a_focus_with_its_chain_up_and_a_lens_never_past_the_limit():
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    up = lambda id, type, fields, src="servicenow": graph.upsert_entity(scope, id, type, fields, src, id, "r1")   # noqa: E731
    up("lob", "LineOfBusiness", {"name": "Payments"})
    up("lob2", "LineOfBusiness", {"name": "Lending"})
    up("bs", "Service", {"kind": "business", "name": "Card Acceptance"})
    up("bs2", "Service", {"kind": "business", "name": "Loans"})
    up("off", "Service", {"kind": "offering", "name": "Card Acceptance - Online"})
    up("ts", "Service", {"kind": "technical", "name": "payments-api", "tier": "2 - somewhat critical"})
    up("ts2", "Service", {"kind": "technical", "name": "fraud-scoring"})
    up("db", "Service", {"kind": "platform", "name": "payments-db"})
    up("old", "Service", {"kind": "platform", "name": "old-db"})
    up("host", "Service", {"kind": "infrastructure", "name": "pgsql-prod-01"})
    up("team", "Contact", {"kind": "team", "name": "Payments SRE"}, "workday")
    up("sig", "Signal", {"kind": "kpi", "name": "Error rate"}, "itsi")
    for t, f, to in [("BELONGS_TO", "bs", "lob"), ("BELONGS_TO", "bs2", "lob2"), ("BELONGS_TO", "ts", "bs"), ("BELONGS_TO", "ts2", "bs"),
                     ("BELONGS_TO", "db", "ts"), ("BELONGS_TO", "old", "ts"), ("DEPENDS_ON", "ts", "ts2"), ("DEPENDS_ON", "ts", "db"),
                     ("DEPENDS_ON", "ts2", "db"), ("DEPENDS_ON", "db", "host"), ("OWNED_BY", "ts", "team"), ("HAS", "ts", "sig"),
                     ("BELONGS_TO", "off", "bs"), ("DEPENDS_ON", "off", "ts")]:   # the offering runs on payments-api
        graph.link(scope, t, f, to, {}, "r1")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), graph), InMemoryAuditSink())
    # the estate: lines of business, then business services since they fit, then counts since the next level would not
    out = d.run(viewer(), "explore_get_graph", {"limit": 5})
    assert out["focus"] == "" and [(n["name"], n["role"], n["below"]) for n in out["nodes"]] == [
        ("Lending", "base", 0), ("Payments", "base", 0), ("Loans", "base", 0), ("Card Acceptance", "base", 3)]
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [
        ("BELONGS_TO", "bs2", "lob2", "frame"), ("BELONGS_TO", "bs", "lob", "frame")]
    # a focus: its chain up, its children with counts beneath, and the limit on the children
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts"})
    assert (out["focus"], out["focus_name"], out["lens"]) == ("ts", "payments-api", "contains")
    assert [(n["id"], n["role"], n["below"], n["more"]) for n in out["nodes"]] == [
        ("ts", "focus", 0, 0), ("bs", "up", 0, 0), ("off", "up", 0, 0), ("lob", "up", 0, 0), ("old", "down", 0, 0), ("db", "down", 0, 0)]
    assert out["nodes"][0]["tier"] == "2 - somewhat critical" and out["nodes"][0]["kind"] == "technical"
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [
        ("BELONGS_TO", "ts", "bs", "frame"), ("DEPENDS_ON", "off", "ts", "frame"),        # up through the offering too
        ("BELONGS_TO", "bs", "lob", "frame"), ("BELONGS_TO", "off", "bs", "frame"),
        ("BELONGS_TO", "old", "ts", "frame"), ("BELONGS_TO", "db", "ts", "frame")]
    tight = d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "limit": 5})
    assert [n["id"] for n in tight["nodes"]] == ["ts", "bs", "off", "lob", "old"] and tight["nodes"][0]["more"] == 1
    tighter = d.run(viewer(), "explore_get_graph", {"entity_id": "bs", "limit": 5})
    assert [(n["id"], n["role"], n["below"]) for n in tighter["nodes"]] == [
        ("bs", "focus", 0), ("lob", "up", 0), ("off", "down", 1), ("ts2", "down", 0), ("ts", "down", 2)]
    # depends: the chain, what depends on the focus, and what it depends on down the layers, with every dependency
    # among the drawn nodes, so the platform sits under the service that uses it and the host under the platform
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "lens": "depends"})
    assert [(n["id"], n["role"]) for n in out["nodes"]] == [("ts", "focus"), ("bs", "up"), ("off", "up"), ("lob", "up"),
                                                            ("ts2", "lens"), ("db", "lens"), ("host", "lens")]
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]][4:] == [
        ("DEPENDS_ON", "ts", "ts2", "lens"), ("DEPENDS_ON", "ts", "db", "lens"), ("DEPENDS_ON", "ts2", "db", "lens"),
        ("DEPENDS_ON", "db", "host", "lens")]
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts2", "lens": "depends"})
    assert [(e["type"], e["from_id"], e["to_id"]) for e in out["edges"]][2:] == [
        ("DEPENDS_ON", "ts2", "db"), ("DEPENDS_ON", "ts", "ts2"), ("DEPENDS_ON", "db", "host")]      # what depends on it too
    tight = d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "lens": "depends", "limit": 6})
    assert [(n["id"], n["below"], n["more"]) for n in tight["nodes"]] == [
        ("ts", 0, 0), ("bs", 0, 0), ("off", 0, 0), ("lob", 0, 0), ("ts2", 0, 0), ("db", 1, 0)]     # the host would crowd it
    assert [n["id"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "lens": "owns"})["nodes"]][4:] == ["team"]
    assert [n["id"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "lens": "signals"})["nodes"]][4:] == ["sig"]
    # a retired child is not drawn or counted
    for id in ("lob", "lob2", "bs", "bs2", "off", "ts", "ts2", "db", "host"):
        e = graph.get_entity(scope, id)
        graph.upsert_entity(scope, id, e.type, {k: v for k, v in e.fields.items() if k in ("kind", "name", "tier")}, "servicenow", id, "r2")
    assert graph.retire(scope, "servicenow", "r2") == 1                               # old-db
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts"})
    assert [n["id"] for n in out["nodes"]] == ["ts", "bs", "off", "lob", "db"]
    assert [n["below"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "bs"})["nodes"]][-1] == 1
    with pytest.raises(OperationError) as err:
        d.run(viewer(), "explore_get_graph", {"entity_id": "nope"})
    assert err.value.code == "no_such_entity"
    with pytest.raises(OperationError) as err:
        d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "lens": "everything"})
    assert err.value.code == "invalid_input"
