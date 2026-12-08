"""The replay's Referenced names verified in steps (engine/references.py): ids to graph, names to things, things to
the graph; each step finished before the next."""
import pytest

from lore.engine import estate_build, learn, learn_common, references as refs
from tests.test_learn import EST, N, REPLAY, lake_with_incident  # noqa: F401


@pytest.fixture()
def aliases(monkeypatch):
    added = []
    monkeypatch.setattr(estate_build, "decide", lambda kind, key, value, about=None, by=None: added.append((key, value, by)))
    monkeypatch.setattr(learn_common, "estate", lambda: EST)
    return added


def ai(monkeypatch, out):
    monkeypatch.setattr(refs.gateway, "ask", lambda job, task, **k: out)


def key(name):
    return next(r["key"] for r in refs.rows(REPLAY) if r["name"] == name)


@pytest.mark.usefixtures("lake_with_incident")
def test_step_1_looks_each_name_s_ids_up_on_the_graph(aliases):
    s = refs.ids_step(N, EST)
    assert [(r["name"], r["status"], r["node"]) for r in s["rows"]] == \
        [("b-db", "found", "svc-b"), ("Connections", "found", "sig-1"), ("Ann", "found", "ann")]   # its type wins
    assert refs.things_view(N, EST)["stage"] == 1 and s["confirmed"] is None
    refs.confirm_ids(N, {}, "Ann")
    assert refs.placed_by_ids(N) == {key("b-db"): "svc-b", key("Connections"): "sig-1", key("Ann"): "ann"}


@pytest.mark.usefixtures("lake_with_incident")
def test_step_2_the_ai_groups_names_and_code_holds_the_ids_together(aliases, monkeypatch):
    with pytest.raises(ValueError):
        refs.make_groups(N)                                                    # step 1 first
    refs.confirm_ids(N, {}, "Ann")
    # rows: 1 b-db (svc-b) 2 a-api 3 Connections (sig-1) 4 connections 5 Ann (ann) 6 Annie
    ai(monkeypatch, {"groups": [{"rows": [3, 4], "sure": True, "why": "same measure"},
                                {"rows": [1, 5, 6], "sure": True, "why": "wrong"},  # two graph things: Annie split off
                                {"rows": [2], "sure": True, "why": "own"}]})
    g = refs.make_groups(N)["groups"]
    by_first = {x["keys"][0]: x for x in g}
    assert by_first[key("Connections")]["keys"] == [key("Connections"), key("connections")]
    assert by_first[key("Connections")]["agreed"] is None                     # the AI joined a name: to confirm
    assert by_first[key("b-db")]["agreed"] == {"by": "ids"}                   # ids alone: confirmed by them
    assert by_first[key("Annie")]["sure"] is False and by_first[key("a-api")]["keys"] == [key("a-api")]
    assert refs.things_view(N, EST)["stage"] == 2


@pytest.mark.usefixtures("lake_with_incident")
def test_what_is_still_wrong_after_the_re_ask_is_flagged_not_fixed(aliases, monkeypatch):
    refs.confirm_ids(N, {}, "Ann")
    rs = {r["n"]: r for r in refs.rows(REPLAY)}
    nodes = refs.placed_by_ids(N)
    # rows: 1 b-db (svc-b) 2 a-api 3 Connections (sig-1) 4 connections 5 Ann (ann) 6 Annie
    reply = {"groups": [{"rows": [1, 2], "sure": True, "why": "w"}, {"rows": [3], "sure": True, "why": "w"},
                        {"rows": [4, 5], "sure": True, "why": "w"}, {"rows": [2, 7], "sure": True, "why": "w"}]}
    assert refs._problems(reply, rs, nodes) == ["row 2 is in two groups", "row 7 is not in the list", "not placed: rows 6"]
    ai(monkeypatch, reply)
    g = {x["keys"][0]: x for x in refs.make_groups(N)["groups"]}
    assert g[key("a-api")]["sure"] is False and g[key("a-api")]["why"] == "the AI put it in two things"
    assert g[key("Annie")]["why"] == "left out by the AI" and g[key("b-db")]["agreed"] == {"by": "ids"}
    assert g[key("Ann")]["keys"] == [key("Ann"), key("connections")] and g[key("Ann")]["agreed"] is None  # as the AI said
    split = {"groups": [{"rows": [1, 3], "sure": True, "why": "w"}, {"rows": [2], "sure": True, "why": "w"},
                        {"rows": [4], "sure": True, "why": "w"}, {"rows": [5], "sure": True, "why": "w"}, {"rows": [6], "sure": True, "why": "w"}]}
    assert refs._problems(split, rs, nodes) == ["one group holds rows on different graph things: svc-b, sig-1"]
    ai(monkeypatch, {"groups": [{"rows": [1], "sure": True, "why": "w"}, {"rows": [2], "sure": True, "why": "w"},
                                {"rows": [3, 5, 4], "sure": True, "why": "w"}, {"rows": [6], "sure": True, "why": "w"}]})
    g = {x["keys"][0]: x for x in refs.make_groups(N)["groups"]}     # two graph things in one group: connections is left to the person
    assert g[key("connections")]["sure"] is False and "different things on the graph" in g[key("connections")]["why"]
    assert g[key("Connections")]["agreed"] == {"by": "ids"} and g[key("Ann")]["agreed"] == {"by": "ids"}


@pytest.mark.usefixtures("lake_with_incident")
def test_a_person_moves_names_and_confirms_each_thing(aliases, monkeypatch):
    refs.confirm_ids(N, {}, "Ann")
    ai(monkeypatch, {"groups": [{"rows": [3, 4], "sure": True, "why": "w"}, {"rows": [2, 6], "sure": False, "why": "w"}]})
    refs.make_groups(N)
    refs.move_names(N, [key("Annie")], key("Ann"), "Ann")                       # Annie is Ann
    gs = {x["keys"][0]: x for x in refs.grouping(N)}
    assert gs[key("Ann")]["keys"] == [key("Ann"), key("Annie")] and gs[key("Ann")]["agreed"] is None
    assert gs[key("a-api")]["keys"] == [key("a-api")] and gs[key("a-api")]["agreed"] is None
    for k in (key("Ann"), key("a-api"), key("Connections")):
        refs.agree_group(N, k, "Ann")
    assert refs.things_view(N, EST)["stage"] == 3
    assert len([d for d in learn_common.decisions() if d.get("stage") == "groups"]) == 4    # each change kept at once


@pytest.mark.usefixtures("lake_with_incident")
def test_step_3_places_what_ids_didn_t_and_a_match_adds_the_names_as_aliases(aliases, monkeypatch):
    refs.confirm_ids(N, {}, "Ann")
    ai(monkeypatch, {"groups": [{"rows": [3, 4], "sure": True, "why": "w"}, {"rows": [5, 6], "sure": True, "why": "w"},
                                {"rows": [2], "sure": True, "why": "w"}]})
    refs.make_groups(N)
    for t in refs.things_view(N, EST)["things"]:
        if not t["agreed"]:
            refs.agree_group(N, t["gkey"], "Ann")
    ai(monkeypatch, {"things": [{"g": 4, "choices": [{"key": "svc-a", "label": ""}, {"key": "made-up", "label": ""}],
                                 "pick": "svc-a", "sure": True, "why": "w"}]})
    d = refs.make_places(N)
    assert [c["key"] for c in d["things"][0]["suggestion"]["choices"]] == ["svc-a"] and len(d["things"]) == 1
    with pytest.raises(ValueError):
        refs.decide_place(N, key("a-api"), "agree", "made-up", "Ann")
    out = refs.decide_place(N, key("a-api"), "agree", "svc-a", "Ann")
    assert out["aliases"] == [] and aliases == []                             # it already goes by a-api
    v = refs.things_view(N, EST)
    assert v["stage"] == 4 and v["to_place"] == 0
    res = refs.resolve(N, EST)
    assert res[key("Annie")] == "ann" and res[key("connections")] == "sig-1" and res[key("a-api")] == "svc-a"
    assert 'Person "Annie" | ann Contact · person "Ann Lee"' in "\n".join(refs.settled_text(N, EST))
    assert learn.decided(N) == {}                                              # names are not steps
