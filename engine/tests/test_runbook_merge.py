"""Merging incidents into runbooks: the suggestion at ingest, the queue, the match, the merge (code) with its tallies
and flags, a merge made again after a re-pull, and the reviews' agreement. Models stubbed."""
import json

import pytest

pytestmark = pytest.mark.skip(reason="the merge engine goes: the pull no longer makes incident graphs (process note, 2026-12-04)")

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import gateway, runbook_merge
from lore.storage import embed, graph, lake, runbook_graph, set_store
from lore.storage.local import LocalStore
from tests.test_ingest import _stub


@pytest.fixture()
def lore(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("LORE_GRAPH_FAKE", "1")
    graph.set_graph(None)
    runbook_graph.set_store(None)
    set_store(LocalStore(config.RECORDS_DIR))
    for src in (servicenow, itsi, pagerduty, slack):
        src.seed()
    _stub(monkeypatch)
    said = {"suggest": [], "match": []}

    def json_call(system, task, schema, **k):
        kind = "suggest" if "THE CANDIDATES" in task else "match"
        said[kind].append(task)
        return said[f"{kind}_reply"](task)
    said["suggest_reply"] = lambda task: {"runbook": None, "same_as": [], "reason": "none fits"}
    said["match_reply"] = lambda task: {"nodes": [], "conflicts": [], "not_generic": []}
    monkeypatch.setattr(gateway, "json_call", json_call)
    yield said
    set_store(None)


def _pull(numbers):
    """Pull, then work out each incident's runbook (ingest no longer does)."""
    ingest.pull("servicenow", "2026-06-01", numbers)
    for n in numbers:
        runbook_merge.prepare(n)


def _same_ids(task):
    """A match that pairs every incident node with the runbook node of the same id."""
    g = json.loads(task.split("=== THE INCIDENT'S GRAPH ===\n\n", 1)[1])
    return [{"incident_node": n["id"], "runbook_node": n["id"], "reason": "the same"} for n in g["nodes"]]


def test_the_first_incident_starts_a_runbook_with_its_tallies(lore):
    _pull(["INC0010001"])
    s = runbook_merge._latest("INC0010001", "suggestion")
    assert s["runbook"] is None and s["by"] == "code" and lore["suggest"] == []      # nothing to choose from: no call
    q = runbook_merge.queue()
    assert [x["number"] for x in q] == ["INC0010001"] and q[0]["trigger"] == "a trigger of INC0010001"
    m = runbook_merge.match("INC0010001", None)
    assert {x["runbook_node"] for x in m["nodes"]} == {None} and lore["match"] == []   # a new runbook: nothing to match
    out = runbook_merge.merge("INC0010001", None, {}, "")
    rb = runbook_merge.load(out["runbook"])
    trig = runbook_merge._trigger(rb)
    assert trig["incidents"] == 1 and trig["resolved_incidents"] == 1
    fo = next(n for n in rb["nodes"] if n["id"] == "fo")
    assert fo["counts"] == {"resolved": 1, "failed": 0, "done": 0, "set_aside": 0} and "outcome" not in fo
    assert all("sources" not in x for x in rb["nodes"] + rb["edges"])                # no incident detail kept
    assert next(e for e in rb["edges"] if e["type"] == "ON")["incidents"] == 1
    assert "INC0010001" not in json.dumps(rb).replace("a trigger of INC0010001", "")  # counts only, never numbers
    g = runbook_merge._graph("INC0010001")
    assert g["merged"]["runbook"] == rb["id"] and g["merged"]["outcomes"] == {"fo": "resolved"}
    assert runbook_merge.queue() == [] and runbook_graph.get().books[rb["id"]]["id"] == rb["id"]   # mirrored
    assert rb["statement"]["text"].startswith("a trigger of INC0010001 · affected: the api, the db")
    assert rb["vector"] == [round(x, 6) for x in embed.fake(rb["statement"]["text"])]       # matched against later
    assert graph.get().inc["INC0010001"]["runbook"] == rb["id"]                         # the index knows it
    h = out["health"]
    assert h["incidents"] == 1 and h["resolved_rate"] == 1.0 and h["actions"][0]["success"] == 1.0
    assert runbook_merge.agreement()["runbook"] == {"accepted": 1, "of": 1, "rate": 1.0}


def test_a_second_incident_merges_into_the_runbook_and_people_s_changes_are_kept(lore):
    _pull(["INC0010001"])
    runbook_merge.match("INC0010001", None)
    rid = runbook_merge.merge("INC0010001", None, {}, "")["runbook"]
    before = runbook_merge.load(rid)
    lore["suggest_reply"] = lambda task: {"runbook": rid, "same_as": ["INC0099999"], "reason": "the same problem"}
    _pull(["INC0010002"])
    s = runbook_merge._latest("INC0010002", "suggestion")
    assert s["runbook"] == rid and s["same_as"] == [] and rid in lore["suggest"][0]      # same_as only for a new one
    assert runbook_merge.queue()[0]["stale"] is False
    lore["match_reply"] = lambda task: {"nodes": _same_ids(task),
                                        "conflicts": [{"incident_node": "lat", "property": "unit", "runbook_value": "ms",
                                                       "incident_value": "s", "reason": "different units"}],
                                        "not_generic": [{"incident_node": "fo", "property": "name", "value": "x",
                                                         "reason": "one incident"}]}
    m = runbook_merge.match("INC0010002", rid)
    assert m["runbook_at"] == before["updated_at"] and "counts" not in lore["match"][0]  # the tallies are not shown
    out = runbook_merge.merge("INC0010002", rid, {"run": "leave_out"}, "the job was only checked")
    rb = runbook_merge.load(rid)
    assert len(rb["nodes"]) == len(before["nodes"])                                    # matched, nothing duplicated
    assert runbook_merge._trigger(rb)["incidents"] == 2 and out["health"]["resolved_rate"] == 1.0
    assert next(n for n in rb["nodes"] if n["id"] == "fo")["counts"]["resolved"] == 2
    assert next(e for e in rb["edges"] if e["type"] == "ON")["incidents"] == 2
    assert [f["kind"] for f in rb["flags"]] == ["conflict", "not_generic"]
    assert next(n for n in rb["nodes"] if n["id"] == "lat")["unit"] == "ms"            # the runbook's value is kept
    r = runbook_merge._latest("INC0010002", "review")
    assert r["runbook_decision"] == "accepted" and r["reason"] == "the job was only checked"
    assert {x["incident_node"]: x["decision"] for x in r["nodes"]}["run"] == "rejected"
    a = runbook_merge.agreement()
    assert a["reviews"] == 2 and a["nodes"]["of"] == 14 and a["nodes"]["accepted"] == 13


def test_an_incident_pulled_again_is_queued_again_and_its_old_tallies_come_out(lore):
    _pull(["INC0010001"])
    runbook_merge.match("INC0010001", None)
    rid = runbook_merge.merge("INC0010001", None, {}, "")["runbook"]
    with pytest.raises(ValueError):
        runbook_merge.merge("INC0010001", rid, {}, "")                                 # merged once only
    src = servicenow.get_incident("INC0010001")
    src["sys_updated_on"] = "2026-12-01T00:00:00Z"
    lake.put(f"{servicenow.PREFIX}INC0010001.json", json.dumps(src))
    lore["suggest_reply"] = lambda task: {"runbook": rid, "same_as": [], "reason": "itself"}
    _pull(["INC0010001"])
    q = runbook_merge.queue()
    assert [x["number"] for x in q] == ["INC0010001"] and q[0]["again"] is True
    lore["match_reply"] = lambda task: {"nodes": _same_ids(task), "conflicts": [], "not_generic": []}
    runbook_merge.match("INC0010001", rid)
    runbook_merge.merge("INC0010001", rid, {}, "")
    rb = runbook_merge.load(rid)
    assert runbook_merge._trigger(rb)["incidents"] == 1                                # taken out, then added again
    assert next(n for n in rb["nodes"] if n["id"] == "fo")["counts"]["resolved"] == 1
    assert "previous_merge" not in runbook_merge._graph("INC0010001")


def test_a_verified_node_is_never_changed_and_a_suggestion_goes_stale_when_a_runbook_changes(lore):
    _pull(["INC0010001"])
    runbook_merge.match("INC0010001", None)
    rid = runbook_merge.merge("INC0010001", None, {}, "")["runbook"]
    rb = runbook_merge.load(rid)
    lat = next(n for n in rb["nodes"] if n["id"] == "lat")
    lat.update(basis="human_verified", unit="")
    runbook_merge.save(rb)
    _pull(["INC0010002"])
    rb["updated_at"] = "2999-01-01T00:00:00+00:00"                                      # someone changed the runbook
    runbook_merge.save(rb)
    assert runbook_merge.queue()[0]["stale"] is True
    lore["match_reply"] = lambda task: {"nodes": _same_ids(task), "conflicts": [], "not_generic": []}
    runbook_merge.match("INC0010002", rid)
    runbook_merge.merge("INC0010002", rid, {}, "")
    assert next(n for n in runbook_merge.load(rid)["nodes"] if n["id"] == "lat")["unit"] == ""   # left as verified


def test_a_merge_needs_a_match_to_the_runbook_chosen(lore):
    _pull(["INC0010001"])
    with pytest.raises(ValueError):
        runbook_merge.merge("INC0010001", "rb-other", {}, "")                         # matched to a new one, not this


def test_one_click_approve_and_an_out_of_date_row_is_worked_out_again(lore):
    _pull(["INC0010001"])
    assert runbook_merge.queue()[0]["stale"] is False                                 # ready at ingest
    assert runbook_merge.queue()[0]["would"] == {"matched": 0, "new": 7, "conflicts": 0, "not_generic": 0}
    rid = runbook_merge.approve("INC0010001")["runbook"]
    lore["suggest_reply"] = lambda task: {"runbook": rid, "same_as": [], "reason": "the same problem"}
    lore["match_reply"] = lambda task: {"nodes": _same_ids(task), "conflicts": [], "not_generic": []}
    _pull(["INC0010002", "INC0010003"])
    q = {x["number"]: x for x in runbook_merge.queue()}
    assert q["INC0010002"]["runbook_label"] == "a trigger of INC0010001" and q["INC0010002"]["runbook_incidents"] == 1
    assert q["INC0010002"]["would"]["matched"] == 7 and not q["INC0010003"]["stale"]
    runbook_merge.approve("INC0010002")
    assert runbook_merge._trigger(runbook_merge.load(rid))["incidents"] == 2
    assert runbook_merge.queue()[0]["stale"] is True                                  # its runbook changed
    with pytest.raises(ValueError):
        runbook_merge.approve("INC0010003")
    runbook_merge.prepare("INC0010003")
    runbook_merge.approve("INC0010003")
    assert runbook_merge._trigger(runbook_merge.load(rid))["incidents"] == 3 and runbook_merge.queue() == []
    assert runbook_merge.agreement()["runbook"]["rate"] == 1.0


def test_merging_into_another_runbook_than_suggested_is_matched_then_recorded_as_changed(lore):
    _pull(["INC0010001"])
    rid = runbook_merge.approve("INC0010001")["runbook"]
    _pull(["INC0010002"])            # suggested: a new runbook (the stub says none)
    lore["match_reply"] = lambda task: {"nodes": _same_ids(task), "conflicts": [], "not_generic": []}
    runbook_merge.merge_into("INC0010002", rid)
    assert runbook_merge._trigger(runbook_merge.load(rid))["incidents"] == 2 and len(lore["match"]) == 1
    r = runbook_merge._latest("INC0010002", "review")
    assert r["suggested_runbook"] is None and r["chosen_runbook"] == rid and r["runbook_decision"] == "changed"
