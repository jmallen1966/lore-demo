"""Matching across sources is reviewed, never done by a load: candidates found by code, judged by the assistant,
decided by a person in the panel, and undone by a person."""
import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.schema import load
from app.shared.context import RequestContext
from app.shared.errors import LoreError, OperationError
from app.wiring import build_registry

SCOPE = Scope("c", "all")


def person():
    return RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")


def assistant():
    return RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")


def two_payments():
    graph = InMemoryGraphStore(load())
    graph.upsert_entity(SCOPE, "p1", "Service", {"kind": "technical", "name": "payments-api", "tier": "2"}, "servicenow", "1", "r1")
    graph.upsert_entity(SCOPE, "p2", "Service", {"kind": "technical", "name": "Payments API", "description": "Authorizes"}, "itsi", "9", "r2")
    graph.upsert_entity(SCOPE, "db", "Service", {"kind": "technical", "name": "payments-db"}, "servicenow", "2", "r1")
    graph.upsert_entity(SCOPE, "sig", "Signal", {"kind": "kpi", "name": "Error rate"}, "itsi", "s1", "r2")
    graph.upsert_entity(SCOPE, "o1", "Service", {"kind": "technical", "name": "orders"}, "servicenow", "3", "r1")
    graph.upsert_entity(SCOPE, "o2", "Service", {"kind": "technical", "name": "Orders"}, "servicenow", "4", "r1")   # one source: never a pair
    graph.link(SCOPE, "DEPENDS_ON", "p1", "db", {}, "r1", source="servicenow")
    graph.link(SCOPE, "HAS", "p2", "sig", {}, "r2", source="itsi")
    work = InMemoryObjectStore()
    return Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph), InMemoryAuditSink()), graph, work


def test_candidates_are_found_by_the_rules_judged_by_the_assistant_and_decided_by_a_person():
    d, graph, work = two_payments()
    out = d.run(assistant(), "review_list_candidates", {})
    assert [(c["type"], c["rule"], c["a"]["id"], c["b"]["id"]) for c in out["candidates"]] == [("Service", ["kind", "name"], "p1", "p2")]
    assert (out["total"], out["offset"]) == (1, 0)
    assert d.run(assistant(), "review_list_candidates", {"offset": 1}) == {"type": "", "total": 1, "offset": 1, "candidates": []}
    assert out["candidates"][0]["a"] == {"id": "p1", "name": "payments-api", "type": "Service", "kind": "technical",
                                         "sources": ["servicenow"], "fields": {"tier": "2"}}
    with pytest.raises(LoreError):
        d.run(assistant(), "review_approve_match", {"a_id": "p1", "b_id": "p2"})          # never a model's
    p = d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "same",
                                                      "reason": "same folded name, same kind, ITSI signals fit"})
    assert (p["status"], p["judgement"], p["judged_by"], p["rule"]) == ("proposed", "same", "dev-admin via assistant", ["kind", "name"])
    again = d.run(assistant(), "review_list_candidates", {})["candidates"]
    assert [c["proposal"]["proposal_id"] for c in again] == [p["proposal_id"]]              # the pair now carries its proposal
    assert [x["proposal_id"] for x in d.run(assistant(), "review_get_matches", {})["proposals"]] == [p["proposal_id"]]
    card = d.run(person(), "explore_get_entity", {"entity_id": "p2"})
    assert [x["proposal_id"] for x in card["proposals"]] == [p["proposal_id"]]
    with pytest.raises(OperationError) as e:
        d.run(assistant(), "review_propose_match", {"a_id": "p2", "b_id": "p1", "judgement": "unsure", "reason": "x"})
    assert e.value.code == "already_proposed"
    assert graph.count(SCOPE) == {"Service": 5, "Signal": 1}                              # nothing merged yet
    done = d.run(person(), "review_approve_match", {"proposal_id": p["proposal_id"]})
    assert (done["status"], done["decided_by"]) == ("approved", "dev-admin") and done["decided_at"]
    e = graph.get_entity(SCOPE, "p1")
    assert e.fields["source_keys"] == ["servicenow:1", "itsi:9"] and e.fields["description"] == "Authorizes"
    assert graph.get_entity(SCOPE, "p2") is None
    assert {l.type for l in graph.neighbours(SCOPE, "p1")} == {"DEPENDS_ON", "HAS"}
    assert d.run(person(), "explore_get_entity", {"entity_id": "p1"})["proposals"] == []
    assert d.run(person(), "review_get_matches", {"status": "approved"})["proposals"][0]["proposal_id"] == p["proposal_id"]
    with pytest.raises(OperationError) as e:
        d.run(person(), "review_approve_match", {"proposal_id": p["proposal_id"]})
    assert e.value.code == "already_decided"


def test_a_rejection_marks_both_not_this_and_the_pair_is_never_asked_again():
    d, graph, work = two_payments()
    p = d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "unsure", "reason": "names only"})
    out = d.run(person(), "review_reject_match", {"proposal_id": p["proposal_id"]})
    assert out["status"] == "rejected"
    assert graph.get_entity(SCOPE, "p1").fields["not_this"] == ["p2"] and graph.get_entity(SCOPE, "p2").fields["not_this"] == ["p1"]
    assert d.run(assistant(), "review_list_candidates", {})["candidates"] == []
    with pytest.raises(OperationError) as e:
        d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": "p2", "judgement": "same", "reason": "x"})
    assert e.value.code == "not_this"
    card = d.run(person(), "explore_get_entity", {"entity_id": "p1"})
    (n,) = card["not_this"]
    assert (n["id"], n["name"], n["decided_by"]) == ("p2", "Payments API", person().user_id)
    assert "are not the same thing" in n["decision"] and "Payments API" in n["decision"] and "by " + person().user_id in n["decision"]


def test_a_person_matches_by_hand_and_splits_again():
    d, graph, work = two_payments()
    with pytest.raises(OperationError) as e:
        d.run(person(), "review_approve_match", {"a_id": "p1", "b_id": "sig"})
    assert e.value.code == "different_types"
    done = d.run(person(), "review_approve_match", {"a_id": "p1", "b_id": "p2", "reason": "I know these are one"})
    assert (done["status"], done["judgement"], done["judged_by"], done["reason"]) == ("approved", "same", "dev-admin", "I know these are one")
    assert graph.get_entity(SCOPE, "p1").fields["source_keys"] == ["servicenow:1", "itsi:9"]
    with pytest.raises(OperationError) as e:
        d.run(person(), "review_delete_match", {"entity_id": "p1", "source": "workday"})
    assert e.value.code == "not_merged"
    split = d.run(person(), "review_delete_match", {"entity_id": "p1", "source": "itsi"})
    assert (split["status"], split["judgement"], split["a_id"], split["b_name"], split["b_sources"]) == ("rejected", "different", "p1", "Payments API", ["itsi"])
    new = graph.get_entity(SCOPE, split["b_id"])
    assert new.fields["source_keys"] == ["itsi:9"] and new.fields["description"] == "Authorizes"
    assert graph.get_entity(SCOPE, "p1").fields["source_keys"] == ["servicenow:1"]
    assert [l.type for l in graph.neighbours(SCOPE, split["b_id"])] == ["HAS"]
    assert d.run(assistant(), "review_list_candidates", {})["candidates"] == []           # not this, both ways
    assert d.run(person(), "review_get_matches", {"status": "", "entity_id": "p1"})["proposals"][-1]["proposal_id"] == split["proposal_id"]


def test_a_viewer_or_editor_sees_none_of_the_review_tools():
    d, _, _ = two_payments()
    assert {op.name for op in d.registry.for_roles(("viewer",)) if op.name.startswith("review_")} == {"review_list_work"}
    assert {op.name for op in d.registry.for_roles(("editor",)) if op.name.startswith("review_")} == {      # the pairs, never the judging
        "review_list_work", "review_list_candidates", "review_get_matches"}
    assert {op.name for op in d.registry.for_roles(("reviewer",)) if op.name.startswith("review_")} == {
        "review_list_candidates", "review_propose_match", "review_get_matches", "review_approve_match", "review_approve_group",
        "review_reject_match", "review_delete_match", "review_list_work", "review_delete_work", "review_update_field", "review_approve_entity",
        "review_delete_confirmation"}


def test_a_pair_no_match_rule_pairs_is_refused_and_nothing_is_recorded():
    d, _, work = two_payments()
    with pytest.raises(OperationError) as e:
        d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": "db", "judgement": "different", "reason": "an api and a db"})
    assert e.value.code == "no_rule_pairs_them"
    assert d.run(assistant(), "review_get_matches", {})["proposals"] == []
    assert [k for k in work.list("matches/")] == []


def test_the_vector_index_pairs_names_that_read_alike_and_the_load_and_the_merge_keep_it_in_step():
    """A similar rule on Service: the index pairs payments-api with payments api svc, which no field rule does; a
    load writes the entries; a merge rewrites the kept entity's entry and drops the other's; a decision clears it."""
    from app.adapters.embed.trigram import TrigramEmbedder
    from app.adapters.fakes.vector import InMemoryVectorStore
    from app.core.mapping.apply import Entity, Result
    from app.core.services.embedding import entity_text, rebuild
    from app.core.services.onboarding.ingest import Run, apply_load
    from app.core.dispatcher.pending import PendingActions
    graph, work, vectors, embedder = InMemoryGraphStore(load()), InMemoryObjectStore(), InMemoryVectorStore(), TrigramEmbedder()
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph, vectors=vectors, embedder=embedder),
                   InMemoryAuditSink(), PendingActions(work, graph))
    graph.upsert_entity(SCOPE, "p1", "Service", {"kind": "technical", "name": "payments-api", "repo": "git/pay"}, "servicenow", "1", "r1")
    graph.upsert_entity(SCOPE, "db", "Service", {"kind": "technical", "name": "payments-db"}, "servicenow", "2", "r1")
    assert entity_text(load(), graph.get_entity(SCOPE, "p1")) == "payments-api"                   # the names alone
    assert d.run(assistant(), "review_list_candidates", {})["candidates"] == []                     # nothing indexed yet
    # a load from another source writes its entries; the index then pairs the near spelling, not the other service
    result = Result(rows_in={}, rejects=[], unmapped={}, relationships=[], entities=[
        Entity(target="Service/technical", key="x", fields={"kind": "technical", "name": "payments api svc"}),
        Entity(target="Service/technical", key="z", fields={"kind": "technical", "name": "fraud-scoring"})])
    summary = Run(run_id="r2", source="itsi", dataset="services", snapshot="", mapping_version="v", started_by="a",
                  status="loaded", rows_in={}, entities=2, relationships=0, rejected=0, by_target={}, by_type={}, rejects=[])
    assert apply_load(graph, SCOPE, "itsi", "r2", result, summary, None, vectors, embedder).indexed == 2
    assert vectors.count(SCOPE) == 2
    assert rebuild(vectors, embedder, load(), graph, SCOPE) == 4 and vectors.count(SCOPE) == 4   # the whole graph again
    x = graph.find_by_source_key(SCOPE, "itsi", "x")
    found = d.run(assistant(), "review_list_candidates", {})["candidates"]
    assert [(c["rule"], sorted((c["a"]["id"], c["b"]["id"]))) for c in found] == [(["similar"], sorted(("p1", x)))]
    assert 0.8 <= found[0]["score"] <= 1
    assert d.run(person(), "review_list_work", {"kind": "duplicates"})["items"][0]["detail"].startswith("names alike, 0.8")
    card = d.run(person(), "explore_get_entity", {"entity_id": "p1"})["duplicates"]
    assert [(c["rule"], c["score"] > 0.8) for c in card] == [(["similar"], True)]
    # the assistant may propose it: the similar rule pairs them, so it is not refused
    p = d.run(assistant(), "review_propose_match", {"a_id": "p1", "b_id": x, "judgement": "same", "reason": "one api"})
    assert p["rule"] == ["similar"]
    # approved, the kept entity's entry carries both names and the other's entry is gone
    d.run(person(), "review_approve_match", {"proposal_id": p["proposal_id"]})
    assert vectors.count(SCOPE) == 3 and x not in vectors.get(SCOPE, [x])
    assert vectors.get(SCOPE, ["p1"])["p1"].text == "payments-api | payments api svc"
    assert d.run(assistant(), "review_list_candidates", {})["candidates"] == []
    # deleting the graph clears the index
    out = d.run(person(), "admin_delete_graph", {})
    d.run(person(), "review_approve_action", {"action_id": out["pending_action"]})
    assert vectors.count(SCOPE) == 0


def test_a_similar_pair_stands_only_when_it_is_the_one_pair_between_its_record_and_the_other_source():
    """ITSI's Card Acceptance is near ServiceNow's Card Acceptance and its two offerings: the exact pair stands, the
    near ones go; ITSI's Ledger DB is near two ServiceNow ledger replicas and exact with neither: both go; a near pair
    that is the only pair between its record and that source stands."""
    from app.adapters.embed.trigram import TrigramEmbedder
    from app.adapters.fakes.vector import InMemoryVectorStore
    from app.core.services.embedding import rebuild
    from app.core.dispatcher.pending import PendingActions
    graph, work, vectors, embedder = InMemoryGraphStore(load()), InMemoryObjectStore(), InMemoryVectorStore(), TrigramEmbedder()
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph, vectors=vectors, embedder=embedder),
                   InMemoryAuditSink(), PendingActions(work, graph))
    rows = [("ca", "Card Acceptance", "business", "itsi"), ("sn-ca", "Card Acceptance", "business", "servicenow"),
            ("sn-on", "Card Acceptance - Online", "business", "servicenow"), ("sn-in", "Card Acceptance - In-store", "business", "servicenow"),
            ("ldg", "Ledger DB", "technical", "itsi"), ("l1", "ledger-db-1", "technical", "servicenow"), ("l2", "ledger-db-2", "technical", "servicenow"),
            ("pg", "payments-db-ro-01", "technical", "itsi"), ("sn-pg", "payments-db-ro-1", "technical", "servicenow")]
    for id, name, kind, source in rows:
        graph.upsert_entity(SCOPE, id, "Service", {"kind": kind, "name": name}, source, id, "r1")
    rebuild(vectors, embedder, load(), graph, SCOPE)
    found = d.run(assistant(), "review_list_candidates", {})["candidates"]
    pairs = {(tuple(c["rule"]), tuple(sorted((c["a"]["id"], c["b"]["id"])))) for c in found}
    assert (("kind", "name"), ("ca", "sn-ca")) in pairs                       # the exact pair stands
    assert not any(ids & {"sn-on", "sn-in", "l1", "l2", "ldg"} for _, ids in [(r, set(p)) for r, p in pairs])   # the near ones go
    assert (("similar",), ("pg", "sn-pg")) in pairs                           # the one near pair between its record and the source stands
