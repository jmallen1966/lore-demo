"""The estate build: groups that stand aren't asked again, every record lands in one group, a person's decisions
apply, and the graph is written by difference."""
from lore.engine import estate_build as E
from lore.storage import estate_graph

RECS = {
    "a:1": {"id": "a:1", "source": "servicenow_cmdb", "type": "Service", "name": "store-db", "fields": {"kind": "platform", "version": "15"}},
    "a:2": {"id": "a:2", "source": "servicenow_cmdb", "type": "Service", "name": "host-1", "fields": {"kind": "infrastructure"}},
    "b:1": {"id": "b:1", "source": "pagerduty", "type": "Service", "name": "Store DB", "fields": {"kind": "technical", "version": "15.1"}},
    "b:2": {"id": "b:2", "source": "pagerduty", "type": "Service", "name": "Web", "fields": {"kind": "technical"}},
}
EDGES = [{"type": "DEPENDS_ON", "from": "a:1", "to": "a:2", "source": "servicenow_cmdb"},
         {"type": "DEPENDS_ON", "from": "b:2", "to": {"name": "store-db", "type": "Service"}, "source": "pagerduty"}]


def test_standing_groups_are_not_asked_again_and_every_record_lands_once(monkeypatch):
    asked = []

    def fake(job, task, **k):
        asked.append(task)
        return {"groups": [{"ids": ["b:2"], "join": "", "sure": True, "reason": "nothing like it"},
                           {"ids": ["a:2"], "join": "", "sure": True, "reason": "a host"}]}
    monkeypatch.setattr(E.gateway, "ask", fake)
    previous = [{"key": "a:1", "ids": ["a:1", "b:1"], "sure": True, "reason": "same name", "by": "ai"}]
    groups = E.match("service", RECS, E.links(RECS, EDGES), previous, {})
    assert sorted(sorted(g["ids"]) for g in groups) == [["a:1", "b:1"], ["a:2"], ["b:2"]]
    assert "a:1 |" not in asked[0] and "b:2 |" in asked[0]          # only the open records go to the model


def test_what_the_ai_still_gets_wrong_is_flagged_for_a_person_not_fixed(monkeypatch):
    previous = [{"key": "a:1", "ids": ["a:1", "b:1"], "sure": True, "reason": "same", "by": "ai"}]
    standing = {g["key"]: g for g in previous}
    reply = {"groups": [{"ids": ["a:2", "b:2"], "join": "", "sure": True, "reason": "one"},
                        {"ids": ["b:2", "a:1"], "join": "zz", "sure": True, "reason": "two"}]}
    assert E._problems(reply, ["a:2", "b:2"], standing, set()) == [
        "b:2 is in two groups", "a:1 is not an open record", "zz is not an existing group's key"]
    monkeypatch.setattr(E.gateway, "ask", lambda *a, **k: reply)
    groups = {g["ids"][0]: g for g in E.match("service", RECS, {}, previous, {})}
    assert groups["b:2"]["sure"] is False and groups["b:2"]["reason"] == "the AI put it in two groups"
    assert groups["a:2"]["sure"] is True and groups["a:2"]["reason"] == "one"             # its group stands without b:2
    reply["groups"] = [{"ids": ["a:2"], "join": "zz", "sure": True, "reason": "joins"}, {"ids": ["b:2"], "join": "a:1", "sure": True, "reason": "same db"}]
    ds = {'["not_this", "a:1", "b:2"]': {"kind": "not_this", "key": "a:1", "about": "b:2", "value": "yes", "by": "Ann"}}
    groups = {g["ids"][0]: g for g in E.match("service", RECS, {}, previous, ds)}
    assert groups["a:2"]["sure"] is False and groups["a:2"]["reason"] == "joins; the AI joined these to zz, which is not a group"
    assert groups["b:2"]["sure"] is False and "a person said b:2 is not" in groups["b:2"]["reason"]
    assert groups["a:1"]["ids"] == ["a:1", "b:1"]                                           # the standing group untouched


def test_a_person_saying_different_splits_a_group_without_the_model(monkeypatch):
    monkeypatch.setattr(E.gateway, "ask", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no model call")))
    previous = [{"key": "a:1", "ids": ["a:1", "b:1"], "sure": False, "reason": "maybe", "by": "ai"},
                {"key": "a:2", "ids": ["a:2"], "sure": True, "reason": "", "by": "ai"},
                {"key": "b:2", "ids": ["b:2"], "sure": True, "reason": "", "by": "ai"}]
    ds = {'["match", "a:1", null]': {"kind": "match", "key": "a:1", "value": "different"}}
    groups = E.match("service", RECS, {}, previous, ds)
    assert sorted(sorted(g["ids"]) for g in groups) == [["a:1"], ["a:2"], ["b:1"], ["b:2"]]


def test_aliases_are_each_source_s_name_and_those_a_person_adds():
    g = {"key": "b:2", "ids": ["b:2"], "aliases": [{"name": "web front", "source": "itsi"}]}
    ds = {'["alias", "b:2", "the shop"]': {"kind": "alias", "key": "b:2", "value": "the shop", "by": "Ann"}}
    assert E.aliases(g, RECS, ds) == [{"name": "the shop", "source": "person", "by": "Ann"},
                                      {"name": "Web", "source": "pagerduty", "record": "b:2"},
                                      {"name": "web front", "source": "itsi"}]
    ds['["alias", "b:2", "the shop"]'] = {"kind": "alias", "key": "b:2", "value": "the shop", "by": "Ann", "removed": True}
    assert [a["name"] for a in E.aliases(g, RECS, ds)] == ["Web", "web front"]


def test_not_this_splits_a_record_off_tells_the_ai_and_undo_puts_it_back(monkeypatch):
    asked = []

    def fake(job, task, **k):
        asked.append(task)   # the AI tries to put it straight back: it isn't allowed to
        return {"groups": [{"ids": ["b:1"], "join": "a:1", "sure": True, "reason": "same name"}]}
    monkeypatch.setattr(E.gateway, "ask", fake)
    previous = [{"key": "a:1", "ids": ["a:1", "b:1"], "sure": True, "reason": "same", "by": "ai"},
                {"key": "a:2", "ids": ["a:2"], "sure": True, "reason": "", "by": "ai"},
                {"key": "b:2", "ids": ["b:2"], "sure": True, "reason": "", "by": "ai"}]
    ds = {'["not_this", "a:1", "b:1"]': {"kind": "not_this", "key": "a:1", "about": "b:1", "value": "yes", "by": "Ann"}}
    groups = E.match("service", RECS, {}, previous, ds)
    assert sorted(sorted(g["ids"]) for g in groups) == [["a:1"], ["a:2"], ["b:1"], ["b:2"]]
    assert "b:1 is not a:1" in asked[0]
    g = {"key": "a:1", "ids": ["a:1"], "aliases": [{"name": "Store DB", "source": "pagerduty"}]}
    assert [a["name"] for a in E.aliases(g, RECS, ds)] == ["store-db"]          # the split record's name goes too
    ds['["not_this", "a:1", "b:1"]'] = {"kind": "not_this", "key": "a:1", "about": "b:1", "value": "no", "by": "Ann"}
    groups = E.match("service", RECS, {}, groups, ds)
    assert sorted(sorted(g["ids"]) for g in groups) == [["a:1", "b:1"], ["a:2"], ["b:2"]]


def test_the_trusted_source_is_shown_and_the_others_kept_beside_it():
    groups = [{"key": "a:1", "ids": ["a:1", "b:1"], "sure": True, "reason": "same", "by": "ai"},
              {"key": "a:2", "ids": ["a:2"], "sure": True, "reason": "", "by": "code"},
              {"key": "b:2", "ids": ["b:2"], "sure": True, "reason": "", "by": "code"}]
    settled = {"a:1": {"ask": [{"about": "owner", "options": ["X (cmdb)", "Y (paging)"], "why": "who acts"}]}}
    est = E.assemble(groups, settled, RECS, EDGES, {}, E.TRUST)
    db = next(n for n in est["nodes"] if n["id"] == "a:1")
    assert (db["type"], db["kind"], db["name"], db["version"]) == ("Service", "platform", "store-db", "15")   # the CMDB is trusted for what exists
    assert db["by_source"]["kind"] == {"servicenow_cmdb": "platform", "pagerduty": "technical"}
    # no source gives a platform's provider: a gap in the sources, listed once, not missing on every card
    assert "provider" in est["gaps"]["Service · platform"] and "tier" not in est["gaps"]["Service · platform"]
    assert "provider" in db["missing"] and "tier" not in db["missing"]   # every field its kind expects, shown as tbd
    assert db["by_source"]["version"] == {"servicenow_cmdb": "15", "pagerduty": "15.1"}
    assert db["basis"]["version"] == {"source": "servicenow_cmdb", "trusted": True}
    assert db["asks"][0]["choice"] is None and db["waiting"] == 1
    # relationships are trusted from the CMDB only: the paging tool's dependency isn't shown, but is kept on the thing
    assert {(e["from"], e["to"]) for e in est["edges"]} == {("a:1", "a:2")}
    web = next(n for n in est["nodes"] if n["id"] == "b:2")
    assert web["other_links"] == [{"type": "DEPENDS_ON", "to": "store-db", "sources": ["pagerduty"]}]
    # trust the paging tool first for relationships, and its link is shown
    table = [dict(t, sources=["pagerduty"]) if t["fact"] == "relationships" else t for t in E.TRUST]
    est = E.assemble(groups, settled, RECS, EDGES, {}, table)
    assert ("b:2", "a:1") in {(e["from"], e["to"]) for e in est["edges"]}


def test_a_verified_card_stands_until_what_it_shows_changes():
    groups = [{"key": k, "ids": [k], "sure": True, "reason": "", "by": "code"} for k in RECS]
    est = E.assemble(groups, {}, RECS, EDGES, {}, E.TRUST)
    ds = {'["verify", "a:1", null]': {"kind": "verify", "key": "a:1", "value": "yes", "by": "Ann", "when": "t",
                                      "facts": E.facts(est, "a:1")}}
    db = lambda est: next(n for n in est["nodes"] if n["id"] == "a:1")
    assert db(E.assemble(groups, {}, RECS, EDGES, ds, E.TRUST))["verified"] == {"by": "Ann", "when": "t", "changed": []}
    recs = {**RECS, "a:1": {**RECS["a:1"], "fields": {"kind": "platform", "version": "16"}}}
    assert db(E.assemble(groups, {}, recs, EDGES[1:], ds, E.TRUST))["verified"]["changed"] == [
        "version 15 → 16", "link gone: DEPENDS_ON host-1"]
    assert db(est)["verified"] is None


def test_a_kpi_measures_an_agreement_when_the_ai_is_sure_or_a_person_says_so(monkeypatch):
    est = {"nodes": [{"id": "s", "type": "Service", "kind": "business", "name": "Shop", "asks": [], "waiting": 0},
                     {"id": "k", "type": "Signal", "name": "Uptime", "asks": [], "waiting": 0},
                     {"id": "a", "type": "Agreement", "name": "Shop up", "metric": "availability", "asks": [], "waiting": 0}],
           "edges": [{"type": "HAS", "from": "s", "to": "k"}, {"type": "GOVERNED_BY", "from": "s", "to": "a"}]}
    asked = []
    monkeypatch.setattr(E.gateway, "ask", lambda job, task, **k: asked.append(task) or
                        {"agreements": [{"agreement": "a", "signal": "k", "sure": False, "reason": "uptime is availability"}]})
    m = E.measure(est, {})
    assert "Uptime" in asked[0] and E.measure(est, m) is m and len(asked) == 1     # unchanged: not asked again
    unsure = {**est, "nodes": [dict(n, asks=[]) for n in est["nodes"]], "edges": list(est["edges"])}
    E.apply_measure(unsure, m, {})
    a = next(n for n in unsure["nodes"] if n["id"] == "a")
    assert a["asks"][0]["options"] == ["Uptime (KPI)", "not measured"] and a["waiting"] == 1
    assert not any(e["type"] == "MEASURED_BY" for e in unsure["edges"])
    ds = {'["ask", "a", "measured by"]': {"kind": "ask", "key": "a", "about": "measured by", "value": "Uptime (KPI)"}}
    E.apply_measure(est, m, ds)
    assert [(e["from"], e["to"]) for e in est["edges"] if e["type"] == "MEASURED_BY"] == [("a", "k")]


def test_the_ai_says_a_yes_no_signal_is_a_state_and_the_source_is_kept_beside_it(monkeypatch):
    est = {"nodes": [{"id": "k", "type": "Signal", "kind": "kpi", "name": "Job status", "basis": {"kind": {"source": "itsi", "trusted": True}},
                      "by_source": {}},
                     {"id": "e", "type": "Signal", "kind": "kpi", "name": "Error rate", "basis": {}, "by_source": {}}], "edges": []}
    monkeypatch.setattr(E.gateway, "ask", lambda *a, **k: {"signals": [{"signal": "k", "kind": "state", "reason": "failed or not"},
                                                                {"signal": "e", "kind": "kpi", "reason": "a rate"}]})
    j = E.signal_kinds(est, {})
    E.apply_signal_kinds(est, j)
    k, e = est["nodes"]
    assert (k["kind"], k["basis"]["kind"]["source"], k["by_source"]["kind"]) == ("state", "ai", {"itsi": "kpi", "ai": "state"})
    assert e["kind"] == "kpi" and "kind" not in e["basis"]


def test_the_graph_is_written_by_difference_and_never_deletes():
    g = estate_graph.MemoryEstate()
    est = {"nodes": [{"id": "x", "type": "Platform", "name": "x"}, {"id": "y", "type": "Platform", "name": "y"}],
           "edges": [{"type": "DEPENDS_ON", "from": "x", "to": "y", "sources": ["s"], "properties": {}}]}
    assert g.write(est) == {"added": 2, "changed": 0, "gone": 0, "links": 1}
    est2 = {"nodes": [{"id": "x", "type": "Platform", "name": "x2"}], "edges": []}
    assert g.write(est2) == {"added": 0, "changed": 1, "gone": 1, "links": 0}
    assert g.nodes["y"]["state"] == "gone" and g.edges == []


def test_the_estate_prompts_carry_no_words_from_the_test_incidents():
    import re
    from tests.test_prompts import DEV_WORDS
    text = E.MATCH_PROMPT.read_text() + E.SETTLE_PROMPT.read_text() + E.MEASURE_PROMPT.read_text() + E.SIGNAL_KIND_PROMPT.read_text()
    assert [w for w in DEV_WORDS if re.search(rf"\b{re.escape(w)}" + ("" if w.islower() else r"\b"), text, re.I if w.islower() else 0)] == []
