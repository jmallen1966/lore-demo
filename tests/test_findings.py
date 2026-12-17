"""Findings: what code finds wrong with the graph as loaded, in four kinds, each packed with what a judge needs.
Nothing is written; editors, reviewers and administrators read it, viewers do not."""
import json

import pytest

from app.adapters.embed.trigram import TrigramEmbedder
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.adapters.fakes.vector import InMemoryVectorStore
from app.core.dispatcher import Dispatcher
from app.core.dispatcher.pending import PendingActions
from app.core.ports.graph import Scope
from app.core.schema import load
from app.core.services.embedding import rebuild
from app.core.services.onboarding.ingest import Run
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from app.wiring import build_registry

SCOPE = Scope("c", "all")


def ctx(role="administrator"):
    return RequestContext(user_id=f"dev-{role}", roles=(role,), client_id="c", channel="web")


def load_of(work, source, dataset, run, entities, relationships=()):
    """A load as a run writes it: the records and relationships each source gave, and the run summary."""
    work.put(f"loads/{source}/{dataset}/{run}/entities.jsonl",
             "\n".join(json.dumps({"target": t, "key": k, "fields": f}) for t, k, f in entities).encode())
    work.put(f"loads/{source}/{dataset}/{run}/relationships.jsonl", "\n".join(json.dumps(r) for r in relationships).encode())
    summary = Run(run_id=run, source=source, dataset=dataset, snapshot="", mapping_version="v1", started_by="a",
                  status="applied", rows_in={}, entities=len(entities), relationships=len(relationships), rejected=0,
                  by_target={}, by_type={}, rejects=[])
    work.put(f"loads/{source}/{dataset}/{run}/run.json", summary.model_dump_json().encode())


def estate(indexed=True):
    """A service owned by its team; a near-spelt service from another source with no links; the service's tier
    given differently by its two sources; and a load whose owner link named a team the pull did not carry."""
    graph, work, vectors, embedder = InMemoryGraphStore(load()), InMemoryObjectStore(), InMemoryVectorStore(), TrigramEmbedder()
    sn = {"kind": "technical", "name": "payments-api", "tier": "2 - somewhat critical"}
    it = {"kind": "technical", "name": "payments-api", "tier": "1 - critical"}
    graph.upsert_entity(SCOPE, "p1", "Service", sn, "servicenow", "ci1", "r1", ["servicenow", "itsi"])
    graph.upsert_entity(SCOPE, "p1", "Service", it, "itsi", "k1", "r2", ["servicenow", "itsi"])
    graph.upsert_entity(SCOPE, "t1", "Contact", {"kind": "team", "name": "payments team"}, "servicenow", "g1", "r1")
    graph.upsert_entity(SCOPE, "p2", "Service", {"kind": "technical", "name": "payments api svc"}, "backstage", "b2", "r3")
    graph.link(SCOPE, "OWNED_BY", "p1", "t1", {}, "r1", source="servicenow")
    load_of(work, "servicenow", "cmdb", "r1", [("Service/technical", "ci1", sn), ("Contact/team", "g1", {"kind": "team", "name": "payments team"})],
            [{"type": "OWNED_BY", "from_key": "ci1", "to_key": "g1", "properties": {}, "from_target": "Service/technical", "to_target": "Contact/team"},
             {"type": "OWNED_BY", "from_key": "ci1", "to_key": "g9", "properties": {}, "from_target": "Service/technical", "to_target": "Contact/team"},
             {"type": "DEPENDS_ON", "from_key": "nope", "to_key": "none", "properties": {}, "from_target": "Service/technical", "to_target": "Service/technical"}])
    load_of(work, "itsi", "services", "r2", [("Service/technical", "k1", it)])
    if indexed:
        rebuild(vectors, embedder, load(), graph, SCOPE)
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), work, graph, vectors=vectors if indexed else None,
                                  embedder=embedder if indexed else None), InMemoryAuditSink(), PendingActions(work, graph))
    return d, graph, work


def test_the_four_kinds_each_carry_what_a_judge_needs_and_a_dismissal_hides_one():
    d, graph, work = estate()
    out = d.run(ctx("editor"), "quality_list_findings", {})
    assert out["counts"] == {"duplicates": 1, "orphans": 1, "conflicts": 1, "loose_ends": 1} and out["total"] == 4
    dup, orphan, conflict, loose = out["findings"]
    # the pair the similar rule puts together, with the work list's item id
    assert dup["finding_id"] == "duplicates:p1:p2" and dup["rule"] == ["similar"] and dup["score"] > 0.8
    assert (dup["subject"]["id"], dup["other"]["id"], dup["other"]["sources"]) == ("p1", "p2", ["backstage"])
    assert dup["finding_id"] in [i["item_id"] for i in d.run(ctx(), "review_list_work", {})["items"]]
    # the unlinked service, with its nearest of any type and how the schema could connect them
    assert orphan["finding_id"] == "orphans:p2" and orphan["subject"]["name"] == "payments api svc" and orphan["neighbours"]
    near = {n["id"]: n for n in orphan["neighbours"]}
    assert set(near) == {"p1", "t1"} and near["p1"]["score"] > near["t1"]["score"] > 0
    assert near["t1"]["ways"] == [{"type": "OWNED_BY", "direction": "out"}]                   # a service to its team
    assert {(w["type"], w["direction"]) for w in near["p1"]["ways"]} >= {("DEPENDS_ON", "out"), ("DEPENDS_ON", "in")}
    # the tier the two sources give differently, the trust order's pick named
    assert (conflict["finding_id"].startswith("conflicts:p1:tier:"), conflict["field"], conflict["current"]) == (True, "tier", "servicenow")
    assert [(v["source"], v["value"]) for v in conflict["values"]] == [("servicenow", "2 - somewhat critical"), ("itsi", "1 - critical")]
    # the owner link whose team the pull lacked: the service is the subject, the nearest teams are offered
    assert loose["finding_id"] == "loose_ends:servicenow/cmdb:OWNED_BY:to:g9"
    assert (loose["subject"]["id"], loose["relationship"], loose["end"], loose["missing"], loose["target"]) == ("p1", "OWNED_BY", "to", "g9", "Contact")
    assert [(n["id"], n["type"], n["ways"]) for n in loose["neighbours"]] == [("t1", "Contact", [{"type": "OWNED_BY", "direction": "out"}])]
    # a row with neither end in the graph is not a finding: there is nothing to hang it on
    assert "nope" not in json.dumps(out)
    # dismissed on the work list, the pair stays out here too
    d.run(ctx(), "review_delete_work", {"item_id": "duplicates:p1:p2"})
    again = d.run(ctx("reviewer"), "quality_list_findings", {})
    assert again["counts"]["duplicates"] == 0 and again["total"] == 3


def test_one_kind_one_type_a_page_and_the_refusals():
    d, graph, work = estate()
    orphans = d.run(ctx(), "quality_list_findings", {"kind": "orphans"})
    assert orphans["total"] == 1 and [f["kind"] for f in orphans["findings"]] == ["orphans"]
    assert orphans["counts"]["conflicts"] == 1                                                   # every kind is counted
    contacts = d.run(ctx(), "quality_list_findings", {"type": "Contact"})
    assert contacts["total"] == 0 and contacts["counts"] == {"duplicates": 0, "orphans": 0, "conflicts": 0, "loose_ends": 0}
    page = d.run(ctx(), "quality_list_findings", {"limit": 2, "offset": 2})
    assert (page["total"], page["offset"], [f["kind"] for f in page["findings"]]) == (4, 2, ["conflicts", "loose_ends"])
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "quality_list_findings", {"kind": "gaps"})
    assert e.value.code == "invalid_input"
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "quality_list_findings", {"type": "Gadget"})
    assert e.value.code == "no_such_type"
    with pytest.raises(NotAuthorized):
        d.run(ctx("viewer"), "quality_list_findings", {})


def test_without_an_index_the_findings_stand_and_the_neighbours_are_empty():
    d, graph, work = estate(indexed=False)
    out = d.run(ctx(), "quality_list_findings", {})
    assert out["counts"] == {"duplicates": 0, "orphans": 1, "conflicts": 1, "loose_ends": 1}     # no similar pair without the index
    assert [f["neighbours"] for f in out["findings"]] == [[], [], []]


def test_a_fix_is_proposed_on_a_finding_as_the_persons_via_the_assistant_and_the_finding_carries_it():
    d, graph, work = estate()
    agent = RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")
    # an orphan: the same person as a neighbour of its type, or a link to a neighbour under a way the finding lists
    p = d.run(agent, "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "link", "other_id": "t1", "relationship": "OWNED_BY",
                                            "direction": "out", "reason": "the team's name is in the service's name"})
    assert (p["kind"], p["subject_id"], p["fix"], p["other_id"], p["other_name"], p["relationship"], p["direction"], p["status"]) == \
        ("orphans", "p2", "link", "t1", "payments team", "OWNED_BY", "out", "proposed")
    assert p["judged_by"] == "dev-administrator via assistant" and p["proposal_id"] and p["created"]
    f = next(x for x in d.run(ctx(), "quality_list_findings", {"kind": "orphans"})["findings"] if x["finding_id"] == "orphans:p2")
    assert f["proposal"]["proposal_id"] == p["proposal_id"]
    with pytest.raises(OperationError) as e:
        d.run(agent, "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "leave", "reason": "again"})
    assert e.value.code == "already_proposed"
    # a loose end: the relationship and the direction are the finding's own, the neighbour is named
    q = d.run(agent, "quality_propose_fix", {"finding_id": "loose_ends:servicenow/cmdb:OWNED_BY:to:g9", "fix": "link", "other_id": "t1",
                                            "reason": "the one team of the pull"})
    assert (q["relationship"], q["direction"], q["other_id"]) == ("OWNED_BY", "out", "t1")
    # what is refused: a pair, a finding that is not there, a neighbour or a way or a source the finding does not list, an editor
    c = next(x for x in d.run(ctx(), "quality_list_findings", {"kind": "conflicts"})["findings"])
    for args, code in [({"finding_id": "duplicates:p1:p2", "fix": "leave", "reason": "x"}, "use_match"),
                       ({"finding_id": "orphans:nobody", "fix": "leave", "reason": "x"}, "no_such_finding"),
                       ({"finding_id": "gaps:p2", "fix": "leave", "reason": "x"}, "no_such_finding"),
                       ({"finding_id": "orphans:p2", "fix": "mend", "reason": "x"}, "invalid_input"),
                       ({"finding_id": "orphans:p2", "fix": "leave", "reason": " "}, "invalid_input"),
                       ({"finding_id": c["finding_id"], "fix": "link", "other_id": "t1", "reason": "x"}, "invalid_input"),
                       ({"finding_id": c["finding_id"], "fix": "source", "source": "backstage", "reason": "x"}, "invalid_input")]:
        with pytest.raises(OperationError) as e:
            d.run(agent, "quality_propose_fix", args)
        assert e.value.code == code, args
    with pytest.raises(NotAuthorized):
        d.run(ctx("editor"), "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "leave", "reason": "x"})
    # a conflict: whose value stands
    r = d.run(agent, "quality_propose_fix", {"finding_id": c["finding_id"], "fix": "source", "source": "itsi", "reason": "the monitoring tool rates it"})
    assert (r["field"], r["source"], r["fix"]) == ("tier", "itsi", "source")


def test_a_same_fix_needs_a_neighbour_of_the_subjects_type_and_a_link_a_way_the_schema_allows():
    d, graph, work = estate()
    with pytest.raises(OperationError) as e:            # the team is not a service
        d.run(ctx(), "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "same", "other_id": "t1", "reason": "x"})
    assert e.value.code == "invalid_input"
    with pytest.raises(OperationError) as e:            # a service is not owned by a service
        d.run(ctx(), "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "link", "other_id": "p1", "relationship": "OWNED_BY",
                                             "direction": "out", "reason": "x"})
    assert e.value.code == "invalid_input"
    with pytest.raises(OperationError) as e:            # not a neighbour the finding lists
        d.run(ctx(), "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "same", "other_id": "zz", "reason": "x"})
    assert e.value.code == "invalid_input"
    p = d.run(ctx(), "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "same", "other_id": "p1", "reason": "one api under two spellings"})
    assert (p["fix"], p["other_id"], p["judged_by"]) == ("same", "p1", "dev-administrator")


def test_approving_a_fix_makes_the_write_it_names_and_the_decision_is_a_persons():
    d, graph, work = estate()
    agent = RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")
    propose = lambda **a: d.run(agent, "quality_propose_fix", {"reason": "x", **a})["proposal_id"]
    # link: the relationship is written under the source human, and the orphan is one no more
    link = propose(finding_id="orphans:p2", fix="link", other_id="t1", relationship="OWNED_BY", direction="out")
    out = d.run(ctx(), "quality_approve_fix", {"proposal_id": link})
    assert (out["status"], out["decided_by"]) == ("approved", "dev-administrator") and out["decided_at"]
    rels = d.run(ctx(), "explore_get_entity", {"entity_id": "p2"})["relationships"]
    assert [(r["type"], r["direction"], r["other_id"], r["sources"]) for r in rels] == [("OWNED_BY", "out", "t1", ["human"])]
    assert d.run(ctx(), "quality_list_findings", {"kind": "orphans"})["total"] == 0
    with pytest.raises(OperationError) as e:
        d.run(ctx(), "quality_approve_fix", {"proposal_id": link})
    assert e.value.code == "already_decided"
    # source: the chosen source's value lands as the person's correction, and the conflict is settled
    c = next(x for x in d.run(ctx(), "quality_list_findings", {"kind": "conflicts"})["findings"])
    src = propose(finding_id=c["finding_id"], fix="source", source="itsi")
    d.run(ctx(), "quality_approve_fix", {"proposal_id": src})
    card = d.run(ctx(), "explore_get_entity", {"entity_id": "p1"})
    assert card["fields"]["tier"] == "1 - critical" and card["field_sources"]["tier"] == "human"
    assert d.run(ctx(), "quality_list_findings", {"kind": "conflicts"})["total"] == 0
    # leave: the finding is dismissed by its id
    loose = propose(finding_id="loose_ends:servicenow/cmdb:OWNED_BY:to:g9", fix="leave")
    d.run(ctx(), "quality_approve_fix", {"proposal_id": loose})
    assert d.run(ctx(), "quality_list_findings", {"kind": "loose_ends"})["total"] == 0 and work.get("work/dismissed.json")
    # same: the subject joins its neighbour as an approved match does, and a match proposal records it
    d2, graph2, work2 = estate()
    same = d2.run(agent, "quality_propose_fix", {"finding_id": "orphans:p2", "fix": "same", "other_id": "p1", "reason": "one api"})["proposal_id"]
    d2.run(ctx(), "quality_approve_fix", {"proposal_id": same})
    assert graph2.get_entity(SCOPE, "p2") is None or graph2.get_entity(SCOPE, "p2").fields.get("status") != "active"
    kept = d2.run(ctx(), "explore_get_entity", {"entity_id": "p1"})
    assert "backstage:b2" in kept["source_keys"]
    [m] = d2.run(ctx(), "review_get_matches", {"status": "approved"})["proposals"]
    assert (m["a_id"], m["b_id"], m["judgement"], m["status"], m["rule"], m["decided_by"]) == ("p1", "p2", "same", "approved", [], "dev-administrator")
    assert d2.run(ctx(), "quality_list_findings", {})["counts"]["orphans"] == 0
    # the decision is a person's in the panel: not an agent's, not an editor's, and never for a model
    with pytest.raises(OperationError) as e:
        d2.run(ctx(), "quality_approve_fix", {"proposal_id": "nope"})
    assert e.value.code == "no_such_proposal"
    with pytest.raises(NotAuthorized):
        d2.run(ctx("editor"), "quality_approve_fix", {"proposal_id": same})
    with pytest.raises(NotAuthorized):
        d2.run(agent, "quality_approve_fix", {"proposal_id": same})
