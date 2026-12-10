"""Data quality reads: coverage per type, pairs that look like the same thing, and what the sources have stopped
reporting. Nothing is written; editors, reviewers and administrators see them, viewers do not."""
import pytest

from app.shared.errors import NotAuthorized, OperationError
from tests.test_maintain import SCOPE, commit, loaded, model, person
from tests.test_review import assistant, two_payments


def test_coverage_counts_each_fields_presence_per_type_and_the_entities_without_links():
    d, work, graph = loaded()
    out = d.run(model(role="editor"), "quality_get_coverage", {})
    assert {t["type"] for t in out["types"]} == {"Agreement", "Contact", "Service"}
    blocks = {(t["type"], t["kind"]): t for t in out["types"]}
    assert sum(t["total"] for t in out["types"] if t["type"] == "Service") == 19           # one block per kind
    tech = blocks[("Service", "technical")]
    assert tech["total"] > 0 and 0 <= tech["unlinked"] <= tech["total"]
    by = {f["field"]: f for f in tech["fields"]}
    assert "kind" not in by and by["name"]["filled"] == tech["total"] and by["name"]["share"] == 1.0 and by["name"]["required"]
    assert by["lifecycle_state"]["filled"] > 0 and "repo" in by                               # a technical field
    assert "repo" not in {f["field"] for f in blocks[("Service", "business")]["fields"]}       # not a business one
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]     # technical
    assert by["tier"]["filled"] == 0
    commit(d, person(), d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "field": "tier", "value": "1"}))
    tech = next(t for t in d.run(model(), "quality_get_coverage", {"type": "Service"})["types"] if t["kind"] == "technical")
    assert {f["field"]: f["filled"] for f in tech["fields"]}["tier"] == 1
    assert d.run(model(), "quality_get_coverage", {"type": "Signal"})["types"] == []          # none loaded
    with pytest.raises(OperationError) as e:
        d.run(model(), "quality_get_coverage", {"type": "Gadget"})
    assert e.value.code == "no_such_type"


def test_duplicates_are_the_undecided_pairs_across_sources_with_the_judgement_when_one_waits():
    d, graph, work = two_payments()
    out = d.run(assistant(), "quality_list_duplicates", {})
    assert out["total"] == 1 and d.run(assistant(), "quality_list_duplicates", {"type": "Service", "limit": 1})["total"] == 1
    assert out["duplicates"] == [{"type": "Service", "rule": ["kind", "name"], "judgement": "",
                                  "a": {"id": "p1", "name": "payments-api", "kind": "technical", "sources": ["servicenow"]},
                                  "b": {"id": "p2", "name": "Payments API", "kind": "technical", "sources": ["itsi"]}}]
    d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "same", "reason": "one api"})
    assert d.run(assistant(), "quality_list_duplicates", {"type": "Service"})["duplicates"][0]["judgement"] == "same"
    assert d.run(assistant(), "quality_list_duplicates", {"type": "Signal"})["duplicates"] == []


def test_stale_lists_what_a_load_retired_not_what_a_person_did_with_what_still_points_at_it():
    d, work, graph = loaded()
    assert d.run(model(role="reviewer"), "quality_list_stale", {})["total"] == 0
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    other = d.run(model(), "explore_search_entities", {"query": "thing-03"})["entities"][0]
    graph.link(SCOPE, "DEPENDS_ON", other["id"], hit["id"], {}, "r-test", "servicenow")
    commit(d, person(), d.run(model(), "maintain_update_entity", {"entity_id": other["id"], "status": "retired"}))
    gone = graph.retire(SCOPE, "servicenow", "a-run-that-saw-nothing")
    assert gone == 23                                                                      # 24 loaded, one a person retired
    out = d.run(model(), "quality_list_stale", {})
    assert out["total"] == 23 and other["id"] not in [e["id"] for e in out["entities"]]      # a person's retirement is not stale
    assert out["entities"][0]["status"] == "retired" and out["proposals"] == [] and out["pairs"] == []
    assert {e["id"]: e["links"] for e in out["entities"]}[hit["id"]] == 0                   # its only link was to a retired end
    assert d.run(model(), "quality_list_stale", {"type": "Contact"})["total"] == 3


def test_viewers_see_none_of_the_quality_tools_and_the_others_see_all_three():
    d, work, graph = loaded()
    for op in ("quality_get_coverage", "quality_list_duplicates", "quality_list_stale"):
        with pytest.raises(NotAuthorized):
            d.run(model(role="viewer"), op, {})
    for role in ("editor", "reviewer", "administrator"):
        tools = {t["name"] for g in d.run(model(role=role), "explore_get_status", {})["tools"] for t in g["tools"]}
        assert {"quality_get_coverage", "quality_list_duplicates", "quality_list_stale"} <= tools, role
