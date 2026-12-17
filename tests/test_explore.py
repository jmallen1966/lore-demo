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
    assert d.run(viewer(), "explore_search_entities", {"query": "nothing"}) == {"query": "nothing", "total": 0, "offset": 0,
                                                                                "entities": [], "proposals": [], "pairs": []}
    page = d.run(viewer(), "explore_search_entities", {"query": "payments", "limit": 1, "offset": 1})   # the next page
    assert (page["total"], page["offset"], [e["id"] for e in page["entities"]]) == (2, 1, ["c1"])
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
    # a pair the match rules put it in that nobody has judged is on the card, a decision to make there by hand
    assert out["duplicates"] == []
    graph.upsert_entity(scope, "api2", "Service", {"kind": "technical", "name": "Payments API"}, "itsi", "k1", "r2")
    dup = d.run(viewer(), "explore_get_entity", {"entity_id": "api"})["duplicates"]
    assert [(c["rule"], c["a"]["id"], c["b"]["id"], c["b"]["sources"]) for c in dup] == [(["kind", "name"], "api", "api2", ["itsi"])]
    reviewer = RequestContext(user_id="lena", roles=("reviewer",), client_id="c", channel="t")
    d.run(reviewer, "review_reject_match", {"a_id": "api", "b_id": "api2", "reason": "decided on the card"})
    assert d.run(viewer(), "explore_get_entity", {"entity_id": "api"})["duplicates"] == []     # decided: no longer a pair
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
        ("Service", 2, [{"kind": "platform", "count": 1}, {"kind": "technical", "count": 1}], ["servicenow", "itsi"]),   # a tie: by name
        ("Contact", 1, [{"kind": "team", "count": 1}], ["servicenow"])]
    listed = d.run(viewer(), "explore_search_entities", {"query": "", "type": "Contact"})
    assert [e["name"] for e in listed["entities"]] == ["Team"]
    from app.shared.errors import InvalidInput
    with pytest.raises(InvalidInput):                           # neither text nor a type is not a search
        d.run(viewer(), "explore_search_entities", {"query": " "})


def test_the_estate_starts_at_the_highest_level_loaded_and_says_so():
    """An ITSI load alone gave technical services and signals and a blank estate (2026-12-16): the estate now starts at
    the first level, top down, with anything in it, and names it; an empty graph names nothing."""
    graph = InMemoryGraphStore(load())
    scope = Scope("c", "all")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), graph), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_graph", {})
    assert (out["starts_at"], out["nodes"], out["edges"]) == ("", [], [])
    up = lambda id, type, fields, src="itsi": graph.upsert_entity(scope, id, type, fields, src, id, "r1")   # noqa: E731
    up("ts", "Service", {"kind": "technical", "name": "payments-api", "tier": "2 - somewhat critical"})
    up("ts2", "Service", {"kind": "technical", "name": "fraud-scoring"})
    up("db", "Service", {"kind": "platform", "name": "payments-db"})
    up("host", "Service", {"kind": "infrastructure", "name": "pgsql-prod-01"})
    up("sig", "Signal", {"kind": "kpi", "name": "Error rate"})
    for t, f, to in [("DEPENDS_ON", "ts", "db"), ("DEPENDS_ON", "db", "host"), ("BELONGS_TO", "db", "ts2"), ("HAS", "ts", "sig")]:
        graph.link(scope, t, f, to, {}, "r1")
    out = d.run(viewer(), "explore_get_graph", {})
    assert out["starts_at"] == "technical services"                 # no line of business, business service or offering
    assert [(n["name"], n["role"], n["level"], n["signals"]) for n in out["nodes"]] == [
        ("payments-api", "base", 0, 1), ("fraud-scoring", "base", 0, 0), ("payments-db", "base", -1, 0)]   # a tier first; what they contain beneath
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [("BELONGS_TO", "db", "ts2", "frame")]
    up("bs", "Service", {"kind": "business", "name": "Card Acceptance"}, "servicenow")
    out = d.run(viewer(), "explore_get_graph", {})
    assert out["starts_at"] == "business services" and [n["name"] for n in out["nodes"]] == ["Card Acceptance"]
    # a focus draws its signals as a row beneath it, past the width the rest one group that opens in place; a signal in
    # focus shows what carries it above; the estate and every other node carry the count only
    up("sig2", "Signal", {"kind": "kpi", "name": "Latency"})
    graph.link(scope, "HAS", "ts", "sig2", {}, "r1")
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts"})
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [("ts", "focus", 0), ("db", "down", -1), ("host", "down", -2),
                                                                        ("sig", "signal", -1), ("sig2", "signal", -1)]
    assert ("HAS", "ts", "sig", "has") in [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]]
    assert next(n for n in out["nodes"] if n["id"] == "ts")["signals"] == 2
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "width": 1})
    assert [(n["id"], n["role"], n["members"]) for n in out["nodes"] if n["level"] == -1 and n["type"] == "Signal"] == [
        ("sig", "signal", 0), ("signals:ts", "group", 1)]
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "width": 1, "open": ["signals:ts"]})
    assert [n["id"] for n in out["nodes"] if n["type"] == "Signal"] == ["sig", "sig2"]
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "sig"})
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [("sig", "focus", 0), ("ts", "up", 1)]
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [("HAS", "ts", "sig", "has")]


def test_the_graph_view_shows_the_estate_then_a_focus_with_its_blast_radius_up_and_dependencies_down():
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
    up("mp", "Service", {"kind": "technical", "name": "Managed PostgreSQL"})
    up("j1", "Service", {"kind": "technical", "name": "recon-batch"})
    up("j2", "Service", {"kind": "technical", "name": "reporting_job"})
    up("db", "Service", {"kind": "platform", "name": "payments-db"})
    up("host", "Service", {"kind": "infrastructure", "name": "pgsql-prod-01"})
    up("team", "Contact", {"kind": "team", "name": "Payments SRE"}, "workday")
    up("sig", "Signal", {"kind": "kpi", "name": "Error rate"}, "itsi")
    for t, f, to in [("BELONGS_TO", "bs", "lob"), ("BELONGS_TO", "bs2", "lob2"), ("BELONGS_TO", "off", "bs"), ("BELONGS_TO", "db", "mp"),
                     ("DEPENDS_ON", "off", "ts"), ("DEPENDS_ON", "off", "ts2"), ("DEPENDS_ON", "ts", "ts2"), ("DEPENDS_ON", "ts", "db"),
                     ("DEPENDS_ON", "ts2", "db"), ("DEPENDS_ON", "mp", "db"), ("DEPENDS_ON", "j1", "db"), ("DEPENDS_ON", "j2", "db"),
                     ("DEPENDS_ON", "db", "host"), ("OWNED_BY", "ts", "team"), ("HAS", "ts", "sig")]:
        graph.link(scope, t, f, to, {}, "r1")
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore(), graph), InMemoryAuditSink())
    # the estate: lines of business and business services only
    out = d.run(viewer(), "explore_get_graph", {})
    assert out["focus"] == "" and out["starts_at"] == "lines of business"
    assert [(n["name"], n["role"], n["level"], n["owner"]) for n in out["nodes"]] == [
        ("Lending", "base", 0, ""), ("Payments", "base", 0, ""), ("Loans", "base", -1, ""), ("Card Acceptance", "base", -1, "")]
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [
        ("BELONGS_TO", "bs2", "lob2", "frame"), ("BELONGS_TO", "bs", "lob", "frame")]
    # a host's blast radius: the database on it, everything on the database, the offering those deliver, the business
    # service it is part of and the line of business; the delivering service's own instance is one line, not two
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "host"})
    assert (out["focus"], out["focus_name"], out["up"], out["down"]) == ("host", "pgsql-prod-01", 8, 4)
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [
        ("host", "focus", 0), ("db", "up", 1), ("ts", "up", 2), ("mp", "up", 2), ("ts2", "up", 2), ("j1", "up", 2), ("j2", "up", 2),
        ("off", "up", 3), ("bs", "up", 4), ("lob", "up", 5)]                     # payments-api first: it has a tier
    assert [(e["type"], e["from_id"], e["to_id"], e["role"]) for e in out["edges"]] == [
        ("DEPENDS_ON", "db", "host", "depends"), ("DEPENDS_ON", "ts", "ts2", "depends"), ("DEPENDS_ON", "ts", "db", "depends"),
        ("DEPENDS_ON", "mp", "db", "depends"), ("DEPENDS_ON", "ts2", "db", "depends"), ("DEPENDS_ON", "j1", "db", "depends"),
        ("DEPENDS_ON", "j2", "db", "depends"), ("BELONGS_TO", "off", "bs", "frame"), ("DEPENDS_ON", "off", "ts2", "depends"),
        ("DEPENDS_ON", "off", "ts", "depends"), ("BELONGS_TO", "bs", "lob", "frame")]
    # a business service: its line of business above, and below it the offering, the services that deliver it, the
    # database and the host, since what it contains is what it needs
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "bs"})
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [
        ("bs", "focus", 0), ("lob", "up", 1), ("off", "down", -1), ("ts", "down", -2), ("ts2", "down", -2), ("db", "down", -3), ("host", "down", -4)]
    by = {n["id"]: n for n in out["nodes"]}
    assert (by["db"]["dependents"], by["db"]["dependencies"], by["host"]["dependents"]) == (5, 1, 1)
    assert (by["ts"]["owner"], by["ts"]["signals"], by["ts"]["tier"], by["db"]["owner"]) == ("Payments SRE", 1, "2 - somewhat critical", "")
    # past the width, the rest of a kind at a level is one group; the walk still goes through its members, so the
    # offering above them is drawn, and their dependencies show on the group
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "host", "width": 2})
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [
        ("host", "focus", 0), ("db", "up", 1), ("ts", "up", 2), ("mp", "up", 2), ("up2:Service:technical", "group", 2),
        ("off", "up", 3), ("bs", "up", 4), ("lob", "up", 5)]
    group = out["nodes"][4]
    assert (group["name"], group["members"], group["names"]) == ("3 more technical services", 3, ["fraud-scoring", "recon-batch", "reporting_job"])
    assert [(e["from_id"], e["to_id"]) for e in out["edges"]] == [
        ("db", "host"), ("ts", "up2:Service:technical"), ("ts", "db"), ("mp", "db"), ("off", "bs"), ("off", "up2:Service:technical"),
        ("off", "ts"), ("bs", "lob"), ("up2:Service:technical", "db")]
    opened = d.run(viewer(), "explore_get_graph", {"entity_id": "host", "width": 2, "open": ["up2:Service:technical"]})
    assert [n["id"] for n in opened["nodes"]] == ["host", "db", "ts", "mp", "ts2", "j1", "j2", "off", "bs", "lob"]
    # the limit stops a level that would crowd the view; the counts still tell
    tight = d.run(viewer(), "explore_get_graph", {"entity_id": "host", "limit": 5})
    assert [n["id"] for n in tight["nodes"]][:2] == ["host", "db"] and "ts" not in [n["id"] for n in tight["nodes"]]
    assert {n["id"]: n["dependents"] for n in tight["nodes"]}["db"] == 5
    # a service: its offering above with the chain, its dependencies below down to the host
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "ts"})
    assert [(n["id"], n["role"], n["level"]) for n in out["nodes"]] == [
        ("ts", "focus", 0), ("off", "up", 1), ("bs", "up", 2), ("lob", "up", 3), ("ts2", "down", -1), ("db", "down", -1), ("host", "down", -2),
        ("sig", "signal", -1)]                                                   # its own signal, a row beneath
    assert [n["id"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "down": 1})["nodes"]] == ["ts", "off", "bs", "lob", "ts2", "db", "sig"]
    assert [n["id"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "ts", "up": 0})["nodes"]] == ["ts", "ts2", "db", "host", "sig"]
    # a person's confirmation shows on the node, current until something moves
    reviewer = RequestContext(user_id="lena", roles=("reviewer",), client_id="c", channel="t")
    d.run(reviewer, "review_approve_entity", {"entity_id": "ts"})
    by = {n["id"]: n for n in d.run(viewer(), "explore_get_graph", {"entity_id": "ts"})["nodes"]}
    assert (by["ts"]["confirmed"], by["ts"]["confirmed_by"], by["off"]["confirmed"]) == ("current", "lena", "") and by["ts"]["confirmed_at"]
    graph.upsert_entity(scope, "ts", "Service", {"kind": "technical", "name": "payments-api", "tier": "1 - most critical"}, "servicenow", "ts", "r1")
    assert {n["id"]: n["confirmed"] for n in d.run(viewer(), "explore_get_graph", {})["nodes"]}["bs"] == ""
    assert {n["id"]: n["confirmed"] for n in d.run(viewer(), "explore_get_graph", {"entity_id": "host"})["nodes"]}["ts"] == "lapsed"
    # a retired entity is not drawn or counted
    for id in ("lob", "lob2", "bs", "bs2", "off", "ts", "ts2", "mp", "j1", "db", "host"):
        e = graph.get_entity(scope, id)
        graph.upsert_entity(scope, id, e.type, {k: v for k, v in e.fields.items() if k in ("kind", "name", "tier")}, "servicenow", id, "r2")
    assert graph.retire(scope, "servicenow", "r2") == 1                               # reporting_job
    out = d.run(viewer(), "explore_get_graph", {"entity_id": "host"})
    assert "j2" not in [n["id"] for n in out["nodes"]] and {n["id"]: n["dependents"] for n in out["nodes"]}["db"] == 4
    with pytest.raises(OperationError) as err:
        d.run(viewer(), "explore_get_graph", {"entity_id": "nope"})
    assert err.value.code == "no_such_entity"
