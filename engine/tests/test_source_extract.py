"""The replay's steps: plumbing and code checks only, the model stubbed."""
import json

import pytest

from lore import config
from lore.engine import source_extract
from lore.storage import lake, set_store
from lore.storage.local import LocalStore

GOOD = {"manifest": {"kind": "chat", "label": "chat", "covers": [], "entries": 2}, "identifiers": [],
        "envelope_fields_found": ["channel.name", "users[].title"],
        "envelope": [{"field": "channel", "value": "#c", "cite": ["chat:channel.name"]},
                     {"field": "title", "value": "x", "cite": ["chat:users[alex].title", "chat:bots.name"]}],
        "people": [{"name": "Alex", "role": "x", "role_cite": ["chat:users[alex].title"], "mentions": ["mon:1"]}],
        "signals": [], "events": [{"at": "t", "actor": "Alex", "actor_kind": "person", "says": "hi",
                                   "entry_kind": "message", "cite": ["chat:1.0"]}], "unextracted": []}


@pytest.fixture()
def incident(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "records"))
    lake.put("incidents/INC1/inputs/slack.json", json.dumps({"channel": {"name": "c"}, "messages": []}))
    lake.put("incidents/INC1/inputs/ticket.json", json.dumps({"number": "INC1", "trigger": {"x": 1}, "vector": [1, 2]}))
    tasks = []

    def fake(task):
        tasks.append(task)
        return json.dumps(GOOD) if "kind chat" in task else "not json"
    monkeypatch.setattr(source_extract, "_call", fake)
    yield tasks
    set_store(None)


def test_each_source_is_extracted_alone_and_checked(incident):
    tasks = incident
    out = source_extract.extract_all("INC1")
    assert set(out) == {"chat", "ticket"} and len(tasks) == 2                  # no monitoring or paging record
    assert all(t.count("THE SOURCE:") == 1 for t in tasks)
    ticket = next(t for t in tasks if "kind ticket" in t)
    assert '"vector"' not in ticket and '"trigger"' not in ticket                # what Lore added is left out
    chat = out["chat"]
    assert chat["extract"]["manifest"]["label"] == "chat" and chat["error"] is None
    assert chat["checks"]["wrong_label"] == ["mon:1"]
    assert chat["checks"]["envelope_cites_not_listed"] == ["chat:bots.name"]
    assert chat["checks"]["events"] == 1 and chat["checks"]["events_match_entries"] is False
    bad = out["ticket"]
    assert bad["extract"] is None and bad["error"].startswith("not JSON") and bad["text"] == "not json"
    assert lake.keys("incidents/INC1/") == ["incidents/INC1/inputs/slack.json", "incidents/INC1/inputs/ticket.json"]


def test_the_merge_puts_every_source_in_one_time_order_and_removes_nothing(incident, monkeypatch):
    def ex(kind, label, events, people=()):
        return {"manifest": {"kind": kind, "label": label}, "identifiers": [{"value": label, "cite": [label + ":id"]}],
                "envelope_fields_found": [], "envelope": [], "people": list(people), "signals": [], "events": events,
                "unextracted": []}
    chat = ex("chat", "chat", [{"at": "2026-06-03T14:42:30+00:00", "says": "c1"},     # 10:42:30 in -04:00
                               {"at": "1780497748", "says": "no usable time"}],
              [{"name": "Ravi", "role": {"value": None, "why": "not_recorded"}, "mentions": ["chat:1"]}])
    ticket = ex("ticket", "ticket", [{"at": "2026-06-03T10:42:30-04:00", "says": "t1"},
                                     {"at": "2026-06-03T10:40:00-04:00", "says": "t0"}],
                [{"name": "Ravi", "role": "on-call", "mentions": ["ticket:x"]}, {"name": "Ravi Kumar", "mentions": []}])
    replies = {"kind chat": chat, "kind ticket": ticket}
    monkeypatch.setattr(source_extract, "_call",
                        lambda task: json.dumps(next(v for k, v in replies.items() if k in task)))
    m = source_extract.merge("INC1", source_extract.extract_all("INC1"))
    assert [e["says"] for e in m["events"]] == ["t0", "t1", "c1", "no usable time"]   # a tie: ticket before chat
    assert [e["source"] for e in m["events"]] == ["ticket", "ticket", "chat", "chat"] and m["events"][-1]["untimed"]
    assert "source_order" not in m["events"][0]
    assert sorted(p["name"] for p in m["people"]) == ["Ravi", "Ravi Kumar"]              # exact names only
    ravi = next(p for p in m["people"] if p["name"] == "Ravi")
    assert [s["source"] for s in ravi["by_source"]] == ["ticket", "chat"] or [s["source"] for s in ravi["by_source"]] == ["chat", "ticket"]
    assert {i["source"] for i in m["identifiers"]} == {"chat", "ticket"} and m["not_merged"] == []


def test_records_are_grouped_by_id_and_checked(incident, monkeypatch):
    merged = {"events": [{"source": "page", "at": "t", "says": "ack", "cite": ["page:1"]},
                         {"source": "chat", "at": "t", "says": "acked", "cite": ["chat:1"]},
                         {"source": "chat", "at": "t", "says": "hi", "cite": ["chat:2"]},
                         {"source": "ticket", "at": "t", "says": "note", "cite": ["ticket:1"]}]}
    tasks = []
    monkeypatch.setattr(source_extract, "_group_call",
                        lambda task: tasks.append(task) or json.dumps({"groups": [["r1", "r2", "r3"], ["r9"]]}))
    g = source_extract.group("INC1", merged)
    assert '"id": "r4"' in tasks[0] and '"cite"' not in tasks[0]                 # ids, not citations, go to the model
    assert g["records"][0]["cite"] == ["page:1"]                                   # each id maps back to its record
    c = g["checks"]
    assert c["missing"] == ["r4"] and c["unknown"] == ["r9"] and not c["ok"]
    assert c["same_source_groups"] == [["r1", "r2", "r3"]]                         # two chat records in one act


def test_the_replay_numbers_the_acts_on_one_clock_and_the_render_is_checked(incident, monkeypatch):
    lake.put("incidents/INC1/inputs/ticket.json", json.dumps({"number": "INC1", "opened_at": "2026-06-03T10:40:00-04:00"}))
    merged = {"events": [{"source": "page", "at": "2026-06-03T10:42:27-04:00", "says": "ack", "cite": ["page:1"]},
                         {"source": "chat", "at": "2026-06-03T14:42:20+00:00", "says": "acked", "cite": ["chat:1"]},
                         {"source": "ticket", "at": "2026-06-03T10:41:00-04:00", "says": "note", "cite": ["ticket:1"]}]}
    r = source_extract.replay("INC1", merged, {"groups": [["r1", "r2"], ["r3"]]})
    assert [a["act"] for a in r["timeline"]] == [1, 2]
    assert r["timeline"][0]["records"][0]["says"] == "note"                       # earlier act first
    ack = r["timeline"][1]
    assert ack["at"] == "2026-06-03T10:42:20-04:00"                              # earliest record, on the ticket's clock
    assert [x["id"] for x in ack["records"]] == ["r1", "r2"] and ack["cite"] == ["page:1", "chat:1"]
    table = ("| # | time | who | what | why | result | cite |\n|---|---|---|---|---|---|---|\n"
             "| 1 | 10:41 | Ravi | wrote a note | | | ticket:1 |\n"
             "| 2 | 10:42 | Ravi | acknowledged | not recorded | | page:1, chat:1, ticket:1 |\n\nRavi acknowledged.")
    monkeypatch.setattr(source_extract, "_render_call", lambda task: table)
    out = source_extract.render("INC1", r)
    c = out["checks"]
    assert c["rows"] == 2 and c["in_order"] and c["missing"] == [] and c["narrative_words"] == 2
    assert c["foreign_cites"] == [{"act": 2, "not_its_own": ["ticket:1"]}]
    assert c["absence_words"] == [{"act": 2, "column": "why", "text": "not recorded"}]
    sm = out["summary"]                                                          # kept in the replay, cell by cell
    assert sm["narrative"] == "Ravi acknowledged." and sm["columns"][:2] == ["#", "time"]
    assert sm["rows"][1] == {"#": "2", "time": "10:42", "who": "Ravi", "what": "acknowledged", "why": "not recorded",
                             "result": "", "cite": "page:1, chat:1, ticket:1"}
    assert not lake.keys("incidents/INC1/replay/")                                # nothing written but by the run
    md = source_extract.summary_text({**r, "summary": sm})                       # laid out by code for people
    assert md.startswith("Ravi acknowledged.\n\n## Acts\n\n| # |") and md.rstrip().endswith("| page:1, chat:1, ticket:1 |")


def test_the_guardrails_rest_on_acts_join_the_replay_and_show_between_narrative_and_acts(incident, monkeypatch):
    rep = {"incident": "INC1", "timeline": [{"act": 1, "at": "t", "records": [], "cite": ["chat:1"]},
                                            {"act": 2, "at": "t", "records": [], "cite": ["chat:2", "page:2"]}]}
    rails = [{"id": "clear-cache", "kind": "never", "action": "clear the cache", "approver": {"value": None, "why": "not_recorded"},
              "condition": {"value": None, "why": "not_recorded"}, "reason": "it took the site down", "stated_by": "Ravi",
              "acts": [1], "cite": ["chat:1"]},
             {"id": "Roll_back", "kind": "approval", "action": "roll back", "approver": {"value": None, "why": "not_recorded"},
              "condition": "inside the window", "reason": {"value": None, "why": "not_recorded"}, "stated_by": "Mei",
              "acts": [2, 9], "cite": ["page:2", "chat:1"]}]
    monkeypatch.setattr(source_extract, "_guard_call", lambda task: json.dumps({"guardrails": rails}))
    g = source_extract.guardrails("INC1", rep)
    c = g["checks"]
    assert c["guardrails"] == 2 and c["unknown_acts"] == [{"id": "Roll_back", "acts": [9]}]
    assert c["foreign_cites"] == [{"id": "Roll_back", "not_its_acts": ["chat:1"]}] and c["bad_ids"] == ["Roll_back"]
    assert c["approval_without_approver"] == ["Roll_back"] and c["twice"] == []
    md = source_extract.summary_text({"guardrails": rails, "summary": source_extract.summary_of("| # | x |\n|---|---|\n| 1 | a |\n\nIt happened.")})
    assert md.index("It happened.") < md.index("## Guardrails") < md.index("## Acts")
    assert "- **Never:** clear the cache — “it took the site down” (Ravi; act #1)" in md
    assert "- **Only with approval:** roll back; when “inside the window” (Mei; act #2, #9)" in md


def test_the_forks_rest_on_acts_in_order_and_are_checked(incident, monkeypatch):
    rep = {"incident": "INC1", "timeline": [{"act": 1, "at": "t", "records": [], "cite": ["chat:1"]},
                                            {"act": 2, "at": "t", "records": [], "cite": ["chat:2"]}]}
    gap = {"value": None, "why": "not_recorded"}
    forks = [{"id": "hold-rollback", "kind": "held", "decision": "roll back now?", "taken": "waited", "set_aside": ["roll back now"],
              "showed": gap, "reason": "inside the window", "released_by": gap, "decided_by": "Mei", "acts": [2], "cite": ["chat:2"]},
             {"id": "clear-cache", "kind": "declined", "decision": "clear the cache?", "taken": "left it", "set_aside": [],
              "showed": gap, "reason": gap, "released_by": "x", "decided_by": "Ravi", "acts": [1], "cite": ["chat:1"]}]
    monkeypatch.setattr(source_extract, "_fork_call", lambda task: json.dumps({"forks": forks}))
    out = source_extract.forks("INC1", rep)
    c, f = out["checks"], out["forks"]
    assert c["forks"] == 2 and [x["id"] for x in f] == ["clear-cache", "hold-rollback"]    # sorted by first act
    assert c["unknown_acts"] == [] and c["foreign_cites"] == []
    assert c["held_without_release"] == ["hold-rollback"] and c["no_alternative"] == ["clear-cache"]
    assert c["release_on_other_kind"] == ["clear-cache"]
    md = source_extract.summary_text({"forks": f, "summary": source_extract.summary_of("| # | x |\n|---|---|\n| 1 | a |\n\nIt happened.")})
    assert md.index("It happened.") < md.index("## Forks") < md.index("## Acts") and "## Guardrails" not in md
    assert "- **Held:** roll back now? — waited; reason “inside the window” (Mei; act #2)" in md


def test_the_run_keeps_only_the_replay_with_every_step_s_checks(tmp_path, monkeypatch):
    from tests.conftest import stub_replay
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr("lore.collection.ingest.restate", lambda n: None)
    set_store(LocalStore(tmp_path / "records"))
    lake.put("incidents/INC1/inputs/ticket.json", json.dumps({"number": "INC1", "opened_at": "2026-06-01T10:00:00+00:00"}))
    lake.put("incidents/INC1/inputs/slack.json", json.dumps({"channel": {"name": "c"}, "messages": []}))
    calls = stub_replay(monkeypatch)
    rep = source_extract.run("INC1")
    assert set(rep["checks"]) == {"sources", "acts", "guardrails", "forks", "summary"}
    assert set(rep["checks"]["sources"]) == {"ticket", "chat"} and rep["checks"]["acts"]["ok"]
    assert lake.keys("incidents/INC1/replay/") == ["incidents/INC1/replay/replay.json"]       # one file
    assert rep["summary"]["narrative"] == "It happened." and len(rep["summary"]["rows"]) == len(rep["timeline"])
    assert json.loads(lake.get("incidents/INC1/replay/replay.json"))["checks"] == rep["checks"]
    assert not lake.keys("incidents/INC1/extracts/")
    n = len(calls)
    assert source_extract.run("INC1")["reused"] and len(calls) == n          # up to date: nothing is called
    set_store(None)
