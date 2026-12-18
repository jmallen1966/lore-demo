"""The judging pass: code finds the pairs nobody has judged, reads both sides in full, sends them to the model with
the owner's prompt, and records each judgement as a proposal recorded as the person's via the assistant; a judgement
that is not one of the three words is left out and counted, a cut-off reply fails, the job runs in the background one
per person, and the pass reaches the core over MCP. Scripted model, fake stores, synthetic data only."""
from __future__ import annotations

import time

import pytest

from app.assistant import judging
from app.assistant.fake import FakeProvider
from app.assistant.provider import ModelReply
from app.assistant.replays import CoreError
from app.shared.context import RequestContext
from tests.test_mappings import DispatcherCore
from tests.test_review import assistant, person, two_payments


def reply(text, stop="end_turn"):
    return ModelReply(text=text, tool_calls=[], stop_reason=stop, blocks=[{"type": "text", "text": text}])


def lines(n: int, judgement: str, reason: str) -> str:
    return f'<judgement pair="{n}">{judgement}</judgement>\n<reason pair="{n}">{reason}</reason>'


def test_the_pass_packs_each_unjudged_pair_in_full_and_records_the_models_judgement_as_a_proposal():
    d, graph, work = two_payments()
    provider = FakeProvider([reply(lines(1, "same", "servicenow 1 and itsi 9 name one api, and nothing conflicts"))])
    result = judging.Judging(DispatcherCore(d, assistant()), provider).run()
    assert result == {"type": "", "kind": "duplicates", "pairs": 1, "judged": {"same": 1, "different": 0, "unsure": 0},
                      "unanswered": 0, "refused": {}, "model_calls": 1}
    task = provider.calls[0][0][0].text
    assert task.startswith("<schema>\nentity type Service:") and task.rstrip().endswith(judging.CLOSING)
    assert judging.prompt_text().strip() in task and task.index("</pair>") < task.index(judging.prompt_text().strip()[:40])
    pair = task[task.index('<pair n="1">'):task.index("</pair>")]
    assert "<paired_by>\nequal kind and name\n</paired_by>" in pair
    assert "sources and keys: servicenow:1" in pair and "sources and keys: itsi:9" in pair
    assert "fields: tier: 2 (from servicenow)" in pair and "description: Authorizes (from itsi)" in pair
    assert "DEPENDS_ON to payments-db (Service, from servicenow)" in pair and "HAS to Error rate (Signal, from itsi)" in pair
    assert pair.count("confirmed: no") == 2 and pair.count("a person has said it is not: nobody has") == 2
    [p] = d.run(person(), "review_get_matches", {})["proposals"]
    assert (p["judgement"], p["reason"], p["judged_by"], p["rule"]) == ("same", "servicenow 1 and itsi 9 name one api, and nothing conflicts",
                                                                         "dev-admin via assistant", ["kind", "name"])
    # judged, the pair is no longer a candidate: a second pass finds nothing and calls no model
    again = judging.Judging(DispatcherCore(d, assistant()), FakeProvider([])).run()
    assert again["pairs"] == 0 and again["model_calls"] == 0
    assert d.run(person(), "review_list_candidates", {})["candidates"][0]["proposal"]["proposal_id"] == p["proposal_id"]


def test_all_runs_every_kind_in_turn_and_names_the_kind_in_each_stage():
    d, graph, work = two_payments()
    provider = FakeProvider([reply(lines(1, "same", "servicenow 1 and itsi 9 name one api, and nothing conflicts"))])
    stages: list[str] = []
    result = judging.Judging(DispatcherCore(d, assistant()), provider).run("", stages.append, kind="all")
    assert result["kind"] == "all" and result["model_calls"] == 2          # the pair, then the estate's two orphans in one batch
    assert [p["kind"] for p in result["passes"]] == ["duplicates", "orphans", "conflicts", "loose_ends"]
    assert result["passes"][0]["judged"]["same"] == 1 and result["passes"][1]["findings"] == 2
    assert all(p["model_calls"] == 0 for p in result["passes"][2:])        # nothing to judge, no call
    assert stages[0] == "duplicates: finding" and "orphans: judging" in stages and stages[-1] == "loose_ends: finding"


def test_a_judgement_outside_the_three_words_or_without_a_reason_is_left_out_and_a_cut_off_reply_fails():
    assert judging.parse_reply(lines(1, "probably", "looks alike") + "\n" + lines(2, "unsure", "  no shared key;\n the owners differ ")
                               + '\n<judgement pair="3">different</judgement>\n<reason pair="3"></reason>') == {
        2: ("unsure", "no shared key; the owners differ")}
    d, graph, work = two_payments()
    result = judging.Judging(DispatcherCore(d, assistant()), FakeProvider([reply(lines(1, "probably", "looks alike"))])).run()
    assert result["unanswered"] == 1 and result["judged"] == {"same": 0, "different": 0, "unsure": 0}
    assert d.run(person(), "review_get_matches", {})["proposals"] == []
    with pytest.raises(RuntimeError, match="cut off"):
        judging.Judging(DispatcherCore(d, assistant()), FakeProvider([reply("", stop="max_tokens")])).run()
    # a proposal the core refuses is counted by its code: here a person decided the pair by hand between finding and recording
    class Deciding(DispatcherCore):
        def run(self, name, arguments):
            if name == "review_propose_match":
                raise CoreError(name, 409, "already_proposed", "Proposal x already pairs them.")
            return super().run(name, arguments)
    result = judging.Judging(Deciding(d, assistant()), FakeProvider([reply(lines(1, "same", "one api"))])).run()
    assert result["refused"] == {"already_proposed": 1} and result["judged"]["same"] == 0


def test_a_pass_runs_in_the_background_one_per_person_and_its_progress_is_its_owners():
    d, graph, work = two_payments()
    jobs = judging.JudgeJobs(FakeProvider([reply(lines(1, "different", "a host and the service on it"))]))
    state = jobs.start(DispatcherCore(d, assistant()), "Service", owner="dev-admin")
    assert "owner" not in state and state["running"] and state["type"] == "Service"
    for _ in range(200):
        s = jobs.status(state["job"], owner="dev-admin")
        if not s["running"]:
            break
        time.sleep(0.02)
    assert s["stage"] == "done" and s["failed"] == "" and s["result"]["judged"]["different"] == 1
    assert jobs.status(state["job"], owner="dev-reviewer") is None and jobs.status("nope", owner="dev-admin") is None
    failing = jobs.start(DispatcherCore(d, assistant()), "Nope", owner="dev-admin")
    for _ in range(200):
        s = jobs.status(failing["job"], owner="dev-admin")
        if not s["running"]:
            break
        time.sleep(0.02)
    assert "no_such_type" in s["failed"] and s["result"] is None


def test_the_pass_reaches_the_core_over_mcp_as_the_person_via_the_assistant(mcp_url, monkeypatch):
    from fastapi.testclient import TestClient
    from app.assistant import service
    monkeypatch.setattr(service.config, "mcp_url", lambda: mcp_url)
    held = service.Assistants()
    user, a = held.for_token("dev-admin")
    core = judging.McpCore(a.tools)
    assert "Service" in core.run("explore_get_schema", {})["entity_types"]
    with pytest.raises(CoreError) as e:
        core.run("explore_get_entity", {"entity_id": "nobody"})
    assert e.value.code == "no_such_entity"
    monkeypatch.setattr(service, "assistants", held)
    client = TestClient(service.app)
    assert client.post("/judgements", json={}, headers={"X-Lore-Token": "nobody-the-core-knows"}).status_code == 401
    state = client.post("/judgements", json={"type": ""}, headers={"X-Lore-Token": "dev-admin"}).json()
    assert state["job"] and "owner" not in state
    for _ in range(200):
        s = client.get(f"/judgements/{state['job']}", headers={"X-Lore-Token": "dev-admin"}).json()
        if not s["running"]:
            break
        time.sleep(0.02)
    assert s["failed"] == "" and s["result"]["pairs"] == 0                   # an empty graph: nothing to judge, no model call
    assert client.get(f"/judgements/{state['job']}", headers={"X-Lore-Token": "dev-reviewer"}).status_code == 404
    monkeypatch.setattr(service.config, "mcp_url", lambda: "")
    assert client.post("/judgements", json={}, headers={"X-Lore-Token": "dev-admin"}).status_code == 503
    for _, (_, x) in held._by_user.items():
        x.tools.close()


def fix_lines(n: int, fix: str, reason: str, **parts: str) -> str:
    out = [f'<fix finding="{n}">{fix}</fix>'] + [f'<{k} finding="{n}">{v}</{k}>' for k, v in parts.items()]
    return "\n".join(out + [f'<reason finding="{n}">{reason}</reason>'])


def test_the_pass_over_a_kind_of_finding_packs_the_subject_and_its_neighbours_and_records_each_fix_as_a_proposal():
    from tests.test_findings import ctx, estate
    d, graph, work = estate()
    agent = RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")
    provider = FakeProvider([reply(fix_lines(1, "same", "one api under two spellings, both payments", other="p1"))])
    result = judging.Judging(DispatcherCore(d, agent), provider).run("", kind="orphans")
    assert result == {"type": "", "kind": "orphans", "findings": 1, "judged": {"link": 0, "same": 1, "source": 0, "leave": 0},
                      "unanswered": 0, "refused": {}, "model_calls": 1}
    task = provider.calls[0][0][0].text
    assert task.startswith("<schema>\nentity type Service:") and task.rstrip().endswith(judging.CLOSING_FINDINGS)
    finding = task[task.index('<finding n="1" kind="orphan">'):task.index("</finding>")]
    assert "<subject>\nid: p2\nkind: technical\nname: payments api svc" in finding and "sources and keys: backstage:b2" in finding
    assert finding.count("<neighbour>") == 2 and "could connect: subject OWNED_BY it" in finding
    assert "type: Service\nid: p1" in finding and "subject DEPENDS_ON it; it DEPENDS_ON subject" in finding
    [p] = [f["proposal"] for f in d.run(ctx(), "quality_list_findings", {"kind": "orphans"})["findings"]]
    assert (p["fix"], p["other_id"], p["reason"], p["judged_by"]) == ("same", "p1", "one api under two spellings, both payments", "dev-administrator via assistant")
    # judged, the finding is no longer unjudged: a second pass finds nothing and calls no model
    again = judging.Judging(DispatcherCore(d, agent), FakeProvider([])).run("", kind="orphans")
    assert again["findings"] == 0 and again["model_calls"] == 0
    # a loose end: the relationship and the direction are the finding's own; a conflict: the source
    provider = FakeProvider([reply(fix_lines(1, "link", "the one team the pull names", other="t1"))])
    out = judging.Judging(DispatcherCore(d, agent), provider).run("", kind="loose_ends")
    assert out["judged"]["link"] == 1 and "<missing>\nrelationship: OWNED_BY\nthe missing end: to\nkey, as the pull spells it: g9" in provider.calls[0][0][0].text
    provider = FakeProvider([reply(fix_lines(1, "source", "the monitoring tool rates it", source="itsi"))])
    out = judging.Judging(DispatcherCore(d, agent), provider).run("", kind="conflicts")
    assert out["judged"]["source"] == 1 and "<conflict>\nfield: tier\nservicenow: 2 - somewhat critical\nitsi: 1 - critical\nstands now, by the trust order: servicenow" in provider.calls[0][0][0].text


def test_a_fix_outside_the_four_words_a_missing_part_or_one_the_core_refuses_is_counted_not_recorded():
    from tests.test_findings import estate
    d, graph, work = estate()
    agent = RequestContext(user_id="dev-administrator", roles=("administrator",), client_id="c", channel="web", calling_agent="assistant")
    assert judging.parse_fixes('<fix finding="1">mend</fix>\n<reason finding="1">x</reason>') == {}
    assert judging.parse_fixes('<fix finding="1">leave</fix>') == {}
    assert judging.parse_fixes('<fix finding="2">link</fix>\n<other finding="2"> t1 </other>\n<reason finding="2">a\n b</reason>') == \
        {2: {"fix": "link", "other": "t1", "reason": "a b"}}
    provider = FakeProvider([reply(fix_lines(1, "link", "no way given", other="t1"))])       # an orphan's link without its way
    out = judging.Judging(DispatcherCore(d, agent), provider).run("", kind="orphans")
    assert out["judged"]["link"] == 0 and out["refused"] == {"invalid_input": 1}
    with pytest.raises(ValueError):
        judging.Judging(DispatcherCore(d, agent), FakeProvider([])).run("", kind="gaps")
