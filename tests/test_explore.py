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
