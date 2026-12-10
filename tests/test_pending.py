"""Pending actions: a confirm-tier call proposes and returns a preview; the person who asked commits it once, in
their own session, while nothing it touches has changed and its time has not run out. No model can commit one."""
import pytest
from pydantic import BaseModel, ConfigDict

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.registry import Operation, Registry
from app.core.schema import load
from app.core.services import pending
from app.core.services.pending import PendingActions
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError, TierNotSupported
from tests.test_onboarding import CMDB, admin, cmdb_mapping, nested_lake, stack

SCOPE = Scope("c", "all")


def ctx(user="dev-admin", role="administrator", agent=""):
    return RequestContext(user_id=user, roles=(role,), client_id="c", channel="mcp" if agent else "web", calling_agent=agent)


class ThingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str
    value: str = ""


class Done(BaseModel):
    entity_id: str
    value: str


class Would(BaseModel):
    would: str


def small_stack(tier="confirm", with_preview=False):
    """One confirm-tier operation on an entity, counting its runs, with the pending-action operations beside it."""
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    graph.upsert_entity(SCOPE, "e1", "Service", {"kind": "technical", "name": "payments-api"}, "servicenow", "k1", "r1")
    runs = []

    def handler(c, i):
        runs.append((c.user_id, i.entity_id, i.value))
        return Done(entity_id=i.entity_id, value=i.value)
    r = Registry()
    r.register(Operation(name="review_update_thing", version=1, group="Review", description="d", input_model=ThingIn,
                         output_model=Done, kind="write", risk_tier=tier, audit_event="thing_updated", display_hint="h",
                         handler=handler, preview=(lambda c, i: Would(would=f"set {i.entity_id} to {i.value}")) if with_preview else None))
    actions = PendingActions(work, graph)
    for op in pending.operations(actions):
        r.register(op)
    audit = InMemoryAuditSink()
    return Dispatcher(r, audit, actions), graph, work, audit, runs


def test_a_confirm_call_proposes_and_nothing_runs_until_the_same_person_commits_it_once():
    d, graph, work, audit, runs = small_stack()
    out = d.run(ctx(agent="assistant"), "review_update_thing", {"entity_id": "e1", "value": "x"})
    assert runs == [] and audit.records[-1].outcome == "proposed" and audit.records[-1].detail == {"action_id": out["pending_action"]}
    assert out["operation"] == "review_update_thing" and out["title"] == "review update thing"
    assert out["preview"] == {"arguments": {"entity_id": "e1", "value": "x"}, "entities": {"e1": "payments-api"}}
    assert work.get(f"pending/{out['pending_action']}.json")
    listed = d.run(ctx(), "review_list_actions", {})
    assert listed["total"] == 1 and listed["actions"][0]["action_id"] == out["pending_action"]
    done = d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})
    assert runs == [("dev-admin", "e1", "x")] and done["state"] == "committed" and done["result"] == {"entity_id": "e1", "value": "x"}
    assert [r.outcome for r in audit.records if r.operation == "review_update_thing"] == ["proposed", "committed"]
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})
    assert e.value.code == "action_decided" and runs == [("dev-admin", "e1", "x")]
    assert d.run(ctx(), "review_list_actions", {})["total"] == 0


def test_only_the_person_who_asked_decides_and_no_model_can():
    d, graph, work, audit, runs = small_stack()
    out = d.run(ctx(), "review_update_thing", {"entity_id": "e1"})
    for op in ("review_approve_action", "review_delete_action"):
        with pytest.raises(OperationError) as e:
            d.run(ctx(user="dev-other"), op, {"action_id": out["pending_action"]})
        assert e.value.code == "action_not_yours"
    for op, args in (("review_approve_action", {"action_id": out["pending_action"]}),
                     ("review_delete_action", {"action_id": out["pending_action"]}), ("review_list_actions", {})):
        with pytest.raises(NotAuthorized):
            d.run(ctx(agent="assistant"), op, args)
    assert runs == [] and work.get(f"pending/{out['pending_action']}.json")
    assert d.run(ctx(user="dev-other"), "review_list_actions", {})["total"] == 0


def test_an_action_is_void_once_its_time_runs_out_or_what_it_touches_changes():
    d, graph, work, audit, runs = small_stack()
    a = d.run(ctx(), "review_update_thing", {"entity_id": "e1"})["pending_action"]
    graph.upsert_entity(SCOPE, "e1", "Service", {"kind": "technical", "name": "payments-api", "tier": "1"}, "servicenow", "k1", "r2")
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_action", {"action_id": a})
    assert e.value.code == "action_void" and "changed" in str(e.value)
    assert pending.PendingAction.model_validate_json(work.get(f"pending/{a}.json")).why == "changed"
    b = d.run(ctx(), "review_update_thing", {"entity_id": "e1"})["pending_action"]
    record = pending.PendingAction.model_validate_json(work.get(f"pending/{b}.json"))
    record.expires_at = "20200101T000000Z"
    work.put(f"pending/{b}.json", record.model_dump_json().encode())
    assert d.run(ctx(), "review_list_actions", {})["total"] == 0           # listing marks it void on the way
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_action", {"action_id": b})
    assert e.value.code == "action_decided" and runs == []
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_action", {"action_id": "nope"})
    assert e.value.code == "no_such_action"


def test_cancelling_closes_an_action_and_the_preview_is_the_operations_own_when_it_has_one():
    d, graph, work, audit, runs = small_stack(with_preview=True)
    out = d.run(ctx(), "review_update_thing", {"entity_id": "e1", "value": "y"})
    assert out["preview"] == {"would": "set e1 to y"}
    gone = d.run(ctx(), "review_delete_action", {"action_id": out["pending_action"]})
    assert gone["state"] == "cancelled" and audit.records[-1].outcome == "ok" and audit.records[-1].operation == "review_delete_action"
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})
    assert e.value.code == "action_decided" and runs == []


def test_the_review_tier_is_still_refused_and_confirm_without_the_wiring_too():
    d, *_ = small_stack(tier="review")
    with pytest.raises(TierNotSupported, match="review tier is not built yet"):
        d.run(ctx(), "review_update_thing", {"entity_id": "e1"})
    r = Registry()
    r.register(Operation(name="review_update_thing", version=1, group="Review", description="d", input_model=ThingIn,
                         output_model=Done, kind="write", risk_tier="confirm", audit_event="e", display_hint="h",
                         handler=lambda c, i: Done(entity_id=i.entity_id, value="")))
    with pytest.raises(TierNotSupported, match="not wired"):
        Dispatcher(r, InMemoryAuditSink()).run(ctx(), "review_update_thing", {"entity_id": "e1"})


def test_the_load_run_proposes_with_the_mappings_counts_and_commits_as_the_person_and_shows_in_their_work():
    work, graph = InMemoryObjectStore(), InMemoryGraphStore()
    d = stack(nested_lake(), work, graph)
    person = RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="web")
    model = RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="mcp", calling_agent="assistant")
    with pytest.raises(OperationError) as e:
        d.run(model, "ingest_run_load", CMDB)                               # no proposal without an active mapping
    assert e.value.code == "no_such_draft" and work.list("pending/") == []
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    with pytest.raises(OperationError) as e:
        d.run(model, "ingest_run_load", CMDB)                               # nor with a mapping nobody approved
    assert e.value.code == "no_active_mapping" and work.list("pending/") == []
    previewed = d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    out = d.run(model, "ingest_run_load", CMDB)
    assert out["title"] == "Load servicenow/cmdb into the graph"
    assert out["preview"]["mapping_version"] == previewed["version"] and out["preview"]["snapshot"] == "newest"
    assert out["preview"]["entities"] == previewed["entities"] and out["preview"]["by_target"][0]["count"] == previewed["by_target"][0]["count"]
    assert graph.count(SCOPE) == {}
    work_list = d.run(person, "review_list_work", {})
    assert work_list["counts"]["pending"] == 1 and work_list["items"][0]["kind"] == "pending"
    assert work_list["items"][0]["title"] == "Load servicenow/cmdb into the graph" and "open until" in work_list["items"][0]["detail"]
    assert d.run(RequestContext(user_id="b", roles=("administrator",), client_id="c", channel="web"), "review_list_work", {})["counts"]["pending"] == 0
    run = d.run(person, "review_approve_action", {"action_id": out["pending_action"]})["result"]
    assert run["status"] == "applied" and run["started_by"] == "a" and sum(graph.count(SCOPE).values()) > 0
    assert d.run(person, "review_list_work", {})["counts"]["pending"] == 0
    # the admin delete previews count what they would remove, and remove nothing until committed
    out = d.run(model, "admin_delete_graph", {})
    assert out["title"] == "Empty the graph" and out["preview"]["by_area"]["entities"] == sum(graph.count(SCOPE).values())
    assert sum(graph.count(SCOPE).values()) > 0
    out = d.run(model, "admin_delete_loads", CMDB)
    assert out["preview"]["by_area"]["loads"] == 1 and work.list("loads/")
    # a second approval of the mapping changes what the load is bound to: a waiting load proposal goes void
    waiting = d.run(model, "ingest_run_load", CMDB)["pending_action"]
    d.run(admin(), "mapping_update_draft", {**cmdb_mapping()})
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    with pytest.raises(OperationError) as e:
        d.run(person, "review_approve_action", {"action_id": waiting})
    assert e.value.code == "action_void"
