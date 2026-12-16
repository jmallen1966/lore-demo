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
from app.core.dispatcher import pending
from app.core.dispatcher.pending import PendingActions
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
    r.register(Operation(name="review_update_thing", version=1, group="Match", description="d", input_model=ThingIn,
                         output_model=Done, kind="write", risk_tier=tier, audit_event="thing_updated", display_hint="h",
                         handler=handler, preview=(lambda c, i: Would(would=f"set {i.entity_id} to {i.value}")) if with_preview else None))
    actions = PendingActions(work, graph)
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
    r.register(Operation(name="review_update_thing", version=1, group="Match", description="d", input_model=ThingIn,
                         output_model=Done, kind="write", risk_tier="confirm", audit_event="e", display_hint="h",
                         handler=lambda c, i: Done(entity_id=i.entity_id, value="")))
    with pytest.raises(TierNotSupported, match="not wired"):
        Dispatcher(r, InMemoryAuditSink()).run(ctx(), "review_update_thing", {"entity_id": "e1"})


def test_a_delete_proposes_with_what_it_would_remove_and_commits_as_the_person_and_shows_in_their_work():
    work, graph = InMemoryObjectStore(), InMemoryGraphStore()
    d = stack(nested_lake(), work, graph)
    person = RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="web")
    model = RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="mcp", calling_agent="assistant")
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    run = d.run(person, "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]   # the person's Load selected: direct tier, panel only
    loaded = sum(graph.count(SCOPE).values())
    assert run["status"] == "applied" and loaded > 0 and work.list("pending/") == []
    # the admin deletes preview what they would remove, and remove nothing until committed
    out = d.run(model, "admin_delete_graph", {})
    assert out["title"] == "Empty the graph" and out["preview"]["by_area"]["entities"] == loaded
    assert sum(graph.count(SCOPE).values()) == loaded
    work_list = d.run(person, "review_list_work", {})
    assert work_list["counts"]["pending"] == 1 and work_list["items"][0]["kind"] == "pending"
    assert work_list["items"][0]["title"] == "Empty the graph" and "open until" in work_list["items"][0]["detail"]
    assert d.run(RequestContext(user_id="b", roles=("administrator",), client_id="c", channel="web"), "review_list_work", {})["counts"]["pending"] == 0
    done = d.run(person, "review_approve_action", {"action_id": out["pending_action"]})
    assert done["state"] == "committed" and sum(graph.count(SCOPE).values()) == 0
    assert d.run(person, "review_list_work", {})["counts"]["pending"] == 0
    out = d.run(model, "admin_delete_loads", CMDB)
    assert out["title"] == "Delete the loads of servicenow/cmdb" and out["preview"]["by_area"]["loads"] == 1 and work.list("loads/")
    # a second approval of the mapping changes what a dataset's action is bound to: the waiting proposal goes void
    waiting = out["pending_action"]
    d.run(admin(), "mapping_update_draft", {**cmdb_mapping()})
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    with pytest.raises(OperationError) as e:
        d.run(person, "review_approve_action", {"action_id": waiting})
    assert e.value.code == "action_void" and work.list("loads/")


def test_two_approvals_at_once_run_the_operation_once():
    """Both approvals read the action before either has saved anything: the lock is what makes one of them wait."""
    import threading
    d, graph, work, audit, runs = small_stack()
    out = d.run(ctx(), "review_update_thing", {"entity_id": "e1", "value": "v"})
    gate = threading.Barrier(2, timeout=0.5)
    real_get = d.pending.get

    def get_then_wait_for_the_other(action_id):
        a = real_get(action_id)
        try:
            gate.wait()                 # without the lock both arrive here and go on together; with it, one waits
        except threading.BrokenBarrierError:
            pass
        return a
    d.pending.get = get_then_wait_for_the_other
    results = []

    def approve():
        try:
            results.append(d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})["state"])
        except OperationError as e:
            results.append(e.code)
    threads = [threading.Thread(target=approve) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(runs) == 1 and sorted(results) == ["action_decided", "committed"]


def test_the_committer_is_authorized_again_and_a_changed_operation_is_refused():
    d, graph, work, audit, runs = small_stack()
    out = d.run(ctx(), "review_update_thing", {"entity_id": "e1", "value": "v"})
    with pytest.raises(NotAuthorized):                      # the role went between asking and committing
        d.run(ctx(role="viewer"), "review_approve_action", {"action_id": out["pending_action"]})
    assert runs == [] and d.pending.get(out["pending_action"]).state == "pending"   # nothing ran; still theirs to decide
    a = d.pending.get(out["pending_action"])
    a.version = 2                                           # the operation was re-released since the proposal
    d.pending.save(a)
    from app.shared.errors import InvalidInput
    with pytest.raises(InvalidInput):
        d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})
    assert runs == []


def test_a_failed_commit_leaves_the_action_pending_for_another_try():
    d, graph, work, audit, runs = small_stack()
    op = d.registry.get("review_update_thing")

    def boom(c, i):
        raise RuntimeError("store down")
    d.registry._ops["review_update_thing"] = Operation(**{**op.__dict__, "handler": boom})
    out = d.run(ctx(), "review_update_thing", {"entity_id": "e1", "value": "v"})
    from app.shared.errors import OperationFailed
    with pytest.raises(OperationFailed):
        d.run(ctx(), "review_approve_action", {"action_id": out["pending_action"]})
    assert d.pending.get(out["pending_action"]).state == "pending"
