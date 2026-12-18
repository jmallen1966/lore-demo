import pytest
from pydantic import BaseModel, ConfigDict

from app.adapters.fakes.audit import FailingAuditSink, InMemoryAuditSink
from app.core.dispatcher import Dispatcher
from app.core.registry import ROLES, Operation, Registry
from app.shared.context import RequestContext
from app.shared.errors import (AuditFailed, InvalidContext, InvalidInput, NotAuthorized, OperationFailed,
                               TierNotSupported, UnknownOperation, OperationError)
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.adapters.fakes.graph import InMemoryGraphStore
from app.core.dispatcher.pending import PendingActions
from app.core.schema import load
from app.wiring import build_registry


def ctx(*roles, user="u1"):
    return RequestContext(user_id=user, roles=roles, client_id="c1", channel="test", calling_agent="t",
                          trace_id="tr")


class EntityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str


class Out(BaseModel):
    ok: bool = True


def op(name, group="Explore", kind="read", tier="direct", handler=None, input_model=EntityIn, **more):
    return Operation(name=name, version=1, group=group, description="d", input_model=input_model,
                     output_model=Out, kind=kind, risk_tier=tier, audit_event="e", display_hint="h",
                     handler=handler or (lambda c, i: Out()), **more)


def test_role_matrix_every_role_against_every_operation():
    """Nothing runs without a grant, and every attempt is audited either way."""
    work, graph = InMemoryObjectStore(), InMemoryGraphStore(load())
    actions = PendingActions(work, graph)
    registry = build_registry(InMemoryObjectStore(read_only=True), work, graph)
    assert len(registry) >= 2
    for role in ROLES:
        for operation in registry.all():
            audit = InMemoryAuditSink()
            d = Dispatcher(registry, audit, actions)
            if role in operation.allowed_roles and operation.exposure == "panel":
                with pytest.raises(NotAuthorized):          # the test context carries a calling agent
                    d.run(ctx(role), operation.name, {})
                assert audit.records[-1].outcome == "denied"
            elif role in operation.allowed_roles:
                try:
                    d.run(ctx(role), operation.name, {})
                except (InvalidInput, OperationError):
                    pass                      # past authorization; this operation needs input, or state it lacks
                assert audit.records[-1].outcome in ("ok", "invalid", "failed", "proposed")   # proposed: a confirm-tier write
            else:
                with pytest.raises(NotAuthorized):
                    d.run(ctx(role), operation.name, {})
                assert audit.records[-1].outcome == "denied"
            assert audit.records[-1].user_id == "u1" and audit.records[-1].operation == operation.name


def test_the_dev_user_is_a_viewer_and_can_read_status():
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore())
    out = Dispatcher(registry, InMemoryAuditSink()).run(ctx("viewer"), "explore_get_status", {})
    assert out == {"connected": True, "graph": "empty", "entities": {}, "tools": [
        {"group": "Explore", "tools": [
            {"name": "explore_get_status", "kind": "read",
             "description": "Whether Lore is reachable and which tools the user may use, by group, with a count of "
                            "what the graph holds"},
            {"name": "explore_get_schema", "kind": "read", "description": out["tools"][0]["tools"][1]["description"]},
            {"name": "explore_search_entities", "kind": "read", "description": out["tools"][0]["tools"][2]["description"]},
            {"name": "explore_get_entity", "kind": "read", "description": out["tools"][0]["tools"][3]["description"]},
            {"name": "explore_count_entities", "kind": "read", "description": out["tools"][0]["tools"][4]["description"]},
            {"name": "explore_get_graph", "kind": "read", "description": out["tools"][0]["tools"][5]["description"]},
            {"name": "explore_get_guide", "kind": "read", "description": out["tools"][0]["tools"][6]["description"]},
            {"name": "explore_get_about", "kind": "read", "description": out["tools"][0]["tools"][7]["description"]},
            {"name": "explore_list_runbooks", "kind": "read", "description": out["tools"][0]["tools"][8]["description"]},
            {"name": "explore_get_runbook", "kind": "read", "description": out["tools"][0]["tools"][9]["description"]},
        ]},
        {"group": "My work", "tools": [
            {"name": "review_list_work", "kind": "read", "description": out["tools"][1]["tools"][0]["description"]},
        ]}]}


def test_status_lists_an_administrators_onboarding_tools_too():
    registry = build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore())
    out = Dispatcher(registry, InMemoryAuditSink()).run(ctx("administrator"), "explore_get_status", {})
    by = {g["group"]: [t["name"] for t in g["tools"]] for g in out["tools"]}
    assert list(by) == ["Explore", "My work", "Maintain", "Match", "Match decisions", "Confirm", "Data quality", "Data quality decisions", "Incidents", "Mapping",
                        "Ingest", "Reset", "Settings", "Audit"]                                           # the registry's group order
    assert by["Maintain"] == ["maintain_update_entity", "maintain_delete_relationship", "maintain_create_entity"]
    assert by["Mapping"][0] == "mapping_get_source_profile" and "mapping_approve_draft" in by["Mapping"]
    assert by["Explore"][-5:] == ["explore_get_guide", "explore_get_about", "explore_list_runbooks", "explore_get_runbook",
                                  "explore_list_inventory"]   # the inventory joined Explore (2026-12-16), the runbooks (2026-12-18)
    assert by["Ingest"] == ["ingest_run_loads", "ingest_list_rejects"]
    assert by["My work"][0] == "review_list_work"           # the proposals' tools join it when pending actions are wired
    assert by["Match"] == ["review_list_candidates", "review_propose_match", "review_get_matches"]
    assert by["Match decisions"] == ["review_approve_match", "review_approve_group", "review_reject_match", "review_delete_match", "review_delete_work"]
    assert by["Confirm"] == ["review_update_field", "review_approve_entity", "review_delete_confirmation"]
    assert by["Reset"] == ["admin_delete_mappings", "admin_delete_loads", "admin_delete_graph"]
    assert by["Settings"] == ["admin_get_trust", "admin_update_trust"] and by["Audit"] == ["admin_get_workspace", "admin_list_decisions"]
    assert by["Incidents"] == ["incident_list_tickets", "incident_get_records", "incident_get_texts", "incident_create_replay",
                               "incident_get_replay", "incident_list_replays", "incident_run_replay", "incident_approve_replay",
                               "incident_reject_replay", "incident_create_load", "incident_get_load", "incident_propose_load_part",
                               "incident_update_load_line", "incident_approve_load",
                               "incident_propose_trigger", "incident_propose_signal", "incident_propose_action", "incident_propose_result", "incident_propose_lesson", "incident_propose_reference"]
    assert all(t["description"] and not t["description"].endswith(".") for g in out["tools"] for t in g["tools"])


def test_incomplete_context_is_refused_before_authorization():
    r = Registry()
    r.register(op("explore_get_entity"))
    audit = InMemoryAuditSink()
    with pytest.raises(InvalidContext):
        Dispatcher(r, audit).run(RequestContext(user_id="", roles=("viewer",), client_id="c1"), "explore_get_entity",
                                 {"entity_id": "e1"})
    assert audit.records[-1].outcome == "invalid_context"


def test_unknown_operation_is_audited():
    audit = InMemoryAuditSink()
    with pytest.raises(UnknownOperation):
        Dispatcher(Registry(), audit).run(ctx("viewer"), "explore_get_nothing", {})
    assert audit.records[-1].outcome == "unknown"


def test_invalid_input_names_the_field_and_records_no_values():
    r = Registry()
    r.register(op("explore_get_entity"))
    audit = InMemoryAuditSink()
    with pytest.raises(InvalidInput) as e:
        Dispatcher(r, audit).run(ctx("viewer"), "explore_get_entity", {"entity_id": "e1", "secret": "hunter2"})
    assert "secret" in str(e.value) and "hunter2" not in str(e.value)
    rec = audit.records[-1]
    assert rec.outcome == "invalid" and rec.target_ids == ("e1",) and "hunter2" not in str(rec)


def test_confirm_tier_is_refused_until_pending_actions_exist():
    r = Registry()
    r.register(op("maintain_update_entity", group="Maintain", kind="write", tier="confirm"))
    audit = InMemoryAuditSink()
    with pytest.raises(TierNotSupported):
        Dispatcher(r, audit).run(ctx("editor"), "maintain_update_entity", {"entity_id": "e1"})
    assert audit.records[-1].outcome == "tier_not_supported"


def test_handler_crash_becomes_operation_failed_and_is_audited():
    def boom(c, i):
        raise ZeroDivisionError
    r = Registry()
    r.register(op("explore_get_entity", handler=boom))
    audit = InMemoryAuditSink()
    with pytest.raises(OperationFailed):
        Dispatcher(r, audit).run(ctx("viewer"), "explore_get_entity", {"entity_id": "e1"})
    assert audit.records[-1].outcome == "failed" and audit.records[-1].detail == {"error": "ZeroDivisionError"}


def test_operation_fails_when_the_audit_record_cannot_be_written():
    r = Registry()
    r.register(op("explore_get_entity"))
    with pytest.raises(AuditFailed):
        Dispatcher(r, FailingAuditSink()).run(ctx("viewer"), "explore_get_entity", {"entity_id": "e1"})


def test_static_tool_list_per_role():
    r = Registry()
    r.register(op("explore_get_entity"))
    r.register(op("maintain_update_entity", group="Maintain", kind="write", tier="confirm"))
    assert [o.name for o in r.for_roles(("viewer",))] == ["explore_get_entity"]
    assert [o.name for o in r.for_roles(("editor",))] == ["explore_get_entity", "maintain_update_entity"]


def test_a_panel_only_operation_runs_for_a_person_but_not_for_an_agent():
    from dataclasses import replace
    reg = Registry()
    reg.register(op("mapping_approve_draft", group="Mapping", kind="write", exposure="panel",
                    input_model=Out))
    d = Dispatcher(reg, InMemoryAuditSink())
    person = replace(ctx("administrator"), channel="web", calling_agent="")
    assert d.run(person, "mapping_approve_draft", {}) == {"ok": True}
    with pytest.raises(NotAuthorized) as e:
        d.run(ctx("administrator"), "mapping_approve_draft", {})
    assert "web panel" in str(e.value)


def test_ids_in_the_audit_record_are_cut_before_validation_and_taken_as_validated_after():
    from app.core.dispatcher import ID_CHARS, ID_COUNT
    r = Registry()
    r.register(op("explore_get_entity"))
    audit = InMemoryAuditSink()
    d = Dispatcher(r, audit)
    with pytest.raises(InvalidContext):                                             # no user: refused before validation
        d.run(RequestContext(user_id="", roles=("viewer",), client_id="c1"), "explore_get_entity",
              {"entity_id": "A" * 100_000, "other_ids": [str(i) for i in range(500)]})
    rec = audit.records[-1]
    assert rec.outcome == "invalid_context"
    assert all(len(t) <= ID_CHARS for t in rec.target_ids) and len(rec.target_ids) <= ID_COUNT
    d.run(ctx("viewer"), "explore_get_entity", {"entity_id": "e1"})
    assert audit.records[-1].outcome == "ok" and audit.records[-1].target_ids == ("e1",)


def test_a_dispatcher_given_pending_actions_offers_the_operations_that_decide_them():
    """The three panel operations are the dispatcher's own: registered once when it is given the actions, absent
    without them, and a second dispatcher on the same registry leaves them as they are."""
    work, graph = InMemoryObjectStore(), InMemoryGraphStore(load())
    bare = build_registry(InMemoryObjectStore(read_only=True), work, graph)
    Dispatcher(bare, InMemoryAuditSink())
    assert bare.get("review_approve_action") is None
    r = build_registry(InMemoryObjectStore(read_only=True), work, graph)
    actions = PendingActions(work, graph)
    Dispatcher(r, InMemoryAuditSink(), actions)
    Dispatcher(r, InMemoryAuditSink(), actions)
    assert {op.name for op in r.all() if op.exposure == "panel" and op.group == "My work"} >= {
        "review_approve_action", "review_delete_action", "review_list_actions"}
