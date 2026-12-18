"""The kind tools of a replay's load: each proposes a line's node and the links it takes, looking up what is a fact by
the ids the replay carries and leaving a match to the model through lookalikes."""
import pytest

from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.schema import load
from app.shared.errors import OperationError
from tests.test_incidents import lake, who
from tests.test_loads import MANIFEST, SCOPE, model
from tests.test_onboarding import stack

REPLAY = """# INC0010001: thing-db connections exhausted

Connections on thing-db climbed to 94%. Ravi rolled the change back. About 45 minutes from the first alert.

All times are US Eastern.

## Timeline

| Step | Time | Kind | What happened |
|---|---|---|---|
| 1 | 09:10:00 | Alert | thing-db Database connections at 87%. |
| 1.1 | 09:15:00 | Result | thing-db connections at 94%. |
| 2 | 09:20:00 | Action | Ravi declared SEV2. Done. |
| 2.1 | 09:21:00 | Caveat | Only after the DBA team confirmed the standby was in sync. |
| 3 | 09:45:00 | Action | Ravi rolled back CHG0030005. Done. |
| 3.1 | 09:59:00 | Result | Connections back to normal. |
| 4 | 10:05:00 | Alert | thing-api error rate at 3%. |

## Still open

- Problem PRB0040005 is open.

## Referenced

| Type | Name | Id | Steps |
|---|---|---|---|
| Service | thing-db | cmdb_ci: s1 | 1, 3 |
| Measure | Database connections | itsi_kpi_id: k9; itsi_service_id: i1 | 1, 1.1 |
| Person | Ravi | — | 2, 3 |
| Team | DBA team | — | 2.1 |
| Role | Database on-call | — | 2 |
"""
N = {"number": "INC0010001"}


def estate():
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    graph.upsert_entity(SCOPE, "svc", "Service", {"kind": "technical", "name": "thing-db"}, "servicenow", "s1", "r1")
    graph.upsert_entity(SCOPE, "sig", "Signal", {"kind": "kpi", "name": "Database connections"}, "itsi", "k9", "r1")
    graph.link(SCOPE, "HAS", "svc", "sig", {}, "r1", source="itsi")
    graph.upsert_entity(SCOPE, "oncall", "Role", {"name": "Database on-call"}, "human", "k1", "r1")
    graph.upsert_entity(SCOPE, "dba", "Contact", {"kind": "team", "name": "DBA"}, "workday", "t1", "r1")
    graph.upsert_entity(SCOPE, "t0", "Trigger", {"name": "thing-db connections exhausted", "problem": "Old one."}, "human", "k2", "r1")
    d = stack(lake(), work, graph)
    d.run(who("administrator"), "incident_create_replay", {"number": "INC0010001", "text": REPLAY, "manifest": MANIFEST, "model": "m", "prompt_sha256": "cd" * 32})
    d.run(who("reviewer"), "incident_approve_replay", N)
    d.run(who("reviewer"), "incident_create_load", N)
    return d, graph, work


def run(d, tool, line_id, **args):
    return d.run(model(), tool, {**N, "line_id": line_id, "reason": "x", **args})


def links(out):
    return [(p["relationship"], p["from_line"], p["to_line"]) for p in out["line"]["proposal"]["parts"] if p["part"] == "link"]


def test_the_trigger_tool_proposes_the_node_with_the_signals_that_fire_it_and_returns_lookalikes():
    d, graph, work = estate()
    out = run(d, "incident_propose_trigger", "trigger", name="thing-db connections exhausting", problem="Connections climb until none are free.")
    own = out["line"]["proposal"]["parts"][0]
    assert (own["type"], own["name"], own["fields"]) == ("Trigger", "thing-db connections exhausting", {"problem": "Connections climb until none are free."})
    assert links(out) == [("FIRES", "sig", "trigger")]              # the measure the replay references, found by its KPI id
    assert [l["id"] for l in out["lookalikes"]] == ["t0"] and "named like it" in out["note"]
    out = run(d, "incident_propose_trigger", "trigger", entity_id="t0")   # the model judges t0 is the one
    assert out["line"]["proposal"]["parts"][0]["entity_id"] == "t0" and out["lookalikes"] == [] and links(out) == [("FIRES", "sig", "trigger")]
    out = run(d, "incident_propose_trigger", "trigger", entity_id="t0", fires="sig")
    assert links(out) == [("FIRES", "sig", "trigger")]
    with pytest.raises(OperationError) as e:
        run(d, "incident_propose_trigger", "trigger")
    assert e.value.code == "needs_name"
    with pytest.raises(OperationError) as e:
        run(d, "incident_propose_trigger", "step:1", name="x")
    assert e.value.code == "wrong_kind" and "incident_propose_signal" in str(e.value)


def test_the_signal_tool_finds_the_kpi_by_id_and_a_new_signal_hangs_off_the_step_services():
    d, graph, work = estate()
    run(d, "incident_propose_trigger", "trigger", name="t")
    out = run(d, "incident_propose_signal", "step:1")
    parts = out["line"]["proposal"]["parts"]
    assert parts[0]["entity_id"] == "sig" and links(out) == [] and "already proposed as firing" in out["note"]   # the trigger line carries FIRES
    with pytest.raises(OperationError) as e:
        run(d, "incident_propose_signal", "step:4")                 # no measure tied to step 4
    assert e.value.code == "needs_name"
    out = run(d, "incident_propose_signal", "step:4", name="thing-api error rate", kind="kpi")
    assert out["line"]["proposal"]["parts"][0]["name"] == "thing-api error rate" and links(out) == [("FIRES", "", "trigger")]
    assert "0 services" in out["note"]                              # step 4 ties to no referenced service


def test_the_action_tool_links_starts_then_next_with_confirms_from_results_by_a_role_and_acts_on_the_services():
    d, graph, work = estate()
    run(d, "incident_propose_trigger", "trigger", name="t")
    first = run(d, "incident_propose_action", "step:2", name="Declare a severity", role="Database on-call")
    assert links(first) == [("STARTS", "trigger", "step:2"), ("BY", "", "oncall")]        # the role found on the graph by its name
    assert "first step" in first["note"] and first["lookalikes"][0]["id"] == "oncall"
    second = run(d, "incident_propose_action", "step:3", name="Roll back the last change", role="Platform on-call", when="a change shipped that day")
    nxt = next(p for p in second["line"]["proposal"]["parts"] if p["relationship"] == "NEXT")
    assert (nxt["from_line"], nxt["when"], nxt["confirms"]) == ("step:2", "a change shipped that day", "")   # no result rows between 2 and 3 but 2.1 is a caveat
    assert [(p["type"], p["key"]) for p in second["line"]["proposal"]["parts"] if p["part"] == "entity"] == [("Action", ""), ("Role", "role")]
    assert ("BY", "", "role") in links(second) and ("ACTS_ON", "", "svc") in links(second)
    with pytest.raises(OperationError) as e:
        run(d, "incident_propose_action", "step:4", name="x", role_id="oncall")
    assert e.value.code == "wrong_kind"
    # the result rows between two steps are the confirms, unless the person skipped them
    d2, graph2, work2 = estate()
    run(d2, "incident_propose_trigger", "trigger", name="t")
    run(d2, "incident_propose_signal", "step:1")
    run(d2, "incident_propose_action", "step:2", name="Declare")
    run(d2, "incident_propose_action", "step:3", name="Roll back")
    run(d2, "incident_propose_result", "step:3.1")
    d2.run(who("reviewer"), "incident_update_load_line", {**N, "line_id": "step:3.1", "decision": "accepted"})
    # step 4 is an alert; a later action would take 3.1 as confirms; skipping 3.1 drops it
    assert [l.text for l in __import__("app.core.services.load_kinds", fromlist=["_between"])._between(
        __import__("app.core.services.loads", fromlist=["_load"])._load(work2, "INC0010001"), "step:3", "step:4", "Result")] == ["Connections back to normal."]
    d2.run(who("reviewer"), "incident_update_load_line", {**N, "line_id": "step:3.1", "decision": "skipped"})
    assert __import__("app.core.services.load_kinds", fromlist=["_between"])._between(
        __import__("app.core.services.loads", fromlist=["_load"])._load(work2, "INC0010001"), "step:3", "step:4", "Result") == []


def test_result_lesson_and_reference_tools():
    d, graph, work = estate()
    run(d, "incident_propose_trigger", "trigger", name="t")
    run(d, "incident_propose_action", "step:2", name="Declare a severity")
    out = run(d, "incident_propose_result", "step:1.1")
    assert out["line"]["proposal"]["parts"] == [] and "nothing of its own" in out["note"]
    out = run(d, "incident_propose_lesson", "step:2.1", text="Confirm the standby is in sync before declaring.")
    assert [(p["part"], p["to_line"]) for p in out["line"]["proposal"]["parts"]] == [("lesson", "step:2")]
    out = run(d, "incident_propose_lesson", "open:0", text="The problem record stays open until the pool is resized.")
    assert out["line"]["proposal"]["parts"][0]["to_line"] == "trigger"
    out = run(d, "incident_propose_reference", "ref:0")             # the service, by its ServiceNow id
    assert out["line"]["proposal"]["parts"][0]["entity_id"] == "svc" and "by the id the replay carries" in out["note"]
    out = run(d, "incident_propose_reference", "ref:1")             # the measure, by its KPI id
    assert out["line"]["proposal"]["parts"][0]["entity_id"] == "sig"
    out = run(d, "incident_propose_reference", "ref:2")             # a person puts nothing there
    assert out["line"]["proposal"]["parts"] == [] and "person" in out["note"]
    out = run(d, "incident_propose_reference", "ref:3")             # a team with no id: new Contact, the lookalike returned
    p = out["line"]["proposal"]["parts"][0]
    assert (p["type"], p["kind"], p["name"], p["entity_id"]) == ("Contact", "team", "DBA team", "") and [l["id"] for l in out["lookalikes"]] == ["dba"]
    out = run(d, "incident_propose_reference", "ref:3", entity_id="dba")
    assert out["line"]["proposal"]["parts"][0]["entity_id"] == "dba"
    graph.set_status(SCOPE, "svc", "retired")                       # a service on no entity: new, with the default kind
    out = run(d, "incident_propose_reference", "ref:0")
    assert (out["line"]["proposal"]["parts"][0]["type"], out["line"]["proposal"]["parts"][0]["kind"]) == ("Service", "technical")
    out = run(d, "incident_propose_reference", "ref:4")             # a role with no id: new, the lookalike returned
    assert (out["line"]["proposal"]["parts"][0]["type"], out["lookalikes"]) == ("Role", [{"id": "oncall", "type": "Role", "name": "Database on-call", "kind": "", "sources": ["human"]}])
    # a role the action tool already proposed with its step is not proposed a second time by the referenced line
    d2, graph2, work2 = estate()
    graph2.set_status(SCOPE, "oncall", "retired")                   # no role of the name on the graph, so the step makes one
    run(d2, "incident_propose_trigger", "trigger", name="t")
    run(d2, "incident_propose_action", "step:2", name="Declare", role="database on-call")
    out = run(d2, "incident_propose_reference", "ref:4")
    assert out["line"]["proposal"]["parts"] == [] and "line step:2" in out["note"]


def test_the_kind_tools_refuse_a_decided_line_and_the_whole_load_approves_onto_the_graph():
    d, graph, work = estate()
    decide = lambda line_id, decision: d.run(who("reviewer"), "incident_update_load_line", {**N, "line_id": line_id, "decision": decision})
    run(d, "incident_propose_trigger", "trigger", name="thing-db connections exhausting", problem="p")
    decide("trigger", "accepted")
    with pytest.raises(OperationError) as e:
        run(d, "incident_propose_trigger", "trigger", name="again")
    assert e.value.code == "already_decided"
    run(d, "incident_propose_signal", "step:1")
    run(d, "incident_propose_result", "step:1.1")
    run(d, "incident_propose_action", "step:2", name="Declare a severity", role="Database on-call")
    run(d, "incident_propose_lesson", "step:2.1", text="Confirm the standby is in sync before declaring.")
    run(d, "incident_propose_action", "step:3", name="Roll back the last change", role="Platform on-call")
    run(d, "incident_propose_result", "step:3.1")
    run(d, "incident_propose_signal", "step:4", name="thing-api error rate", kind="kpi")
    run(d, "incident_propose_lesson", "open:0", text="The problem record stays open.")
    for i in range(5):
        run(d, "incident_propose_reference", f"ref:{i}")
    for ln in d.run(who("reviewer"), "incident_get_load", N)["lines"]:
        if ln["decision"] is None:
            decide(ln["line_id"], "accepted")
    out = d.run(who("reviewer"), "incident_approve_load", N)
    # new: trigger, Declare, Roll back, Platform on-call role, thing-api signal, DBA team contact, Database on-call role (ref:4, none alike by key)
    assert out["written"]["entities"] == 7 and out["written"]["lessons"] == 2 and out["written"]["replays"] == 1
    [tid] = graph.find_by_fields(SCOPE, "Trigger", {"name": "thing-db connections exhausting"})
    rels = {(r["type"], r["direction"], r["other_type"]) for r in d.run(who("reviewer"), "explore_get_entity", {"entity_id": tid})["relationships"]}
    assert rels == {("FIRES", "in", "Signal"), ("STARTS", "out", "Action"), ("ABOUT", "in", "Knowledge")}
    [aid] = graph.find_by_fields(SCOPE, "Action", {"name": "Roll back the last change"})
    arels = {(r["type"], r["direction"], r["other_id"]) for r in d.run(who("reviewer"), "explore_get_entity", {"entity_id": aid})["relationships"]}
    assert ("ACTS_ON", "out", "svc") in arels and any(t == "NEXT" and dr == "in" for t, dr, _ in arels) and any(t == "BY" for t, _, _ in arels)
