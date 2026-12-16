"""The trust order per entity type: set by an administrator, shown on the schema, applied at loads and approvals."""
import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.schema import load
from app.core.dispatcher.pending import PendingActions
from app.shared.context import RequestContext
from app.shared.errors import LoreError, OperationError
from app.wiring import build_registry

SCOPE = Scope("c", "all")


def ctx(role="administrator", agent=""):
    return RequestContext(user_id=f"dev-{role}", roles=(role,), client_id="c", channel="web", calling_agent=agent)


def stack():
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    actions = PendingActions(work, graph)
    return Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph), InMemoryAuditSink(), actions), graph, work


def set_trust(d, c, args):
    """admin_update_trust as the person makes it: proposed by the call, committed by the same person in the panel."""
    out = d.run(c, "admin_update_trust", args)
    assert out["title"].startswith(("Trust ", "Remove the trust order"))
    return d.run(c, "review_approve_action", {"action_id": out["pending_action"]})["result"]


def test_an_administrator_sets_the_order_per_type_and_everyone_sees_it_on_the_schema():
    d, graph, work = stack()
    out = d.run(ctx(), "admin_get_trust", {})
    assert [r["type"] for r in out["rows"]] == list(load().entity_types) and all(r["sources"] == [] for r in out["rows"])
    out = set_trust(d, ctx(), {"type": "Service", "sources": ["ServiceNow ", "itsi"]})
    assert {r["type"]: r["sources"] for r in out["rows"]}["Service"] == ["servicenow", "itsi"]
    assert d.run(ctx("viewer"), "explore_get_schema", {})["trust"] == {"Service": ["servicenow", "itsi"]}
    assert work.get("trust.json")
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "admin_update_trust", {"type": "Thing", "sources": ["itsi"]})
    assert e.value.code == "no_such_type"
    for bad in (["itsi", "itsi"], [" "]):
        with pytest.raises(OperationError) as e:
            d.run(ctx(), "admin_update_trust", {"type": "Service", "sources": bad})
        assert e.value.code == "bad_sources"
    set_trust(d, ctx(), {"type": "Service", "sources": []})                              # an empty list removes the row
    assert d.run(ctx("viewer"), "explore_get_schema", {})["trust"] == {}
    for role in ("viewer", "editor", "reviewer"):
        with pytest.raises(LoreError):
            d.run(ctx(role), "admin_update_trust", {"type": "Service", "sources": ["itsi"]})


def test_an_approved_match_keeps_the_trusted_sources_name_and_fields():
    d, graph, work = stack()
    graph.upsert_entity(SCOPE, "p1", "Service", {"kind": "technical", "name": "Payments API", "tier": "3", "description": "Authorizes"}, "itsi", "9", "r1")
    graph.upsert_entity(SCOPE, "p2", "Service", {"kind": "technical", "name": "payments-api", "tier": "2"}, "servicenow", "1", "r2")
    set_trust(d, ctx(), {"type": "Service", "sources": ["servicenow", "itsi"]})
    p = d.run(ctx(agent="assistant"), "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "same", "reason": "same name"})
    d.run(ctx(), "review_approve_match", {"proposal_id": p["proposal_id"]})
    card = d.run(ctx(), "explore_get_entity", {"entity_id": "p1"})
    assert card["name"] == "payments-api" and card["fields"]["tier"] == "2" and card["fields"]["description"] == "Authorizes"
    assert card["source_keys"] == ["servicenow:1", "itsi:9"] and card["trust"] == ["servicenow", "itsi"]
    assert card["field_sources"] == {"kind": "servicenow", "name": "servicenow", "tier": "servicenow", "description": "itsi"}


def test_a_load_overwrites_only_from_a_more_trusted_source():
    from app.core.mapping.apply import Entity, Result
    from app.core.services.onboarding.ingest import Run, apply_load
    graph = InMemoryGraphStore(load())
    trust = {"Service": ["servicenow", "itsi"]}
    graph.upsert_entity(SCOPE, "p", "Service", {"kind": "technical", "name": "payments-api", "tier": "2"}, "servicenow", "1", "r1", trust["Service"])
    graph.upsert_entity(SCOPE, "p", "Service", {"kind": "technical", "name": "Payments API", "tier": "3", "repo": "git"}, "itsi", "9", "r2", trust["Service"])
    result = Result(rows_in={}, rejects=[], unmapped={}, relationships=[], entities=[
        Entity(target="Service/technical", key="1", fields={"kind": "technical", "name": "payments-api", "tier": "1"})])
    summary = Run(run_id="r3", source="servicenow", dataset="cmdb", snapshot="", mapping_version="v", started_by="a",
                  status="loaded", rows_in={}, entities=1, relationships=0, rejected=0, by_target={}, by_type={}, rejects=[])
    apply_load(graph, SCOPE, "servicenow", "r3", result, summary, trust)
    e = graph.get_entity(SCOPE, "p")
    assert e.fields["name"] == "payments-api" and e.fields["tier"] == "1" and e.fields["repo"] == "git"
    assert sorted(e.fields["field_sources"]) == ["kind:servicenow", "name:servicenow", "repo:itsi", "tier:servicenow"]


def test_a_later_source_joins_a_types_row_after_the_earlier_ones_and_keeps_its_place_on_a_reapproval():
    from app.core.services.trust import join_trust, placement
    work = InMemoryObjectStore()
    assert [r.sources for r in placement({}, ["Service", "Signal"], "servicenow")] == [["servicenow"], ["servicenow"]]
    join_trust(work, ["Service", "Contact"], "servicenow")
    rows = placement({"Service": ["servicenow"]}, ["Service", "Signal"], "itsi")
    assert [(r.type, r.sources) for r in rows] == [("Service", ["servicenow", "itsi"]), ("Signal", ["itsi"])]
    join_trust(work, ["Service", "Signal"], "itsi")
    join_trust(work, ["Service"], "servicenow")                                    # a new version changes nothing
    d, graph, _ = stack()
    set_trust(d, ctx(), {"type": "Service", "sources": ["itsi", "servicenow"]})   # a person reorders
    assert [r.sources for r in join_trust(work, ["Service"], "itsi")] == [["servicenow", "itsi"]]
    # the person approving may put the source first for a type, wherever it stood; other types keep the default
    rows = placement({"Service": ["servicenow", "itsi"], "Contact": ["servicenow"]}, ["Service", "Contact", "Signal"],
                     "itsi", first_for=["Service"])
    assert [(r.type, r.sources) for r in rows] == [("Service", ["itsi", "servicenow"]), ("Contact", ["servicenow", "itsi"]), ("Signal", ["itsi"])]
