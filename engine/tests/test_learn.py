"""Step 2 of the runbooks: the replay as a living document, worked through with an expert (engine/learn.py)."""
import json
import re

import pytest

from lore import config
from lore.collection import ingest
from lore.engine import learn
from lore.storage import lake, set_store
from lore.storage.local import LocalStore
from tests.test_prompts import DEV_WORDS

N = "INC0000001"
EST = {"nodes": {
    "svc-a": {"id": "svc-a", "type": "Service", "kind": "technical", "name": "a-api", "aliases": [{"name": "A API"}]},
    "svc-b": {"id": "svc-b", "type": "Service", "kind": "platform", "name": "b-db", "records": ["cmdb:sys-b", "itsi:svc-b-itsi"]},
    "ann": {"id": "ann", "type": "Contact", "kind": "person", "name": "Ann Lee", "email": "ann.lee@example.com"},
    "sig-1": {"id": "sig-1", "type": "Signal", "kind": "kpi", "name": "Connections", "monitor_id": "kpi-1"},
    "team-x": {"id": "team-x", "type": "Contact", "kind": "team", "name": "Team X"}},
    "on": {"sig-1": "svc-b"}}
REPLAY = """# INC0000001: b-db connections high

Summary.

## Timeline

| Step | Time | Kind | What happened |
|---|---|---|---|
| 1 | 10:00 | Alert | b-db connections at 96% |
| 2 | 10:05 | Check | looked at a-api releases |
| 3 | 10:10 | Action | restart a-api |
| 3.1 | 10:10 | Rule | it would not help |
| 3.2 | 10:12 | Result | done |

## Still open

Nothing.

## Referenced

| Type | Name | Id | Steps |
|---|---|---|---|
| Service | b-db | cmdb_ci: sys-b | 1 |
| Service | a-api | — | 2, 3 |
| Measure | Connections | itsi_kpi_id: kpi-1; itsi_service_id: svc-b-itsi | 1 |
| Measure | connections | — | 1 |
| Person | Ann | email: ann.lee@example.com | 3 |
| Person | Annie | — | 3 |
"""


@pytest.fixture()
def lake_with_incident(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "lake"))
    monkeypatch.setattr(learn, "estate", lambda: EST)
    lake.put(ingest.key(N, "replay.md"), REPLAY)
    lake.put(ingest.key(N, "itsi.json"), json.dumps({"notable_events": [
        {"time": "10:00", "title": "b-db Connections 96%", "source": "ITSI KPI threshold", "itsi_kpi_id": "kpi-1"},
        {"time": "10:01", "title": "monitor: b-db connections high", "source": "monitor", "itsi_kpi_id": "kpi-1"},
        {"time": "10:02", "title": "something else", "source": "ITSI KPI threshold", "itsi_kpi_id": "kpi-9"}]}))
    yield
    set_store(None)


def row(step, kind, choices=(), pick="", sure=True, **kw):
    return {"step": step, "kind": kind, "says": kw.get("says", "s"), "about_step": kw.get("about", ""), "pick": pick,
            "sure": sure, "why": "w", "choices": [{"key": c, "label": "x"} for c in choices],
            "new_name": kw.get("new_name", ""), "new_kind": kw.get("new_kind", ""), "new_on": kw.get("new_on", ""),
            "fix": kw.get("fix", "")}


def walk(monkeypatch, rows):
    monkeypatch.setattr(learn.gateway, "job", lambda kind, key, make: {"rows": rows})
    return learn.make_draft(N)


def test_the_timeline_is_read_from_the_replay(lake_with_incident):
    assert [(s["step"], s["kind"]) for s in learn.steps(REPLAY)] == \
        [("1", "Alert"), ("2", "Check"), ("3", "Action"), ("3.1", "Rule"), ("3.2", "Result")]


def test_the_alert_events_are_placed_by_their_ids(lake_with_incident):
    s = learn.seeds(N, EST)
    assert [x["signal"] for x in s] == ["sig-1", "sig-1", None]                     # one KPI isn't on the estate
    assert [x["alert"] for x in s] == [False, True, False]                          # the one that opened it


def test_the_ai_walks_every_step_and_only_real_nodes_are_offered(lake_with_incident, monkeypatch):
    d = walk(monkeypatch, [row("1", "Alert", ["sig-1"], "sig-1"),
                           row("2", "Check", ["made-up", "new"], "new", sure=False, new_name="Releases",
                               new_kind="change", new_on="svc-a"),
                           row("3", "Action", ["svc-a"], "svc-a"),
                           row("3.1", "Caveat", ["svc-a"], "svc-a", about="3", fix="It would not help (a caveat).")])
    by = {r["step"]: r for r in d["rows"]}
    assert list(by) == ["1", "2", "3", "3.1", "3.2"]                                 # every step, the missing one too
    assert by["1"]["from_ids"] and by["1"]["sure"]
    assert [c["key"] for c in by["2"]["choices"]] == ["new"] and by["2"]["pick"] == "new" and not by["2"]["sure"]
    assert by["3.1"]["choices"] == [] and by["3.1"]["fix"]                           # a caveat: no node to choose
    assert by["3.2"]["kind"] == "Result" and by["3.2"]["choices"] == []              # nothing to place


def test_each_decision_is_kept_at_once_in_the_global_store_and_checked(lake_with_incident, monkeypatch):
    walk(monkeypatch, [row("1", "Alert", ["sig-1"], "sig-1")])
    with pytest.raises(ValueError):
        learn.decide(N, "1", "agree", row("1", "Alert", pick="made-up"), "Ann")      # not a node
    with pytest.raises(ValueError):
        learn.decide(N, "3.1", "change", row("3.1", "Caveat", about="9"), "Ann")     # not one of its steps
    d = learn.decide(N, "1", "agree", row("1", "Alert", pick="sig-1"), "Ann")
    assert d["by"] == "Ann" and d["on"] == 'Signal · kpi "Connections" on b-db' and d["suggested"]["pick"] == "sig-1"
    assert len(lake.keys(learn.DECISIONS)) == 1 and learn.decided(N)["1"]["by"] == "Ann"
    assert learn.progress(N) == {"steps": 5, "decided": 1, "drafted": True}


def test_what_people_decided_is_given_to_the_ai_with_its_evidence(lake_with_incident, monkeypatch):
    walk(monkeypatch, [])
    learn.decide(N, "2", "change", row("2", "Check", pick="new", says="look at releases", new_name="Releases",
                                       new_kind="change", new_on="svc-a"), "Ann")
    assert learn.decisions_text(EST) == [f'{N} step 2 | Check | look at releases | on: new change Signal "Releases" on a-api']


def test_when_every_step_is_decided_the_replay_is_kept_again_confirmed(lake_with_incident, monkeypatch):
    walk(monkeypatch, [])
    for s, k, kw in [("1", "Alert", {"pick": "sig-1"}), ("2", "Check", {"pick": "none"}), ("3", "Action", {"pick": "svc-a"}),
                     ("3.1", "Caveat", {"about": "3", "fix": "it would not help: it reconnects"}), ("3.2", "Result", {})]:
        out = learn.decide(N, s, "change" if kw.get("fix") else "agree", row(s, k, **kw), "Ann")
    assert out["confirmed"]
    text = learn.replay_text(N)
    assert "| 3.1 | 10:10 | Caveat | it would not help: it reconnects |" in text
    assert "Every step confirmed by Ann" in text and '- 3.1: was "Rule · it would not help"' in text
    assert [s["kind"] for s in learn.steps(text)] == ["Alert", "Check", "Action", "Caveat", "Result"]
    assert text.count("## Confirmed") == 1 and learn.progress(N)["decided"] == 5


def test_the_names_are_read_from_referenced_and_placed_by_their_ids(lake_with_incident):
    rows = learn.things(REPLAY)
    assert [(r["n"], r["type"], r["name"]) for r in rows][:2] == [(1, "Service", "b-db"), (2, "Service", "a-api")]
    idx = learn._by_id(EST)
    placed = [learn.from_id(r, EST, idx) for r in rows]
    assert placed == ["svc-b", None, "sig-1", None, "ann", None]          # a KPI row with a service id too: its type wins


def test_the_ai_suggests_only_for_names_not_placed_and_only_real_choices(lake_with_incident, monkeypatch):
    seen = {}

    def job(kind, key, make):
        seen["task"] = key["task"]
        return {"rows": [{"n": 2, "choices": [{"key": "svc-a", "label": ""}, {"key": "made-up", "label": ""}],
                          "pick": "svc-a", "sure": True, "why": "w"},
                         {"n": 4, "choices": [{"key": "same:3", "label": ""}, {"key": "same:4", "label": ""}],
                          "pick": "same:3", "sure": True, "why": "w"}]}
    monkeypatch.setattr(learn.gateway, "job", job)
    d = learn.make_things(N)
    by = {r["n"]: r for r in d["rows"]}
    assert by[1]["from_id"] == "svc-b" and by[1]["suggestion"] is None
    assert [c["key"] for c in by[2]["suggestion"]["choices"]] == ["svc-a"]        # not made-up
    assert [c["key"] for c in by[4]["suggestion"]["choices"]] == ["same:3"]        # not itself
    assert by[6]["suggestion"] == {"choices": [], "pick": "", "sure": False, "why": ""}   # left out: asks the person
    assert "placed by its ids: svc-b" in seen["task"]


def test_a_name_decided_is_kept_globally_and_a_match_adds_it_as_an_alias(lake_with_incident, monkeypatch):
    from lore.engine import estate_build
    added = []
    monkeypatch.setattr(estate_build, "decide", lambda kind, key, value, about=None, by=None: added.append((kind, key, value, by)))
    rows = {r["n"]: r for r in learn.things(REPLAY)}
    with pytest.raises(ValueError):
        learn.decide_thing(N, rows[2]["key"], "agree", "made-up", "Ann")
    d = learn.decide_thing(N, rows[6]["key"], "change", "same:5", "Ann")         # Annie is Ann, placed by her email
    assert d["on"] == 'the same as Person "Ann"' and d["alias"] == {"thing": "ann", "name": "Annie"}
    assert added == [("alias", "ann", "Annie", "Ann")]
    learn.decide_thing(N, rows[2]["key"], "agree", "svc-a", "Ann")             # a-api is already its name: no alias
    assert len(added) == 1
    learn.decide_thing(N, rows[4]["key"], "agree", "none", "Ann")
    assert learn.things_view(N, EST)["placed"] == 6
    assert learn.decided(N) == {}                                              # names are not steps


def test_the_steps_walk_is_given_the_names_as_placed(lake_with_incident, monkeypatch):
    from lore.engine import estate_build
    monkeypatch.setattr(estate_build, "decide", lambda *a, **k: None)
    learn.decide_thing(N, learn.things(REPLAY)[1]["key"], "agree", "svc-a", "Ann")
    text = learn._context(N, EST, learn.seeds(N, EST))
    assert 'Service "b-db" | svc-b Service · platform "b-db"' in text
    assert 'Service "a-api" | svc-a Service · technical "a-api"' in text
    assert 'Person "Annie"' not in text                                        # not placed yet


@pytest.mark.parametrize("prompt", [learn.PROMPT, learn.CHAT_PROMPT, learn.THINGS_PROMPT, learn.THING_CHAT_PROMPT])
def test_the_learn_prompts_carry_no_words_from_the_test_incidents(prompt):
    text = prompt.read_text()
    assert [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text,
                                              re.I if w.islower() else 0)] == []
