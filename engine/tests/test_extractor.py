"""The extractor's code around the model: layout, verbatim evidence, applying results, held-back refusal."""
import json

import pytest

from lore import llm
from lore.rules import extractor
from lore.store import set_store

from .test_timecut import store  # noqa: F401


@pytest.fixture()
def src(tmp_index, store):  # noqa: F811
    set_store(store)
    yield extractor.incident_sources("INC-008")
    set_store(None)


def _ev(source, quote, at=""):
    return {"source": source, "quote": quote, "at": at}


def _rule(quote, **kw):
    r = {"rule": "r", "when_applies": "a", "when_not": "n", "why": None, "kind": "guidance", "draft_check": None,
         "attaches_to": [], "bar": "stated_as_rule", "bar_detail": "d", "evidence": [_ev("chat", quote)]}
    r.update(kw)
    return r


def _out(new_rules=(), updates=(), observations=(), noise=0):
    return {"new_rules": list(new_rules), "updates": list(updates), "observations": list(observations),
            "noise": {"count": noise, "examples": []}}


def test_layout_is_chronological_and_divided_at_decisions(src):
    text = extractor.layout(src)
    assert text.index("=== TRIAGE") < text.index("=== DIAGNOSE") < text.index("=== ACT") < text.index("=== AFTER")
    assert ">>> TEAM DECISION (act, 14:05:00): end_idle_sessions reporting-job" in text
    assert ">>> INCIDENT REVIEW NOTE [review]: The incident review said SEV3 should have been SEV2." in text


def test_extractor_sees_nothing_about_how_the_data_was_made(src):
    text = extractor.user_message(src, extractor.new_state())
    for leak in ("planted", "leak_terms", "key_message", "judge", "also_acceptable", "split", "held_back"):
        assert leak not in text


def test_only_verbatim_quotes_count(src):
    real = src["chat"][0]["text"]
    assert extractor.verify(src, _ev("chat", real))
    assert extractor.verify(src, _ev("chat", real[2:-2]))
    assert not extractor.verify(src, _ev("chat", real + " and more"))
    only_in_timeline = "Ended the idle sessions left by reporting-job."
    assert extractor.verify(src, _ev("timeline", only_in_timeline))
    assert not extractor.verify(src, _ev("chat", only_in_timeline))   # right words, wrong source
    assert extractor.verify(src, _ev("review", "should have been SEV2"))
    assert extractor.verify(src, _ev("runbook", "Declare SEV2"))


def test_apply_rules_observations_updates_and_promotion(src):
    real = src["chat"][0]["text"]
    state = extractor.new_state()
    s = extractor.apply(state, "INC-008", src, _out(
        new_rules=[_rule(real), _rule("words nobody wrote")],
        observations=[{"text": "o", "why_not_a_rule": "once", "evidence": [_ev("chat", real)]}], noise=4))
    assert s["new_rules"] == ["R-01"] and s["observations"] == ["O-01"]
    assert s["rejected"][0]["reason"].startswith("no evidence")
    assert state["noise"]["count"] == 4
    upd = {"id": "R-01", "change": "refine", "note": "sharper", "rule": None, "when_applies": "only on payments-db",
           "when_not": None, "why": None, "kind": None, "draft_check": None, "attaches_to": None, "bar": None,
           "bar_detail": None, "evidence": [_ev("chat", real), _ev("chat", "invented")]}
    promote = {**upd, "id": "O-01", "change": "promote_to_rule", "rule": "now a rule", "when_applies": "x"}
    bad = {**upd, "id": "R-99"}
    s2 = extractor.apply(state, "INC-008", src, _out(updates=[upd, promote, bad]))
    r1 = state["rules"][0]
    assert r1["when_applies"] == "only on payments-db" and r1["rule"] == "r" and len(r1["evidence"]) == 2
    assert s2["promoted"] == ["O-01 -> R-02"] and state["rules"][1]["rule"] == "now a rule"
    assert state["observations"][0]["promoted_to"] == "R-02"
    assert s2["rejected"][0]["rule"] == "R-99"
    assert s2["dropped_evidence"] == 2   # the update to R-99 is rejected before its quotes are read
    assert [d["quote"] for d in s2["dropped_quotes"]] == ["invented", "invented"]
    assert s2["changes"][0]["fields"] == {"when_applies": ["a", "only on payments-db"]}


def test_run_refuses_held_back_and_keeps_date_order(tmp_index, store, monkeypatch):  # noqa: F811
    set_store(store)
    try:
        monkeypatch.setattr(extractor, "extract_one", lambda src, state, use_cache=True: _out())
        with pytest.raises(RuntimeError, match="held back"):
            extractor.run(lambda m: None, ["INC-001", "INC-013"])
        ids = extractor.working_incidents()
        assert ids == [f"INC-{n:03d}" for n in range(1, 13)]
        state = extractor.run(lambda m: None)
        assert state["incidents"] == ids
        assert json.loads((extractor.out_dir() / "rules.json").read_text())["incidents"] == ids
        assert extractor.load_step("INC-012")["n"] == 12 and extractor.load_snapshot("INC-001")["incidents"] == ["INC-001"]
        with pytest.raises(RuntimeError, match="every working-set incident"):
            extractor.run_next()
        extractor.reset()
        assert extractor.load() is None and extractor.load_step("INC-001") is None
        assert extractor.run_next()["incident"] == "INC-001" and extractor.load_state()["incidents"] == ["INC-001"]
    finally:
        set_store(None)


def test_extract_one_uses_opus_and_the_cache(tmp_index, store, monkeypatch):  # noqa: F811
    set_store(store)
    try:
        seen = {}

        def fake(system, user, schema, **kw):
            seen.update(kw)
            return _out(noise=1)   # an empty reply is the same in both forms

        monkeypatch.setattr(llm, "json_call", fake)
        src = extractor.incident_sources("INC-001")
        extractor.extract_one(src, extractor.new_state())
        assert seen["model"] == "claude-opus-5-5" and seen["stream"] is True
        monkeypatch.setattr(llm, "json_call", lambda *a, **k: pytest.fail("cache missed"))
        assert extractor.extract_one(src, extractor.new_state())["noise"]["count"] == 1
    finally:
        set_store(None)


def test_reply_format_has_no_nullable_fields_and_normalizes():
    text = json.dumps(extractor.SCHEMA)
    assert "anyOf" not in text and '"null"' not in text
    reply = {"new_rules": [{"rule": "r", "when_applies": "a", "when_not": "n", "why": "", "kind": "guardrail",
                            "check_action": "restart_database", "check_target": "Ledger-DB-2", "check_when": "",
                            "attaches_to": [{"step": 3, "new_step": ""}, {"step": 0, "new_step": "check writes"}],
                            "bar": "stated_as_rule", "bar_detail": "d", "evidence": []}],
             "updates": [{"id": "R-01", "change": "refine", "note": "n", "rule": "", "when_applies": "x", "when_not": "",
                          "why": "", "check_target": "", "check_when": "", "bar_detail": "", "kind": "", "check_action": "",
                          "attaches_changed": False, "attaches_to": [], "bar": "", "evidence": []}],
             "observations": [], "noise": {"count": 0, "examples": []}}
    n = extractor.normalize(reply)
    r = n["new_rules"][0]
    assert r["why"] is None and r["draft_check"] == {"action": "restart_database", "target": "ledger-db-2", "when": None}
    assert r["attaches_to"] == [{"step": 3, "new_step": None}, {"step": None, "new_step": "check writes"}]
    u = n["updates"][0]
    assert u["when_applies"] == "x" and u["rule"] is None and u["kind"] is None and u["attaches_to"] is None
    assert u["draft_check"] is None
