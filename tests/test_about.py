"""explore_get_about: what Lore is, with live numbers; every role may read it."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.schema import load
from app.core.services.about import ASKS, HEADLINE
from app.shared.context import RequestContext
from app.wiring import build_registry


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def test_an_empty_lore_says_so_with_zeros_and_no_sources():
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_about", {})
    assert out["headline"] == HEADLINE and out["asks"] == ASKS and out["sources"] == [] and out["last_load"] == ""
    assert [(h["what"], h["count"]) for h in out["holds"]] == [("systems and services", 0), ("teams and people", 0),
                                                                ("incidents", 0), ("runbooks", 0), ("lessons", 0)]
    assert out["waiting"] == 0 and out["decides"].startswith("The assistant finds and proposes")


def test_the_numbers_are_live_from_the_graph_the_lake_and_the_workspace():
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    graph.upsert_entity(scope, "s1", "Service", {"kind": "business", "name": "Payments"}, "servicenow", "1", "r1")
    graph.upsert_entity(scope, "s2", "Service", {"kind": "technical", "name": "Payments API"}, "itsi", "2", "r1")
    graph.upsert_entity(scope, "c1", "Contact", {"kind": "team", "name": "Payments Team"}, "servicenow", "3", "r1")
    graph.upsert_entity(scope, "t1", "Trigger", {"name": "Database connections exhausted", "problem": "x"}, "procedure", "t1", "r1")
    graph.upsert_entity(scope, "k1", "Knowledge", {"kind": "lesson", "about": "t1", "text": "check the pool first"}, "procedure", "k1", "r1")
    lake = InMemoryObjectStore(read_only=False)
    lake.put("servicenow/incidents/INC0010001.json", b"{}")
    lake.put("servicenow/incidents/INC0010002.json", b"{}")
    lake.put("itsi/episodes/e1.json", b"{}")
    lake.put("workday/workers/w1.json", b"{}")
    work = InMemoryObjectStore()
    work.put("loads/servicenow/cmdb/2026-12-15T09-02-00Z/run.json", b"{}")
    work.put("loads/servicenow/cmdb/2026-12-14T09-02-00Z/run.json", b"{}")
    d = Dispatcher(build_registry(lake, work, graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_about", {})
    holds = {h["what"]: h for h in out["holds"]}
    assert holds["systems and services"]["count"] == 2 and holds["systems and services"]["detail"] == "from 2 sources"
    assert holds["teams and people"]["count"] == 1 and holds["incidents"]["count"] == 2
    assert holds["runbooks"]["count"] == 1 and holds["lessons"]["count"] == 1
    assert out["last_load"] == "2026-12-15T09-02-00Z"
    assert [(s["name"], s["loaded"]) for s in out["sources"]] == [("itsi", ""), ("servicenow", "2026-12-15T09-02-00Z"),
                                                               ("workday", "")]
    assert all(s["gives"] != "records" for s in out["sources"]), "every lake source has a plain line on what it gives"
    assert out["sources"][1]["gives"].startswith("systems")
