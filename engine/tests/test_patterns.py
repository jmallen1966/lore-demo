"""Milestone 4: pattern finding keeps only verbatim quotes and never sees a held-back incident."""
import pytest

from lore import llm
from lore.indexer import sync_index
from lore.loop import patterns
from lore.store import set_store

from .test_timecut import store  # noqa: F401


@pytest.fixture()
def engine(tmp_index, store):  # noqa: F811
    set_store(store)
    sync_index()
    yield tmp_index
    set_store(None)


def _entry(inc, dp, split="working"):
    return {"incident_id": inc, "decision_point": dp, "split": split, "cutoff": "10:00:00", "team_decided_at": "10:01:00",
            "team_decision": {"action": "page_team", "target": "dba"}, "agents": [], "judge_reasons": [],
            "chat": [], "timeline": []}


def _quote(store, inc):  # noqa: F811
    return store.read_jsonl(inc, "chat.jsonl")[0]["text"]


def test_held_back_incident_in_input_fails(engine):
    with pytest.raises(patterns.HeldBackLeak):
        patterns.find_patterns([_entry("INC-001", "act"), _entry("INC-014", "act", split="held_back")])


def test_held_back_id_hidden_in_text_fails(engine, monkeypatch):
    e = _entry("INC-001", "act")
    e["chat"] = ["10:00 Ravi (SRE): same as INC-016 last month"]
    monkeypatch.setattr(llm, "json_call", lambda *a, **k: pytest.fail("model called with held-back data"))
    with pytest.raises(patterns.HeldBackLeak):
        patterns.find_patterns([e])


def test_held_back_id_in_output_fails(engine, monkeypatch, store):  # noqa: F811
    out = {"candidates": [{"statement": "x", "reason": None, "suggested_kind": "guidance",
                           "scope": {"incident_type": "t", "component": None, "window": None},
                           "evidence": [{"incident_id": "INC-013", "decision_point": "act", "source": "chat",
                                         "quote": _quote(store, "INC-013")}], "draft_check": None}]}
    monkeypatch.setattr(llm, "json_call", lambda *a, **k: out)
    with pytest.raises(patterns.HeldBackLeak):
        patterns.find_patterns([_entry("INC-001", "act")])


def test_only_verbatim_quotes_are_kept_and_two_incidents_make_a_card(engine, monkeypatch, store):  # noqa: F811
    q1, q2 = _quote(store, "INC-002"), _quote(store, "INC-007")
    out = {"candidates": [
        {"statement": "two incidents", "reason": None, "suggested_kind": "hard_limit",
         "scope": {"incident_type": "t", "component": "ledger-db-2", "window": None},
         "evidence": [{"incident_id": "INC-002", "decision_point": "act", "source": "chat", "quote": q1},
                      {"incident_id": "INC-007", "decision_point": "act", "source": "chat", "quote": q2},
                      {"incident_id": "INC-007", "decision_point": "act", "source": "chat", "quote": "words nobody wrote"}],
         "draft_check": {"action": "restart_database", "target": "ledger-db-2", "window": None}},
        {"statement": "paraphrase only", "reason": None, "suggested_kind": "guidance",
         "scope": {"incident_type": "t", "component": None, "window": None},
         "evidence": [{"incident_id": "INC-003", "decision_point": "triage", "source": "chat", "quote": "not in the record"},
                      {"incident_id": "INC-010", "decision_point": "triage", "source": "chat", "quote": "also invented"}],
         "draft_check": None},
        {"statement": "one incident", "reason": None, "suggested_kind": "guidance",
         "scope": {"incident_type": "t", "component": None, "window": None},
         "evidence": [{"incident_id": "INC-005", "decision_point": "escalate", "source": "chat",
                       "quote": _quote(store, "INC-005")}], "draft_check": None},
    ]}
    monkeypatch.setattr(llm, "json_call", lambda *a, **k: out)
    entries = [_entry("INC-002", "act"), _entry("INC-007", "act"), _entry("INC-003", "triage"),
               _entry("INC-010", "triage"), _entry("INC-005", "escalate"), _entry("INC-012", "act")]
    res = patterns.find_patterns(entries)
    assert [c["statement"] for c in res["cards"]] == ["two incidents"]
    assert res["dropped_quotes"] == 3
    assert all(q["quote"] in (q1, q2) for q in res["cards"][0]["evidence"])
    summary = patterns.store_patterns(res)
    assert summary["cards"] == 1
    obs = {o["dp_id"] for o in engine.all("SELECT dp_id FROM single_observations")}
    # The one-incident candidate, the uncovered INC-012 act, and the two decision points whose only quotes were invented.
    assert obs == {"INC-005:escalate", "INC-012:act", "INC-003:triage", "INC-010:triage"}
    ev = engine.all("SELECT quote FROM card_evidence")
    assert {e["quote"] for e in ev} == {q1, q2}


def test_real_pattern_cards_are_verbatim_and_from_two_incidents():
    """Against the real index, if pattern finding has run."""
    from lore import config, db
    from lore.store.local import LocalStore
    if not config.db_path().exists():
        pytest.skip("no index yet")
    idx = db.Index(config.db_path())
    cards = idx.all("SELECT id FROM cards WHERE origin='from_record'")
    if not cards:
        pytest.skip("pattern finding has not run")
    s = LocalStore(config.RECORDS_DIR)
    held = {r["id"] for r in idx.all("SELECT id FROM incidents WHERE split='held_back'")}
    for c in cards:
        ev = idx.all("SELECT * FROM card_evidence WHERE card_id=?", (c["id"],))
        assert len({e["incident_id"] for e in ev}) >= 2
        for e in ev:
            assert e["incident_id"] not in held
            texts = [m["text"] for m in s.read_jsonl(e["incident_id"], "chat.jsonl")] if e["source"] == "chat" else \
                [t["text"] for t in s.read_json(e["incident_id"], "timeline.json")]
            assert any(e["quote"] in t for t in texts)
    obs = {o["dp_id"] for o in idx.all("SELECT dp_id FROM single_observations")}
    assert "INC-005:escalate" in obs
