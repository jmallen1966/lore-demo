"""The runbooks on the graph: the list of triggers with counts, and one trigger's procedure walked through its links."""
import pytest

from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.schema import load
from app.shared.errors import OperationError
from tests.test_incidents import lake, who
from tests.test_loads import SCOPE
from tests.test_onboarding import stack


def estate():
    g, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    g.upsert_entity(SCOPE, "svc", "Service", {"kind": "technical", "name": "thing-db"}, "servicenow", "s1", "r1")
    g.upsert_entity(SCOPE, "sig", "Signal", {"kind": "kpi", "name": "Database connections"}, "itsi", "k9", "r1")
    g.link(SCOPE, "HAS", "svc", "sig", {}, "r1", source="itsi")
    g.upsert_entity(SCOPE, "oncall", "Role", {"name": "Database on-call"}, "human", "k1", "r1")
    g.upsert_entity(SCOPE, "t1", "Trigger", {"name": "thing-db connections exhausted", "problem": "Connections climb."}, "human", "t1", "r1")
    g.upsert_entity(SCOPE, "t2", "Trigger", {"name": "api errors", "problem": ""}, "human", "t2", "r1")
    g.link(SCOPE, "FIRES", "sig", "t1", {}, "r1", source="human")
    for i, name in enumerate(["Declare a severity", "Roll back the last change", "Resize the pool"], 1):
        g.upsert_entity(SCOPE, f"a{i}", "Action", {"name": name}, "human", f"a{i}", "r1")
    g.link(SCOPE, "STARTS", "t1", "a1", {}, "r1", source="human")
    g.link(SCOPE, "NEXT", "a1", "a2", {"when": "a change shipped that day", "confirms": "Severity declared."}, "r1", source="human")
    g.link(SCOPE, "NEXT", "a1", "a3", {"when": "no change shipped"}, "r1", source="human")
    g.link(SCOPE, "NEXT", "a3", "a1", {}, "r1", source="human")           # a loop, cut where it returns
    g.link(SCOPE, "BY", "a2", "oncall", {}, "r1", source="human")
    g.link(SCOPE, "ACTS_ON", "a2", "svc", {}, "r1", source="human")
    g.upsert_entity(SCOPE, "k1", "Knowledge", {"kind": "lesson", "about": "t1", "lessons": ["Check the change calendar first."]}, "human", "k1", "r1")
    g.link(SCOPE, "ABOUT", "k1", "t1", {}, "r1", source="human")
    g.upsert_entity(SCOPE, "k2", "Knowledge", {"kind": "link", "about": "t1", "replays": ["INC0010001"]}, "human", "k2", "r1")
    g.link(SCOPE, "ABOUT", "k2", "t1", {}, "r1", source="human")
    g.upsert_entity(SCOPE, "k3", "Knowledge", {"kind": "lesson", "about": "a2", "lessons": ["Confirm the standby is in sync."]}, "human", "k3", "r1")
    g.link(SCOPE, "ABOUT", "k3", "a2", {}, "r1", source="human")
    return stack(lake(), work, g), g


def test_the_list_is_every_trigger_with_its_counts_and_services():
    d, g = estate()
    out = d.run(who("viewer"), "explore_list_runbooks", {})
    assert out["total"] == 2 and [r["name"] for r in out["runbooks"]] == ["api errors", "thing-db connections exhausted"]
    r = out["runbooks"][1]
    assert (r["services"], r["signals"], r["steps"], r["replays"], r["lessons"]) == (["thing-db"], 1, 3, ["INC0010001"], 2)
    assert d.run(who("viewer"), "explore_list_runbooks", {"limit": 1})["total"] == 2


def test_one_runbook_is_the_chain_in_order_with_its_branches_roles_services_and_lessons():
    d, g = estate()
    r = d.run(who("viewer"), "explore_get_runbook", {"trigger_id": "t1"})
    assert (r["name"], r["problem"], r["lessons"], r["replays"]) == ("thing-db connections exhausted", "Connections climb.", ["Check the change calendar first."], ["INC0010001"])
    assert r["signals"] == [{"id": "sig", "name": "Database connections", "kind": "kpi", "service": "thing-db"}]
    steps = {s["id"]: s for s in r["steps"]}
    assert r["steps"][0]["id"] == "a1" and {s["id"] for s in r["steps"]} == {"a1", "a2", "a3"}   # the loop back to a1 is cut
    assert (steps["a1"]["after"], steps["a1"]["when"]) == ("", "")
    assert (steps["a2"]["after"], steps["a2"]["when"], steps["a2"]["confirms"]) == ("a1", "a change shipped that day", "Severity declared.")
    assert steps["a3"]["when"] == "no change shipped" and steps["a3"]["after"] == "a1"
    assert steps["a2"]["by"] == [{"id": "oncall", "name": "Database on-call", "kind": ""}] and steps["a2"]["acts_on"][0]["name"] == "thing-db"
    assert steps["a2"]["lessons"] == ["Confirm the standby is in sync."]
    with pytest.raises(OperationError) as e:
        d.run(who("viewer"), "explore_get_runbook", {"trigger_id": "svc"})
    assert e.value.code == "no_such_trigger"
