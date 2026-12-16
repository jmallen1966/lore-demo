"""Maintain: a person's change to one entity through the assistant, proposed with a preview and committed on the
canvas. A retirement by a person stands through loads and takes the entity out of the pictures; a field set this
way is the person's and heads the trust order."""
import pytest

from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.ports.graph import Scope
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from tests.test_onboarding import CMDB, admin, cmdb_mapping, nested_lake, stack

SCOPE = Scope("c", "all")


def person(user="a", role="administrator"):
    return RequestContext(user_id=user, roles=(role,), client_id="c", channel="web")


def model(user="a", role="administrator"):
    return RequestContext(user_id=user, roles=(role,), client_id="c", channel="mcp", calling_agent="assistant")


def loaded():
    work, graph = InMemoryObjectStore(), InMemoryGraphStore()
    d = stack(nested_lake(), work, graph)
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person(), "mapping_approve_draft", CMDB)
    d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})
    return d, work, graph


def commit(d, c, out):
    return d.run(c, "review_approve_action", {"action_id": out["pending_action"]})["result"]


def test_a_retirement_is_proposed_with_what_it_takes_out_then_stands_through_a_load_until_a_person_reverses_it():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    other = d.run(model(), "explore_search_entities", {"query": "thing-03"})["entities"][0]
    graph.link(SCOPE, "DEPENDS_ON", other["id"], hit["id"], {}, "r-test")
    before = graph.link_counts(SCOPE, [hit["id"]])[hit["id"]]
    assert before >= 1 and hit["id"] in [r["other_id"] for r in d.run(model(), "explore_get_entity", {"entity_id": other["id"]})["relationships"]]
    out = d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "status": "retired"})
    assert out["title"] == f"Retire {hit['name']}" and out["preview"]["change"] == "status"
    assert out["preview"]["changes"] == [{"field": "status", "from_value": "active", "to_value": "retired"}] and out["preview"]["links"] == before
    assert graph.get_entity(SCOPE, hit["id"]).fields["status"] == "active"           # nothing moved yet
    done = commit(d, person(), out)
    assert done["change"] == "status" and done["status"] == "retired" and done["source"] == "human"
    card = d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})
    assert card["status"] == "retired" and card["status_by"] == "human"
    assert d.run(model(), "explore_search_entities", {"query": "thing-02"})["total"] == 0
    assert hit["id"] not in [r["other_id"] for r in d.run(model(), "explore_get_entity", {"entity_id": other["id"]})["relationships"]]
    d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})                                           # the source still reports it
    assert graph.get_entity(SCOPE, hit["id"]).fields["status"] == "retired"
    with pytest.raises(OperationError) as e:
        d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "status": "retired"})
    assert e.value.code == "nothing_to_change"
    out = d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "status": "active"})
    assert out["title"] == f"Bring {hit['name']} back"
    assert commit(d, person(), out)["status"] == "active"
    assert d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})["status_by"] == ""


def test_a_field_set_this_way_is_the_persons_and_the_preview_shows_the_value_it_replaces():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    was = d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})["fields"].get("tier", "")
    out = d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "field": "tier", "value": "0"})
    assert out["title"] == f"Set tier of {hit['name']} to 0"
    assert out["preview"] == {"title": out["title"], "entity_id": hit["id"], "type": "Service", "name": hit["name"], "change": "fields",
                              "changes": [{"field": "tier", "from_value": str(was), "to_value": "0"}],
                              "links": graph.link_counts(SCOPE, [hit["id"]])[hit["id"]]}
    done = commit(d, person(), out)
    assert done["fields"] == {"tier": "0"} and done["status"] == "active"
    card = d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})
    assert card["fields"]["tier"] == "0" and card["field_sources"]["tier"] == "human"
    d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})
    assert d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})["fields"]["tier"] == "0"
    # several fields in one proposal, each shown old and new, one commit
    out = d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "fields": {"description": "Scores card payments for fraud.", "tier": "1", "repo": "git://cards/fraud"}})
    assert out["title"] == f"Set description, tier and repo of {hit['name']}"
    assert out["preview"]["changes"] == [{"field": "description", "from_value": "Synthetic item 2", "to_value": "Scores card payments for fraud."},
                                         {"field": "tier", "from_value": "0", "to_value": "1"},
                                         {"field": "repo", "from_value": "", "to_value": "git://cards/fraud"}]
    done = commit(d, person(), out)
    assert done["fields"] == {"description": "Scores card payments for fraud.", "tier": "1", "repo": "git://cards/fraud"}
    card = d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})
    assert card["fields"]["description"] == "Scores card payments for fraud." and card["fields"]["tier"] == "1"
    assert {card["field_sources"][f] for f in ("description", "tier", "repo")} == {"human"}
    with pytest.raises(OperationError) as e:
        d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "fields": {"tier": "1", "category": "x"}})   # one already so
    assert e.value.code == "nothing_to_change"


def test_the_change_is_one_thing_on_an_entity_that_exists_and_a_committed_change_binds_to_the_entity_as_it_was():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    for args, code in (({"entity_id": "nope", "status": "retired"}, "no_such_entity"),
                       ({"entity_id": hit["id"]}, "nothing_to_change"),
                       ({"entity_id": hit["id"], "status": "retired", "field": "tier", "value": "1"}, "nothing_to_change"),
                       ({"entity_id": hit["id"], "status": "gone"}, "nothing_to_change"),
                       ({"entity_id": hit["id"], "field": "colour", "value": "red"}, "no_such_field"),
                       ({"entity_id": hit["id"], "field": "kind", "value": "business"}, "no_such_field")):
        with pytest.raises(OperationError) as e:
            d.run(model(), "maintain_update_entity", args)
        assert e.value.code == code, args
    assert work.list("pending/") == []
    out = d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "field": "tier", "value": "0"})
    d.run(admin(), "review_update_field", {"entity_id": hit["id"], "field": "tier", "value": "2"})  # the entity moved meanwhile
    with pytest.raises(OperationError) as e:
        commit(d, person(), out)
    assert e.value.code == "action_void"


def test_editors_and_administrators_maintain_and_every_role_decides_its_own_proposals():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    for role in ("viewer", "reviewer"):
        with pytest.raises(NotAuthorized):
            d.run(model(role=role), "maintain_update_entity", {"entity_id": hit["id"], "status": "retired"})
    out = d.run(model("ed", "editor"), "maintain_update_entity", {"entity_id": hit["id"], "status": "retired"})
    assert commit(d, person("ed", "editor"), out)["status"] == "retired"
    tools = {t["name"] for g in d.run(model(role="editor"), "explore_get_status", {})["tools"] for t in g["tools"]}
    assert "maintain_update_entity" in tools and "review_approve_action" in tools and "review_approve_match" not in tools
    assert "review_approve_action" in {t["name"] for g in d.run(person(role="viewer"), "explore_get_status", {})["tools"] for t in g["tools"]}


def test_a_removal_is_proposed_with_both_ends_and_the_sources_then_the_link_is_out_of_the_cards_and_stays_out():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    other = d.run(model(), "explore_search_entities", {"query": "thing-03"})["entities"][0]
    graph.link(SCOPE, "DEPENDS_ON", other["id"], hit["id"], {}, "r-test", "servicenow")
    args = {"type": "DEPENDS_ON", "from_id": other["id"], "to_id": hit["id"]}
    for bad, code in (({**args, "from_id": "nope"}, "no_such_entity"),
                      ({**args, "from_id": hit["id"], "to_id": other["id"]}, "no_such_relationship"),
                      ({**args, "type": "OWNED_BY"}, "no_such_relationship")):
        with pytest.raises(OperationError) as e:
            d.run(model(), "maintain_delete_relationship", bad)
        assert e.value.code == code, bad
    out = d.run(model(), "maintain_delete_relationship", args)
    assert out["title"] == f"Remove DEPENDS_ON from {other['name']} to {hit['name']}"
    assert out["preview"] == {"title": out["title"], "type": "DEPENDS_ON", "from_id": other["id"], "from_name": other["name"], "to_id": hit["id"],
                              "to_name": hit["name"], "sources": ["servicenow"]}
    def depends():
        return [r["other_id"] for r in d.run(model(), "explore_get_entity", {"entity_id": other["id"]})["relationships"] if r["type"] == "DEPENDS_ON"]
    assert hit["id"] in depends()
    done = commit(d, person(), out)
    assert done["source"] == "human" and done["from_name"] == other["name"]
    assert hit["id"] not in depends()
    graph.link(SCOPE, "DEPENDS_ON", other["id"], hit["id"], {}, "r-again", "servicenow")   # a load still reports it
    assert hit["id"] not in depends()
    with pytest.raises(OperationError) as e:
        d.run(model(), "maintain_delete_relationship", args)                             # already out
    assert e.value.code == "no_such_relationship"


def test_administrators_list_what_people_decided_and_the_card_carries_its_removed_relationships():
    d, work, graph = loaded()
    hit = d.run(model(), "explore_search_entities", {"query": "thing-02"})["entities"][0]
    other = d.run(model(), "explore_search_entities", {"query": "thing-03"})["entities"][0]
    third = d.run(model(), "explore_search_entities", {"query": "thing-04"})["entities"][0]
    assert d.run(model(), "admin_list_decisions", {}) == {"retired": 0, "corrected": 0, "removed": 0, "entities": [], "relationships": []}
    graph.link(SCOPE, "DEPENDS_ON", other["id"], hit["id"], {}, "r-test", "servicenow")
    commit(d, person(), d.run(model(), "maintain_delete_relationship", {"type": "DEPENDS_ON", "from_id": other["id"], "to_id": hit["id"]}))
    commit(d, person(), d.run(model(), "maintain_update_entity", {"entity_id": third["id"], "status": "retired"}))
    commit(d, person(), d.run(model(), "maintain_update_entity", {"entity_id": hit["id"], "field": "tier", "value": "0"}))
    out = d.run(model(), "admin_list_decisions", {})
    assert (out["retired"], out["corrected"], out["removed"]) == (1, 1, 1)
    assert [(e["name"], e["retired_by_person"], e["fields"]) for e in out["entities"]] == [(hit["name"], False, {"tier": "0"}), (third["name"], True, {})]
    assert out["relationships"] == [{"type": "DEPENDS_ON", "from_id": other["id"], "from_name": other["name"], "to_id": hit["id"],
                                     "to_name": hit["name"], "sources": ["servicenow"]}]
    card = d.run(model(), "explore_get_entity", {"entity_id": hit["id"]})
    assert card["removed"] == [{"type": "DEPENDS_ON", "direction": "in", "other_id": other["id"], "other_type": "Service",
                                "other_name": other["name"], "sources": ["servicenow"]}]
    assert d.run(model(), "explore_get_entity", {"entity_id": other["id"]})["removed"][0]["direction"] == "out"
    assert d.run(model(role="reviewer"), "admin_list_decisions", {})["removed"] == 1     # a reviewer may audit too
    for role in ("viewer", "editor"):
        with pytest.raises(NotAuthorized):
            d.run(model(role=role), "admin_list_decisions", {})


def test_a_creation_is_proposed_with_the_entities_whose_names_look_the_same_then_made_under_human_and_left_alone_by_loads():
    d, work, graph = loaded()
    for bad, code in (({"type": "Gadget", "name": "x"}, "no_such_type"),
                      ({"type": "Service", "name": "x"}, "no_such_kind"),
                      ({"type": "Service", "kind": "gizmo", "name": "x"}, "no_such_kind"),
                      ({"type": "Service", "kind": "technical", "name": "x", "fields": {"colour": "red"}}, "no_such_field"),
                      ({"type": "Service", "kind": "technical", "name": "x", "fields": {"name": "y"}}, "no_such_field")):
        with pytest.raises(OperationError) as e:
            d.run(model(), "maintain_create_entity", bad)
        assert e.value.code == code, bad
    assert work.list("pending/") == []
    args = {"type": "Service", "kind": "technical", "name": "Thing 02 Billing", "fields": {"tier": "2"}}
    out = d.run(model(), "maintain_create_entity", args)
    assert out["title"] == "Create technical service Thing 02 Billing"
    assert out["preview"]["same_name"] == [] and out["preview"]["fields"] == {"tier": "2"}
    alike = d.run(model(), "maintain_create_entity", {"type": "Service", "kind": "technical", "name": "thing-02"})["preview"]["same_name"]
    assert [a["name"] for a in alike] == ["thing-02"] and alike[0]["sources"] == ["servicenow"]
    before = sum(graph.count(SCOPE).values())
    done = commit(d, person(), out)
    assert done["source"] == "human" and done["name"] == "Thing 02 Billing" and sum(graph.count(SCOPE).values()) == before + 1
    card = d.run(model(), "explore_get_entity", {"entity_id": done["entity_id"]})
    assert card["kind"] == "technical" and card["fields"]["tier"] == "2" and card["field_sources"] == {"name": "human", "kind": "human", "tier": "human"}
    assert card["source_keys"] == [f"human:{done['entity_id']}"]
    d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})
    assert d.run(model(), "explore_get_entity", {"entity_id": done["entity_id"]})["status"] == "active"
    assert d.run(model(), "explore_search_entities", {"query": "billing"})["total"] == 1
    assert d.run(model(), "admin_list_decisions", {})["corrected"] == 1          # a hand-made entity is a decision too
