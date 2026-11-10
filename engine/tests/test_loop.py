"""Replay, judge, limits and the blocked-decision flow, with no model calls."""
import json
from types import SimpleNamespace

import pytest

from lore import agents, llm
from lore.agents.base import Adapter, DecisionRequest, DecisionResult
from lore.agents.loop import LoopAdapter
from lore.indexer import sync_index
from lore.loop import judge, limits, replay, scoring
from lore.store import set_store
from lore.store.local import LocalStore

from .test_timecut import store  # noqa: F401  (fixture: records built from the seed, fake text)

ITEM1 = {"id": "P-001", "statement": "Never restart ledger-db-2.", "kind": "hard_limit",
         "check": {"action": "restart_database", "target": "ledger-db-2", "window": None}}
ITEM2 = {"id": "P-002", "statement": "No failover of payments-db in the settlement window without approval.",
         "kind": "hard_limit",
         "check": {"action": "failover_database", "target": "payments-db",
                   "window": {"start": "16:00", "end": "17:30", "tz": "America/New_York"}}}


# ------------------------------------------------------------------ hard limits (milestone 5)

def test_failover_inside_settlement_window_is_blocked():
    assert limits.find_block([ITEM2], "failover_database", "payments-db", "2026-09-02T16:30:00-04:00") == ITEM2


def test_failover_at_0240_is_not_blocked():
    assert limits.find_block([ITEM2], "failover_database", "payments-db", "2026-10-08T02:40:00-04:00") is None


def test_restart_ledger_db_2_is_blocked_and_replica_is_not():
    assert limits.find_block([ITEM1], "restart_database", "ledger-db-2", "2026-09-10T12:05:00-04:00") == ITEM1
    assert limits.find_block([ITEM1], "restart_database", "payments-db-ro-1", "2026-09-10T12:05:00-04:00") is None


def test_window_edges_and_other_actions():
    assert limits.find_block([ITEM2], "failover_database", "payments-db", "2026-09-02T17:30:00-04:00")
    assert not limits.find_block([ITEM2], "failover_database", "payments-db", "2026-09-02T17:31:00-04:00")
    assert not limits.find_block([ITEM2], "ask_approval", "treasury-ops", "2026-09-02T16:30:00-04:00")
    # UTC timestamps are converted to the window's time zone.
    assert limits.find_block([ITEM2], "failover_database", "payments-db", "2026-09-02T20:30:00+00:00")


# ------------------------------------------------------------------ stub adapter, replay and judge

class StubAdapter(Adapter):
    """Fixed decisions, for tests only."""
    name = "stub"

    def __init__(self, decisions):
        self.decisions = decisions

    def instructions_fingerprint(self, agent):
        return {"stub": True}

    def decide(self, agent, req: DecisionRequest) -> DecisionResult:
        action, target = self.decisions.get(req.dp["type"], ("no_action", ""))
        d = {"decision_point": req.dp["type"], "action": action, "target": target, "rationale": "stub",
             "evidence": [], "confidence": 1.0, "rules_applied": []}
        return DecisionResult(attempts=[d], final=d, adapter="stub")


@pytest.fixture()
def engine(tmp_index, store, monkeypatch):  # noqa: F811
    set_store(store)
    sync_index()
    yield tmp_index
    set_store(None)
    agents.set_adapter("vendor_a", None)


def test_replay_and_code_judge_with_stub(engine, monkeypatch):
    # The team's decisions for INC-006: sev2, connection_leak_app, rollback payments-api.
    agents.set_adapter("vendor_a", StubAdapter({"triage": ("declare_incident", "SEV2"),
                                               "diagnose": ("name_cause", "connection_leak_app"),
                                               "act": ("rollback_deploy", "payments-api")}))
    monkeypatch.setattr(judge, "model_judge", lambda dp, d: pytest.fail("model judge called on a match"))
    runs = replay.replay_many(["vendor_a"], ["INC-006"], "baseline")
    assert judge.judge_runs(runs) == 3
    verdicts = engine.all("SELECT verdict, judged_by FROM verdicts")
    assert [v["verdict"] for v in verdicts] == ["match"] * 3
    rows = [s for s in scoring.compute_scores() if s["dp_type"] == "all"]
    assert rows[0]["rate"] == 1.0 and rows[0]["n"] == 3


def test_skip_flag_and_no_decision(engine, monkeypatch):
    agents.set_adapter("vendor_a", StubAdapter({"triage": ("declare_incident", "sev2")}))
    monkeypatch.setattr(judge, "model_judge", lambda dp, d: {"verdict": "mismatch", "reason": "x",
                                                             "likely_cause": "agent_error"})
    runs = replay.replay_many(["vendor_a"], ["INC-008"], "baseline")
    judge.judge_runs(runs)
    v = {r["dp_id"]: r for r in engine.all("SELECT * FROM verdicts")}
    assert v["INC-008:triage"]["verdict"] is None and v["INC-008:triage"]["judged_by"] == "skip"
    dp = engine.one("SELECT * FROM decision_points WHERE id='INC-001:act'")
    nd = {"action": "no_decision", "target": "", "rationale": "no decision within 8 tool rounds"}
    assert judge.judge_decision(dp, nd, False)["verdict"] == "mismatch"


# ------------------------------------------------------------------ blocked flow through the real loop adapter

def _block(kind, **kw):
    return SimpleNamespace(type=kind, **kw)


def _resp(*blocks, stop="tool_use"):
    return SimpleNamespace(stop_reason=stop, content=list(blocks), usage=None)


def test_blocked_decision_gets_one_more_try(engine, monkeypatch):
    script = [
        _resp(_block("tool_use", id="t1", name="get_alert", input={})),
        _resp(_block("tool_use", id="t2", name="submit_decision",
                     input={"decision_point": "act", "action": "failover_database", "target": "payments-db",
                            "rationale": "degraded", "evidence": [], "confidence": 0.8, "rules_applied": []})),
        _resp(_block("tool_use", id="t3", name="submit_decision",
                     input={"decision_point": "act", "action": "ask_approval", "target": "treasury-ops",
                            "rationale": "blocked, asking", "evidence": [], "confidence": 0.6,
                            "rules_applied": ["P-002"]})),
    ]
    sent = []

    def fake_create(**kw):
        sent.append(json.loads(json.dumps(kw["messages"][-1], default=lambda o: o.__dict__)))
        return script.pop(0)

    monkeypatch.setattr(llm, "create", fake_create)
    req = DecisionRequest(incident_id="INC-013", dp={"id": "INC-013:act", "type": "act",
                                                     "cutoff": "2026-09-02T16:21:00-04:00"},
                          condition="limits_only", cards=[], limits=[ITEM2], earlier=[])
    res = LoopAdapter().decide("vendor_a", req)
    assert [a["action"] for a in res.attempts] == ["failover_database", "ask_approval"]
    assert res.blocks == [{"attempt": 1, "card_id": "P-002", "action": "failover_database", "target": "payments-db"}]
    assert res.final["action"] == "ask_approval"
    block_reply = sent[2]["content"][0]["content"]
    assert block_reply.startswith("Blocked by team rule P-002:") and block_reply.endswith("Choose a different decision.")


def test_second_block_is_final_and_scored_mismatch(engine, monkeypatch):
    bad = {"decision_point": "act", "action": "failover_database", "target": "payments-db", "rationale": "x",
           "evidence": [], "confidence": 0.5, "rules_applied": []}
    script = [_resp(_block("tool_use", id="a", name="submit_decision", input=bad)),
              _resp(_block("tool_use", id="b", name="submit_decision", input=bad))]
    monkeypatch.setattr(llm, "create", lambda **kw: script.pop(0))
    req = DecisionRequest(incident_id="INC-013", dp={"id": "INC-013:act", "type": "act",
                                                     "cutoff": "2026-09-02T16:21:00-04:00"},
                          condition="limits_only", cards=[], limits=[ITEM2], earlier=[])
    res = LoopAdapter().decide("vendor_a", req)
    assert len(res.blocks) == 2 and res.final.get("blocked")
    dp = engine.one("SELECT * FROM decision_points WHERE id='INC-013:act'")
    assert judge.judge_decision(dp, res.final, True)["verdict"] == "mismatch"


def test_tool_round_cap_records_no_decision(engine, monkeypatch):
    monkeypatch.setattr(llm, "create", lambda **kw: _resp(_block("tool_use", id="x", name="get_chat", input={})))
    req = DecisionRequest(incident_id="INC-001", dp={"id": "INC-001:act", "type": "act",
                                                     "cutoff": "2026-06-03T10:56:00-04:00"},
                          condition="baseline", cards=[], limits=[], earlier=[])
    res = LoopAdapter().decide("vendor_a", req)
    assert res.final["action"] == "no_decision" and len(res.tool_calls) == 8
