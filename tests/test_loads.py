"""The load of an approved replay, line by line: the draft's lines from the replay, a model's proposal on a line
checked against the schema and the graph, the person's decision, and what is refused."""
import pytest

from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.adapters.fakes.graph import InMemoryGraphStore
from app.core.ports.graph import Scope
from app.core.schema import load
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from tests.test_incidents import lake, who
from tests.test_onboarding import stack
from tests.test_replays import REPLAY

SCOPE = Scope("c", "all")
MANIFEST = [{"source": "servicenow", "key": "servicenow/incidents/INC0010001.json", "version_id": "v1",
             "sha256": "ab" * 32, "size": 10, "read_at": "2026-12-11T10:00:00+00:00"}]


def model():
    return RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")


def propose(d, line_id, parts, reason="x", number="INC0010001"):
    """A model proposes a line one part per call, as its flat tool takes them; no parts is the part none."""
    out = None
    for p in parts or [{"part": "none"}]:
        p = dict(p)
        if "fields" in p:
            p["fields"] = "\n".join(f"{k}: {v}" for k, v in p["fields"].items())
        out = d.run(model(), "incident_propose_load_part", {"number": number, "line_id": line_id, "reason": reason, **p})
    return out


def estate(approved=True):
    graph, work = InMemoryGraphStore(load()), InMemoryObjectStore()
    graph.upsert_entity(SCOPE, "svc", "Service", {"kind": "technical", "name": "thing-db"}, "servicenow", "s1", "r1")
    graph.upsert_entity(SCOPE, "oncall", "Role", {"name": "Database on-call"}, "human", "k1", "r1")
    d = stack(lake(), work, graph)
    d.run(who("administrator"), "incident_create_replay", {"number": "INC0010001", "text": REPLAY, "manifest": MANIFEST,
                                                           "model": "m", "prompt_sha256": "cd" * 32})
    if approved:
        d.run(who("reviewer"), "incident_approve_replay", {"number": "INC0010001"})
    return d, graph, work


def test_the_draft_is_the_replay_as_lines_in_reading_order_and_needs_an_approved_replay():
    d, graph, work = estate(approved=False)
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_create_load", {"number": "INC0010001"})
    assert e.value.code == "no_approved_replay"
    d.run(who("reviewer"), "incident_approve_replay", {"number": "INC0010001"})
    out = d.run(who("reviewer"), "incident_create_load", {"number": "INC0010001"})
    assert (out["status"], out["created_by"], out["decided"], out["proposed"]) == ("drafting", "r", 0, 0)
    assert [ln["line_id"] for ln in out["lines"]] == ["trigger", "step:1", "step:1.1", "step:2", "step:3", "step:3.1", "open:0", "ref:0", "ref:1"]
    assert out["lines"][0]["text"] == "INC0010001: thing-db connections exhausted"
    assert {k: out["lines"][4][k] for k in ("source", "text", "step", "time", "kind")} == {
        "source": "step", "text": "Ravi rolled back CHG0030005. Done.", "step": "3", "time": "09:45:00", "kind": "Action"}
    assert {k: out["lines"][7][k] for k in ("source", "text", "kind", "ref_id", "steps")} == {
        "source": "referenced", "text": "thing-db", "kind": "Service", "ref_id": "—", "steps": "1"}
    assert d.run(model(), "incident_get_load", {"number": "INC0010001"})["lines"] == out["lines"]
    assert work.get("loads/INC0010001/" + out["load_id"] + ".json")


def test_a_proposal_is_checked_against_the_schema_and_the_graph_and_the_person_decides_each_line():
    d, graph, work = estate()
    d.run(who("reviewer"), "incident_create_load", {"number": "INC0010001"})
    n = {"number": "INC0010001"}
    # the trigger first: a new Trigger node
    ln = propose(d, "trigger", [{"part": "entity", "type": "Trigger", "name": "Connection pool exhaustion", "fields": {"problem": "Connections climb until none are free."}}],
                 "the problem the replay is of")
    assert ln["proposal"]["parts"][0]["fields"] == {"problem": "Connections climb until none are free."}
    assert ln["proposal"]["parts"][0]["name"] == "Connection pool exhaustion" and ln["proposal"]["proposed_by"] == "dev-administrator"
    # an action with STARTS from the trigger and BY an existing role; the role's name is filled from the graph
    propose(d, "ref:1", [{"part": "entity", "type": "Role", "entity_id": "oncall"}], "the on-call, not Ravi")
    ln = propose(d, "step:3", [{"part": "entity", "type": "Action", "name": "Roll back the last change"},
                               {"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:3"},
                               {"part": "link", "relationship": "BY", "to_line": "ref:1"},
                               {"part": "lesson", "text": "Check the change calendar before anything else."}], "the fix")
    assert [p["part"] for p in ln["proposal"]["parts"]] == ["entity", "link", "link", "lesson"]
    assert d.run(model(), "incident_get_load", n)["lines"][8]["proposal"]["parts"][0]["name"] == "Database on-call"
    # a service already on the graph; a line that puts nothing there
    propose(d, "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}], "it is on the graph")
    propose(d, "step:1.1", [], "a reading, not a thing")
    # none starts a line over
    propose(d, "step:2", [{"part": "entity", "type": "Action", "name": "Declare a severity"}])
    assert propose(d, "step:2", [])["proposal"]["parts"] == []
    # the person decides: accept, change, skip; a decided line takes no new proposal
    acc = d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "trigger", "decision": "accepted"})
    assert acc["decision"]["status"] == "accepted" and acc["decision"]["parts"] == acc["proposal"]["parts"] and acc["decision"]["decided_by"] == "r"
    chg = d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "step:3", "decision": "changed",
                "parts": [{"part": "entity", "type": "Action", "name": "Roll back the change that preceded the alert"},
                          {"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:3"}]})
    assert chg["decision"]["status"] == "changed" and len(chg["decision"]["parts"]) == 2
    skp = d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "step:1.1", "decision": "skipped"})
    assert skp["decision"]["parts"] == []
    out = d.run(who("reviewer"), "incident_get_load", n)
    assert (out["proposed"], out["decided"]) == (6, 3)
    with pytest.raises(OperationError) as e:
        propose(d, "trigger", [], "again")
    assert e.value.code == "already_decided"


def test_what_the_core_refuses_on_a_line():
    d, graph, work = estate()
    d.run(who("reviewer"), "incident_create_load", {"number": "INC0010001"})
    n = {"number": "INC0010001"}
    refused = {}
    for name, line_id, parts in [
        ("no_such_line", "step:9", [{"part": "entity", "type": "Action", "name": "a"}]),
        ("invalid_input:type", "trigger", [{"part": "entity", "type": "Runbook", "name": "x"}]),
        ("invalid_input:kind", "ref:0", [{"part": "entity", "type": "Service", "name": "x", "kind": "stack"}]),
        ("invalid_input:field", "trigger", [{"part": "entity", "type": "Trigger", "name": "x", "fields": {"owner": "y"}}]),
        ("no_such_entity", "ref:0", [{"part": "entity", "type": "Service", "entity_id": "nope"}]),
        ("invalid_input:wrong type", "ref:0", [{"part": "entity", "type": "Role", "entity_id": "svc"}]),
        ("line_has_no_entity", "step:2", [{"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:2"}]),
        ("invalid_input:relationship", "step:2", [{"part": "entity", "type": "Action", "name": "a"}, {"part": "link", "relationship": "OWNS", "to_line": "ref:1"}]),
        ("invalid_input:connects", "step:2", [{"part": "entity", "type": "Action", "name": "a"}, {"part": "link", "relationship": "NEXT", "to_line": "ref:0"}]),
        ("invalid_input:lesson about", "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}, {"part": "lesson", "text": "x"}]),
        ("invalid_input:part", "trigger", [{"part": "note", "text": "x"}]),
        ("invalid_input:fields", "trigger", [{"part": "entity", "type": "Trigger", "name": "x", "fields": {"problem": "a"}}]),
    ]:
        if name == "invalid_input:fields":
            with pytest.raises(OperationError) as e:
                d.run(model(), "incident_propose_load_part", {**n, "line_id": "trigger", "reason": "x", "part": "entity", "type": "Trigger", "name": "x", "fields": "no colon here"})
            refused[name] = e.value.code
            continue
        if name.startswith("invalid_input:connects"):
            propose(d, "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}])
        with pytest.raises(OperationError) as e:
            propose(d, line_id, parts)
        refused[name] = e.value.code
    assert refused == {k: k.split(":")[0] for k in refused}
    # a decision needs the words, a proposal to accept, and a person
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "trigger", "decision": "accepted"})
    assert e.value.code == "nothing_proposed"
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "trigger", "decision": "maybe"})
    assert e.value.code == "invalid_input"
    with pytest.raises(NotAuthorized):
        d.run(model(), "incident_update_load_line", {**n, "line_id": "trigger", "decision": "skipped"})
    with pytest.raises(NotAuthorized):
        d.run(who("editor"), "incident_get_load", n)
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_get_load", {"number": "INC0010002"})
    assert e.value.code in ("no_load", "no_such_ticket", "bad_number")


def test_approving_the_load_writes_what_every_decided_line_names_and_needs_every_line_decided():
    d, graph, work = estate()
    n = {"number": "INC0010001"}
    d.run(who("reviewer"), "incident_create_load", n)
    decide = lambda line_id, decision, parts=None: d.run(who("reviewer"), "incident_update_load_line",
                                                          {**n, "line_id": line_id, "decision": decision, **({"parts": parts} if parts else {})})
    propose(d, "trigger", [{"part": "entity", "type": "Trigger", "name": "Connection pool exhaustion", "fields": {"problem": "Connections climb until none are free."}}])
    propose(d, "ref:1", [{"part": "entity", "type": "Role", "entity_id": "oncall"}])
    propose(d, "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}])
    propose(d, "step:1", [{"part": "entity", "type": "Signal", "kind": "kpi", "name": "thing-db connections high"},
                          {"part": "link", "relationship": "FIRES", "to_line": "trigger"}])
    propose(d, "step:2", [{"part": "entity", "type": "Action", "name": "Declare a severity"},
                          {"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:2"},
                          {"part": "link", "relationship": "BY", "to_line": "ref:1"}])
    propose(d, "step:3", [{"part": "entity", "type": "Action", "name": "Roll back the last change"},
                          {"part": "link", "relationship": "NEXT", "from_line": "step:2", "to_line": "step:3", "confirms": "Connections back to normal."},
                          {"part": "link", "relationship": "BY", "to_line": "ref:1"},
                          {"part": "lesson", "text": "Check the change calendar before anything else."}])
    propose(d, "open:0", [{"part": "lesson", "to_line": "trigger", "text": "A problem record stays open until the pool is resized."}])
    for line in ("trigger", "ref:1", "ref:0", "step:1", "step:2", "step:3", "open:0"):
        decide(line, "accepted")
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_approve_load", n)
    assert e.value.code == "lines_undecided" and "2 lines" in str(e.value) and "step:1.1" in str(e.value)
    decide("step:1.1", "skipped")
    decide("step:3.1", "skipped")
    assert graph.count(SCOPE).get("Trigger", 0) == 0
    out = d.run(who("reviewer"), "incident_approve_load", n)
    assert (out["status"], out["decided_by"]) == ("approved", "r") and out["decided_at"]
    assert out["written"] == {"entities": 4, "kept": 2, "links": 5, "lessons": 2, "replays": 1}
    # the trigger is on the graph under the source human with the line as its key, and the procedure hangs from it
    [tid] = graph.find_by_fields(SCOPE, "Trigger", {"name": "Connection pool exhaustion"})
    trigger = d.run(who("reviewer"), "explore_get_entity", {"entity_id": tid})
    assert trigger["fields"]["problem"] == "Connections climb until none are free." and trigger["source_keys"] == ["human:replay/INC0010001/trigger"]
    rels = {(r["type"], r["direction"], r["other_type"]) for r in trigger["relationships"]}
    assert rels == {("FIRES", "in", "Signal"), ("STARTS", "out", "Action"), ("ABOUT", "in", "Knowledge")}
    assert graph.get_entity(SCOPE, graph.find_by_fields(SCOPE, "Knowledge", {"about": tid, "kind": "link"})[0]).fields["replays"] == ["INC0010001"]
    [aid] = graph.find_by_fields(SCOPE, "Action", {"name": "Roll back the last change"})
    action = d.run(who("reviewer"), "explore_get_entity", {"entity_id": aid})
    nxt = next(r for r in action["relationships"] if r["type"] == "NEXT")
    assert nxt["direction"] == "in" and nxt["other_name"] == "Declare a severity" and nxt["properties"]["confirms"] == "Connections back to normal."
    assert any(r["type"] == "BY" and r["other_id"] == "oncall" for r in action["relationships"])
    # one lesson node per thing, its sentences a list, linked ABOUT
    [kid] = graph.find_by_fields(SCOPE, "Knowledge", {"about": aid, "kind": "lesson"})
    assert graph.get_entity(SCOPE, kid).fields["lessons"] == ["Check the change calendar before anything else."]
    [kt] = graph.find_by_fields(SCOPE, "Knowledge", {"about": tid, "kind": "lesson"})
    assert graph.get_entity(SCOPE, kt).fields["lessons"] == ["A problem record stays open until the pool is resized."]
    # the index holds the new nodes; the load is closed to proposals and decisions and to a second approval
    assert d.run(who("reviewer"), "explore_search_entities", {"query": "Connection pool exhaustion", "type": "Trigger"})["entities"][0]["id"] == tid
    for call in (lambda: propose(d, "trigger", []), lambda: decide("trigger", "skipped"), lambda: d.run(who("reviewer"), "incident_approve_load", n),
                 lambda: d.run(who("reviewer"), "incident_create_load", n)):
        with pytest.raises(OperationError) as e:
            call()
        assert e.value.code == "already_loaded"
    with pytest.raises(NotAuthorized):
        d.run(model(), "incident_approve_load", n)


def test_an_approval_refuses_a_link_to_a_skipped_line_and_an_entity_gone_from_the_graph():
    d, graph, work = estate()
    n = {"number": "INC0010001"}
    d.run(who("reviewer"), "incident_create_load", n)
    decide = lambda line_id, decision: d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": line_id, "decision": decision})
    propose(d, "trigger", [{"part": "entity", "type": "Trigger", "name": "t"}])
    propose(d, "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}])
    propose(d, "step:2", [{"part": "entity", "type": "Action", "name": "a"}, {"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:2"}])
    decide("trigger", "skipped")                 # the trigger line skipped after the link was proposed
    for line in ("ref:0", "step:2"):
        decide(line, "accepted")
    for line in ("step:1", "step:1.1", "step:3", "step:3.1", "open:0", "ref:1"):
        decide(line, "skipped")
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_approve_load", n)
    assert e.value.code == "line_has_no_entity" and graph.count(SCOPE).get("Action", 0) == 0
    d2, graph2, work2 = estate()
    d2.run(who("reviewer"), "incident_create_load", n)
    propose(d2, "ref:0", [{"part": "entity", "type": "Service", "entity_id": "svc"}])
    d2.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": "ref:0", "decision": "accepted"})
    for line in ("trigger", "step:1", "step:1.1", "step:2", "step:3", "step:3.1", "open:0", "ref:1"):
        d2.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": line, "decision": "skipped"})
    graph2.set_status(SCOPE, "svc", "retired")
    with pytest.raises(OperationError) as e:
        d2.run(who("reviewer"), "incident_approve_load", n)
    assert e.value.code == "no_such_entity"


def test_a_link_ends_on_a_line_a_keyed_extra_node_or_an_entity_on_the_graph():
    """2026-12-18: an end a link needs that no line stands for is an entity on the graph named by its id, or an extra
    node proposed on the same line under a key; the approval writes the extra under the line and key."""
    d, graph, work = estate()
    n = {"number": "INC0010001"}
    d.run(who("reviewer"), "incident_create_load", n)
    decide = lambda line_id, decision: d.run(who("reviewer"), "incident_update_load_line", {**n, "line_id": line_id, "decision": decision})
    propose(d, "trigger", [{"part": "entity", "type": "Trigger", "name": "t"}])
    # a link straight to the graph: the action acts on the service by its id, no line needed
    ln = propose(d, "step:2", [{"part": "entity", "type": "Action", "name": "Restart it"},
                               {"part": "link", "relationship": "STARTS", "from_line": "trigger", "to_line": "step:2"},
                               {"part": "link", "relationship": "ACTS_ON", "to_line": "svc"}])
    assert [p["relationship"] for p in ln["proposal"]["parts"] if p["part"] == "link"] == ["STARTS", "ACTS_ON"]
    # an extra node under a key: the rule that limits the step, which no line stands for and the graph lacks
    ln = propose(d, "step:3", [{"part": "entity", "type": "Action", "name": "Fail over"},
                               {"part": "link", "relationship": "NEXT", "from_line": "step:2", "to_line": "step:3"},
                               {"part": "entity", "type": "Rule", "kind": "limit", "name": "No failover in the window", "key": "window"},
                               {"part": "link", "relationship": "LIMITS", "from_line": "window", "to_line": "step:3"},
                               {"part": "link", "relationship": "APPROVED_BY", "from_line": "window", "to_line": "oncall"}])
    assert [(p["part"], p.get("key", "")) for p in ln["proposal"]["parts"]] == [("entity", ""), ("link", ""), ("entity", "window"), ("link", ""), ("link", "")]
    # refusals: a key on a link; a key already on the line; an end that is nothing; a key that is a line id
    for bad, code in (({"part": "link", "relationship": "BY", "to_line": "oncall", "key": "k"}, "invalid_input"),
                      ({"part": "entity", "type": "Rule", "kind": "limit", "name": "again", "key": "window"}, "invalid_input"),
                      ({"part": "link", "relationship": "BY", "to_line": "nowhere"}, "no_such_entity"),
                      ({"part": "entity", "type": "Rule", "kind": "limit", "name": "x", "key": "trigger"}, "invalid_input"),
                      ({"part": "link", "relationship": "BY"}, "invalid_input")):
        with pytest.raises(OperationError) as e:
            d.run(model(), "incident_propose_load_part", {**n, "line_id": "step:3", "reason": "x", **bad})
        assert e.value.code == code, bad
    for line in ("trigger", "step:2", "step:3"):
        decide(line, "accepted")
    for line in ("step:1", "step:1.1", "step:3.1", "open:0", "ref:0", "ref:1"):
        decide(line, "skipped")
    out = d.run(who("reviewer"), "incident_approve_load", n)
    assert out["written"] == {"entities": 4, "kept": 0, "links": 5, "lessons": 0, "replays": 1}   # the trigger, two actions, the rule
    [rid] = graph.find_by_fields(SCOPE, "Rule", {"name": "No failover in the window"})
    rule = d.run(who("reviewer"), "explore_get_entity", {"entity_id": rid})
    assert rule["source_keys"] == ["human:replay/INC0010001/step:3/window"]
    assert {(r["type"], r["other_id"]) for r in rule["relationships"]} == {("LIMITS", graph.find_by_fields(SCOPE, "Action", {"name": "Fail over"})[0]), ("APPROVED_BY", "oncall")}
    [aid] = graph.find_by_fields(SCOPE, "Action", {"name": "Restart it"})
    assert any(r["type"] == "ACTS_ON" and r["other_id"] == "svc" for r in d.run(who("reviewer"), "explore_get_entity", {"entity_id": aid})["relationships"])
