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
                                  "source_keys": ["servicenow:1234567", "itsi:tfgrg"], "source_names": ["Payments", "Payments"]}
    assert [e["id"] for e in d.run(viewer(), "explore_search_entities", {"query": "pay", "type": "Contact"})["entities"]] == ["c1"]
    assert d.run(viewer(), "explore_search_entities", {"query": "tfgrg"})["entities"][0]["id"] == "p1"
    assert d.run(viewer(), "explore_search_entities", {"query": "nothing"}) == {"query": "nothing", "total": 0, "entities": []}
    with pytest.raises(OperationError) as e:
        d.run(viewer(), "explore_search_entities", {"query": "pay", "type": "Thing"})
    assert e.value.code == "no_such_type" and "Service" in str(e.value)
