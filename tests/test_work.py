"""The work list: what waits on a person across kinds, computed from where each thing lives, with dismissals as its
only state; and a person's correction, which settles a conflict and stands through later loads."""
import json

import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.schema import load
from app.core.dispatcher.pending import PendingActions
from app.core.services.onboarding.common import RejectCount
from app.core.services.onboarding.ingest import Run
from app.core.services.review import Proposal, _save
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from app.wiring import build_registry

SCOPE = Scope("c", "all")


def ctx(role="administrator", agent=""):
    return RequestContext(user_id=f"dev-{role}", roles=(role,), client_id="c", channel="web", calling_agent=agent)


def stack():
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    actions = PendingActions(work, graph)
    return Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph), InMemoryAuditSink(), actions), graph, work


def commit(d, c, name, args):
    out = d.run(c, name, args)
    return d.run(c, "review_approve_action", {"action_id": out["pending_action"]})["result"]


def load_of(work, source, dataset, run, entities, rejects=()):
    """A load as a run writes it: the records each source gave, and the run summary with its rejects by reason."""
    work.put(f"loads/{source}/{dataset}/{run}/entities.jsonl",
             "\n".join(json.dumps({"target": t, "key": k, "fields": f}) for t, k, f in entities).encode())
    summary = Run(run_id=run, source=source, dataset=dataset, snapshot="", mapping_version="v1", started_by="a",
                  status="applied", rows_in={}, entities=len(entities), relationships=0, rejected=sum(n for _, n in rejects),
                  by_target={}, by_type={}, rejects=[RejectCount(reason=r, count=n, examples=[]) for r, n in rejects])
    work.put(f"loads/{source}/{dataset}/{run}/run.json", summary.model_dump_json().encode())


def two_sources(graph, work):
    """One Service loaded from ServiceNow and ITSI, as an approved match leaves it: both give tier, they differ."""
    sn = {"kind": "technical", "name": "payments-api", "tier": "2 - somewhat critical", "lifecycle_state": "operational"}
    it = {"kind": "technical", "name": "Payments API", "tier": "1 - critical", "lifecycle_state": "operational"}
    graph.upsert_entity(SCOPE, "e1", "Service", sn, "servicenow", "ci1", "r1", ["servicenow", "itsi"])
    graph.upsert_entity(SCOPE, "e1", "Service", it, "itsi", "k1", "r2", ["servicenow", "itsi"])
    load_of(work, "servicenow", "cmdb", "r1", [("Service/technical", "ci1", sn)])
    load_of(work, "itsi", "services", "r2", [("Service/technical", "k1", it)], rejects=[("x = 9 is not routed", 2)])
    return sn, it


def test_the_list_holds_merges_confirmations_and_rejects_most_critical_first_and_a_dismissal_hides_one():
    d, graph, work = stack()
    two_sources(graph, work)
    graph.upsert_entity(SCOPE, "e2", "Service", {"kind": "technical", "name": "auth"}, "servicenow", "ci2", "r1")
    graph.upsert_entity(SCOPE, "e3", "Service", {"kind": "technical", "name": "Auth"}, "itsi", "k3", "r2")
    _save(work, Proposal(proposal_id="p1", type="Service", a_id="e2", a_name="auth", a_sources=["servicenow"], b_id="e3",
                         b_name="Auth", b_sources=["itsi"], rule=["name"], judgement="same", reason="same name",
                         judged_by="dev-administrator via assistant", status="proposed", created="20261209T100000Z"))
    out = d.run(ctx("reviewer"), "review_list_work", {})
    assert out["counts"] == {"pending": 0, "merge": 1, "fix": 0, "duplicates": 0, "orphans": 3, "conflicts": 2, "loose_ends": 0,
                             "confirm": 1, "reconfirm": 0, "rejects": 1} and out["total"] == 8
    kinds = [(i["kind"], i["subject_name"]) for i in out["items"]]
    assert kinds == [("merge", "auth"), ("orphans", "payments-api"), ("orphans", "auth"), ("orphans", "Auth"),    # nothing is linked here
                     ("conflicts", "payments-api"), ("conflicts", "payments-api"),
                     ("confirm", "payments-api"), ("rejects", "itsi/services")]                      # the tier 2 service asks to be confirmed
    merge, confirm, rejects = (next(i for i in out["items"] if i["kind"] == k) for k in ("merge", "confirm", "rejects"))
    assert merge["title"] == "Are auth and Auth the same service?" and merge["item_id"] == "merge:p1"
    assert (confirm["tier"], confirm["type"], confirm["title"]) == (2, "Service", "payments-api has not been confirmed")
    assert rejects["title"] == "2 rows of itsi/services rejected: x = 9 is not routed" and rejects["reason"] == "x = 9 is not routed"
    assert [i["kind"] for i in d.run(ctx("reviewer"), "review_list_work", {"kind": "rejects"})["items"]] == ["rejects"]
    page = d.run(ctx("reviewer"), "review_list_work", {"limit": 1, "offset": 6})                     # the next page
    assert (page["total"], page["offset"], [i["kind"] for i in page["items"]]) == (8, 6, ["confirm"])
    with pytest.raises(OperationError) as e:
        d.run(ctx("reviewer"), "review_list_work", {"kind": "conflict"})          # the trust order's pick is not work
    assert e.value.code == "invalid_input"
    # a person dismisses the confirmation ask; it stays out
    gone = d.run(ctx(), "review_delete_work", {"item_id": confirm["item_id"]})
    assert gone["by"] == "dev-administrator" and work.get("work/dismissed.json")
    assert d.run(ctx("reviewer"), "review_list_work", {"kind": "confirm"})["items"] == []
    load_of(work, "itsi", "services", "r3", [("Service/technical", "k1", {"kind": "technical", "name": "Payments API", "tier": "3 - low"})])
    assert d.run(ctx("reviewer"), "review_list_work", {})["counts"]["rejects"] == 0     # the newest run rejected nothing
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_delete_work", {"item_id": "merge:nope"})
    assert e.value.code == "no_such_item"
    with pytest.raises(NotAuthorized):                            # dismissing is a person's act, not an agent's
        d.run(ctx(agent="assistant"), "review_delete_work", {"item_id": "merge:p1"})


def test_the_list_holds_possible_duplicates_nobody_has_judged_and_confirmations_past_the_age():
    d, graph, work = stack()
    graph.upsert_entity(SCOPE, "e2", "Service", {"kind": "technical", "name": "auth", "tier": "2 - somewhat critical"}, "servicenow", "ci2", "r1")
    graph.upsert_entity(SCOPE, "e3", "Service", {"kind": "technical", "name": "Auth"}, "itsi", "k3", "r2")
    graph.upsert_entity(SCOPE, "e4", "Service", {"kind": "technical", "name": "auth"}, "itsi", "k4", "r2")
    # a pair the rules put together, that nobody has judged, is a decision; the pair from one source is not a pair
    out = d.run(ctx("reviewer"), "review_list_work", {"kind": "duplicates"})
    assert [(i["subject_name"], i["other_id"], i["title"], i["tier"]) for i in out["items"]] == [
        ("auth", "e3", "auth and Auth may be one service", 2), ("auth", "e4", "auth and auth may be one service", 2)]
    assert out["items"][0]["item_id"] == "duplicates:e2:e3" and out["items"][0]["detail"] == (
        "same kind and name, from servicenow and itsi; nobody has judged them")
    # judged by the assistant, it is a merge to decide, and no longer a duplicate
    d.run(ctx("reviewer", agent="assistant"), "review_propose_match", {"a_id": "e2", "b_id": "e3", "judgement": "same", "reason": "one name"})
    counts = d.run(ctx("reviewer"), "review_list_work", {})["counts"]
    assert (counts["duplicates"], counts["merge"]) == (1, 1)
    # a confirmation older than the confirmation age asks to be given again, even though nothing moved
    d.run(ctx("reviewer"), "review_approve_entity", {"entity_id": "e2"})
    assert d.run(ctx("reviewer"), "review_list_work", {})["counts"]["reconfirm"] == 0
    old = json.loads(work.get("confirmations/e2.json")) | {"at": "20260101T090000Z"}
    work.put("confirmations/e2.json", json.dumps(old).encode())
    items = d.run(ctx("reviewer"), "review_list_work", {"kind": "reconfirm"})["items"]
    assert len(items) == 1 and items[0]["item_id"] == "reconfirm:e2:20260101T090000Z" and items[0]["since"] == "20260101T090000Z"
    assert items[0]["title"].startswith("auth: confirmed by dev-reviewer ") and items[0]["title"].endswith(" days ago")
    assert items[0]["detail"] == "older than the confirmation age, 180 days; look again and confirm it"
    c = d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e2"})["confirmation"]
    assert c["aged"] and c["days"] > 180 and c["changed"] == []
    assert {n["id"]: n["confirmed"] for n in d.run(ctx("reviewer"), "explore_get_graph", {"entity_id": "e2"})["nodes"]}["e2"] == "lapsed"
    # a change since outranks the age: one item, the confirm kind
    graph.upsert_entity(SCOPE, "e2", "Service", {"kind": "technical", "name": "auth", "tier": "1 - critical"}, "servicenow", "ci2", "r3")
    counts = d.run(ctx("reviewer"), "review_list_work", {})["counts"]
    assert (counts["confirm"], counts["reconfirm"]) == (1, 0)
    # confirmed again now, it is current
    d.run(ctx("reviewer"), "review_approve_entity", {"entity_id": "e2"})
    counts = d.run(ctx("reviewer"), "review_list_work", {})["counts"]
    assert (counts["confirm"], counts["reconfirm"]) == (0, 0)


def test_a_persons_correction_settles_a_conflict_and_stands_through_later_loads():
    d, graph, work = stack()
    sn, it = two_sources(graph, work)
    entity = d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})
    assert {c["field"]: [(v["source"], v["value"]) for v in c["values"]] for c in entity["conflicts"]} == {
        "name": [("servicenow", "payments-api"), ("itsi", "Payments API")],
        "tier": [("servicenow", "2 - somewhat critical"), ("itsi", "1 - critical")]}
    assert all(c["current"] == "servicenow" for c in entity["conflicts"])
    done = d.run(ctx(), "review_update_field", {"entity_id": "e1", "field": "tier", "value": "1 - critical"})
    assert (done["source"], done["fields"]) == ("human", {"tier": "1 - critical"})
    entity = d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})
    assert entity["fields"]["tier"] == "1 - critical" and entity["field_sources"]["tier"] == "human"
    assert [c["field"] for c in entity["conflicts"]] == ["name"]           # settled; the name still differs
    assert "human:e1" in entity["source_keys"]
    # a later load from the most trusted source does not take the field back; a second correction keeps the first
    graph.upsert_entity(SCOPE, "e1", "Service", sn, "servicenow", "ci1", "r9", ["human", "servicenow", "itsi"])
    assert graph.get_entity(SCOPE, "e1").fields["tier"] == "1 - critical"
    d.run(ctx(), "review_update_field", {"entity_id": "e1", "field": "name", "value": "Payments API"})
    e = graph.get_entity(SCOPE, "e1")
    assert (e.fields["name"], e.fields["tier"]) == ("Payments API", "1 - critical")
    assert d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})["conflicts"] == []
    for bad, code in (({"entity_id": "nope", "field": "tier", "value": "1"}, "no_such_entity"),
                      ({"entity_id": "e1", "field": "colour", "value": "red"}, "no_such_field"),
                      ({"entity_id": "e1", "field": "kind", "value": "business"}, "no_such_field")):
        with pytest.raises(OperationError) as err:
            d.run(ctx(), "review_update_field", bad)
        assert err.value.code == code
    # the conflict row is the person's own act in the panel; a model proposes a field change with maintain_update_entity
    with pytest.raises(NotAuthorized):
        d.run(ctx(agent="assistant"), "review_update_field", {"entity_id": "e1", "field": "tier", "value": "3"})
    for role in ("viewer", "editor"):
        with pytest.raises(NotAuthorized):
            d.run(ctx(role), "review_update_field", {"entity_id": "e1", "field": "tier", "value": "3"})


def test_a_load_through_the_dispatcher_keeps_a_persons_value():
    """The order applied at a load puts human first even when the type has a trust row that names other sources."""
    from app.core.services.trust import order
    assert order({"Service": ["servicenow", "itsi"]}, "Service") == ["human", "servicenow", "itsi"]
    assert order({}, "Signal") == ["human"]


def test_a_person_confirms_an_entity_and_the_confirmation_lapses_when_it_changes():
    d, graph, work = stack()
    graph.upsert_entity(SCOPE, "e1", "Service", {"kind": "technical", "name": "payments-api", "tier": "1 - critical", "owner": "dan"},
                        "servicenow", "ci1", "r1")
    graph.upsert_entity(SCOPE, "e2", "Service", {"kind": "technical", "name": "batch-job", "tier": "4 - low"}, "servicenow", "ci2", "r1")
    graph.upsert_entity(SCOPE, "t", "Contact", {"kind": "team", "name": "Payments"}, "servicenow", "g", "r1")
    graph.link(SCOPE, "OWNED_BY", "e1", "t", {}, "r1", source="servicenow")
    assert d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})["confirmation"] is None
    # a critical service nobody has confirmed is on the list; a low one is not
    items = d.run(ctx("reviewer"), "review_list_work", {"kind": "confirm"})["items"]
    assert [(i["subject_name"], i["title"]) for i in items] == [("payments-api", "payments-api has not been confirmed")]
    done = d.run(ctx("reviewer"), "review_approve_entity", {"entity_id": "e1"})
    assert (done["by"], done["changed"]) == ("dev-reviewer", []) and work.get("confirmations/e1.json")
    e = d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})
    assert e["confirmation"]["by"] == "dev-reviewer" and e["confirmation"]["changed"] == []
    assert d.run(ctx("reviewer"), "review_list_work", {"kind": "confirm"})["items"] == []
    # a run that changes nothing keeps it; one that moves a field or a link lapses it, naming what moved
    graph.upsert_entity(SCOPE, "e1", "Service", {"kind": "technical", "name": "payments-api", "tier": "1 - critical", "owner": "dan"},
                        "servicenow", "ci1", "r2")
    assert d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})["confirmation"]["changed"] == []
    graph.upsert_entity(SCOPE, "e1", "Service", {"kind": "technical", "name": "payments-api", "tier": "2 - somewhat critical"},
                        "servicenow", "ci1", "r3")
    graph.link(SCOPE, "DEPENDS_ON", "e1", "e2", {}, "r3", source="servicenow")
    e = d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})
    assert e["confirmation"]["changed"] == ["owner", "tier", "links"]
    items = d.run(ctx("reviewer"), "review_list_work", {"kind": "confirm"})["items"]
    assert [i["title"] for i in items] == ["payments-api: changed since dev-reviewer confirmed it: owner, tier, links"]
    assert items[0]["item_id"].startswith("confirm:e1:") and not items[0]["item_id"].endswith(":new")
    d.run(ctx(), "review_approve_entity", {"entity_id": "e1"})                 # confirmed again, as it is now
    assert d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})["confirmation"]["changed"] == []
    assert d.run(ctx("reviewer"), "review_list_work", {})["counts"]["confirm"] == 0
    with pytest.raises(OperationError) as err:
        d.run(ctx(), "review_approve_entity", {"entity_id": "nope"})
    assert err.value.code == "no_such_entity"
    with pytest.raises(NotAuthorized):                            # confirming is a person's act, not an agent's
        d.run(ctx(agent="assistant"), "review_approve_entity", {"entity_id": "e1"})
    # withdrawing: the assistant proposes it at the person's word, the person commits it in the panel
    proposed = d.run(ctx(agent="assistant"), "review_delete_confirmation", {"entity_id": "e1"})
    assert proposed["title"] == "Withdraw the confirmation of payments-api" and proposed["preview"]["was_by"] == "dev-administrator"
    assert work.get("confirmations/e1.json")                                                 # nothing has changed yet
    gone = d.run(ctx(), "review_approve_action", {"action_id": proposed["pending_action"]})["result"]
    assert (gone["was_by"], gone["entity_id"]) == ("dev-administrator", "e1") and not work.get("confirmations/e1.json")
    assert d.run(ctx("reviewer"), "explore_get_entity", {"entity_id": "e1"})["confirmation"] is None
    assert d.run(ctx("reviewer"), "review_list_work", {})["counts"]["confirm"] == 1
    with pytest.raises(OperationError) as err:
        d.run(ctx(), "review_delete_confirmation", {"entity_id": "e1"})
    assert err.value.code == "not_confirmed"
    with pytest.raises(NotAuthorized):
        d.run(ctx("viewer"), "review_approve_entity", {"entity_id": "e1"})
    d.run(ctx("reviewer"), "review_approve_entity", {"entity_id": "e1"})
    assert commit(d, ctx(), "admin_delete_graph", {})["confirmations"] == 1 and not work.get("confirmations/e1.json")


def test_the_findings_and_their_judgements_wait_on_the_list_and_a_turned_down_fix_brings_the_finding_back():
    from tests.test_findings import estate
    d, graph, work = estate()
    agent = RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")
    out = d.run(ctx("reviewer"), "review_list_work", {})
    assert {k: v for k, v in out["counts"].items() if v} == {"duplicates": 1, "orphans": 1, "conflicts": 1, "loose_ends": 1, "confirm": 1}
    by = {i["kind"]: i for i in out["items"]}
    assert by["orphans"]["title"] == "payments api svc has no relationship" and by["orphans"]["item_id"] == "orphans:p2"
    assert by["orphans"]["detail"] == "a service technical from backstage; nobody has judged what it belongs to"
    assert by["conflicts"]["title"] == "payments-api: tier given differently by servicenow and itsi" and by["conflicts"]["field"] == "tier"
    assert by["conflicts"]["detail"] == "servicenow says 2 - somewhat critical; itsi says 1 - critical; servicenow's stands by the trust order"
    assert by["loose_ends"]["title"] == "payments-api: OWNED_BY to a contact the pull did not carry"
    assert by["loose_ends"]["detail"] == "key g9 in servicenow/cmdb; nobody has judged where it points"
    # judged, the orphan is a fix to decide, worded as a question
    p = d.run(agent, "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "link", "other_id": "t1", "relationship": "OWNED_BY",
                                            "direction": "out", "reason": "the team's name is in the service's name"})
    out = d.run(ctx("reviewer"), "review_list_work", {})
    assert out["counts"]["orphans"] == 0 and out["counts"]["fix"] == 1
    fix = next(i for i in out["items"] if i["kind"] == "fix")
    assert (fix["item_id"], fix["title"], fix["detail"], fix["other_id"]) == \
        (f"fix:{p['proposal_id']}", "Link payments api svc to payments team by OWNED_BY?", "the team's name is in the service's name", "t1")
    for args, title in [({"finding_id": "loose_ends:servicenow/cmdb:OWNED_BY:to:g9", "fix": "leave", "reason": "x"}, "Leave payments-api as it is?")]:
        d.run(agent, "quality_propose_fix", args)
        assert title in [i["title"] for i in d.run(ctx("reviewer"), "review_list_work", {"kind": "fix"})["items"]]
    # turned down, the proposal is rejected and the finding is back for the next pass; a dismissed finding stays out
    gone = d.run(ctx(), "review_delete_work", {"item_id": fix["item_id"]})
    assert gone["by"] == "dev-administrator"
    out = d.run(ctx("reviewer"), "review_list_work", {})
    assert out["counts"]["fix"] == 1 and out["counts"]["orphans"] == 1
    assert [f["proposal"] for f in d.run(ctx(), "quality_list_findings", {"kind": "orphans"})["findings"]] == [None]
    d.run(ctx(), "review_delete_work", {"item_id": "orphans:p2"})
    assert d.run(ctx("reviewer"), "review_list_work", {})["counts"]["orphans"] == 0
    assert d.run(ctx(), "quality_list_findings", {"kind": "orphans"})["total"] == 0
    with pytest.raises(OperationError) as e:
        d.run(ctx("reviewer"), "review_list_work", {"kind": "conflict"})          # the kind is conflicts, as the findings name it
    assert e.value.code == "invalid_input"


def test_the_merges_are_one_row_per_thing_and_one_approval_joins_every_sources_record():
    d, graph, work = stack()
    for id, name, source in [("e1", "payments-db", "servicenow"), ("e2", "payments-db (Postgres)", "itsi"), ("e3", "payments-db", "pagerduty"),
                             ("e4", "ledger-db-1", "servicenow"), ("e5", "Ledger DB", "itsi")]:
        graph.upsert_entity(SCOPE, id, "Service", {"kind": "technical", "name": name}, source, id, "r1")
    names = {"e1": "payments-db", "e2": "payments-db (Postgres)", "e3": "payments-db", "e4": "ledger-db-1", "e5": "Ledger DB"}
    mk = lambda pid, a, b, j: _save(work, Proposal(proposal_id=pid, type="Service", a_id=a, a_name=names[a],
                                                   a_sources=[a], b_id=b, b_name=names[b], b_sources=[b],
                                                   rule=["kind", "name"], judgement=j, reason=f"{a} is {b}", judged_by="x", status="proposed",
                                                   created=f"2026121{pid[-1]}T000000Z"))
    for pid, a, b, j in [("p1", "e1", "e2", "same"), ("p2", "e2", "e3", "same"), ("p3", "e4", "e5", "different")]:
        mk(pid, a, b, j)
    out = d.run(ctx("reviewer"), "review_list_work", {"kind": "merge"})
    assert out["total"] == 2
    group, single = out["items"]
    assert group["item_id"] == "merge:p1+p2" and group["title"] == "Are payments-db and payments-db (Postgres) one service, from e1, e2, e3?"
    assert group["detail"] == "e1 is e2; e2 is e3" and group["other_id"] == ""
    assert single["item_id"] == "merge:p3" and single["title"] == "Are ledger-db-1 and Ledger DB the same service?" and single["other_id"] == "e5"
    # one approval: the records join the entity whose source stands highest in the trust order, and every proposal is approved
    work.put("trust.json", json.dumps({"Service": ["itsi", "servicenow", "pagerduty"]}).encode())
    done = d.run(ctx(), "review_approve_group", {"proposal_ids": ["p1", "p2"]})
    assert (done["kept_id"], done["kept_name"], done["merged"]) == ("e2", "payments-db (Postgres)", ["e1", "e3"])
    assert [p["status"] for p in done["proposals"]] == ["approved", "approved"]
    kept = d.run(ctx(), "explore_get_entity", {"entity_id": "e2"})
    assert sorted(kept["source_keys"]) == ["itsi:e2", "pagerduty:e3", "servicenow:e1"] and graph.get_entity(SCOPE, "e1") is None
    assert [i["item_id"] for i in d.run(ctx("reviewer"), "review_list_work", {"kind": "merge"})["items"]] == ["merge:p3"]
    # what is refused: a group that is not one thing, a decided proposal, an agent
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_group", {"proposal_ids": ["p1"]})
    assert e.value.code == "already_decided"
    mk("p4", "e4", "e5", "same")
    mk("p5", "e2", "e3", "same")       # e3 is gone, so p5 names a merged entity
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_group", {"proposal_ids": ["p4", "p5"]})
    assert e.value.code == "not_one_group"
    with pytest.raises(NotAuthorized):
        d.run(ctx(agent="assistant"), "review_approve_group", {"proposal_ids": ["p4"]})
