"""The runbook of a type: the merge of its incidents' replays, by code alone."""
import json

import pytest

from lore import config
from lore.engine import runbook
from lore.storage import lake, set_store
from lore.storage.local import LocalStore


def _replay(n, first_at, people, acts):
    return {"incident": n, "clock": "UTC-04:00", "stamp": f"s-{n}", "manifests": {"mon": {}},
            "people": [{"name": p, "by_source": [{"source": "page", "role": r}, {"source": "chat", "role": "SRE"}]}
                       if r else {"name": p, "by_source": [{"source": "chat", "role": {"value": None, "why": "not_recorded"}}]}
                       for p, r in people],
            "signals": [{"at": first_at, "title": f"{n} alert"}], "identifiers": [{"value": n}], "envelope": [],
            "timeline": [{"act": i + 1, "at": first_at if i == 0 else None, "records": [{"actor": "Ravi", "says": s}],
                          "cite": [f"chat:{i}"]}
                         for i, s in enumerate(acts)]}


@pytest.fixture()
def lake_with_replays(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "records"))
    lake.put("incidents/INC2/replay/replay.json", json.dumps(_replay("INC2", "2026-07-01T10:00:00-04:00", [("Ravi", "primary on-call"), ("Mei", None)], ["Mei acked", "@Ravi's call; Sam said hi, ok mei"])))
    lake.put("incidents/INC1/replay/replay.json", json.dumps(_replay("INC1", "2026-06-01T15:00:00+00:00", [("Ravi", "dba")], ["x", "Ravi again", "z"])))
    yield
    set_store(None)


def test_the_merge_keeps_each_incident_s_own_sequence_and_pools_the_rest_by_incident(lake_with_replays):
    m = runbook.merge(["INC2", "INC1", "INC9"])
    assert m["incidents"] == ["INC1", "INC2"] and m["not_merged"] == ["INC9"]            # in the order they opened
    s1, s2 = m["sequences"]
    assert [a["address"] for a in s1["acts"]] == ["INC1#1", "INC1#2", "INC1#3"]           # never interleaved
    assert [a["records"][0]["says"] for a in s2["acts"]] == ["a responder acked", "primary on-call / SRE's call; Sam said hi, ok a responder"]
    assert s2["acts"][0]["records"][0]["actor"] == "primary on-call / SRE" and s2["acts"][0]["cite"] == ["chat:0"]
    assert s1["acts"][1]["records"][0]["says"] == "dba / SRE again"             # per incident: INC1's own role for Ravi
    assert m["roles"] == [{"incident": "INC1", "roles": ["dba / SRE"]},
                          {"incident": "INC2", "roles": ["a responder", "primary on-call / SRE"]}]
    assert "people" not in m and m["names_left"] == []                           # Sam is no one's name here
    assert [s["incident"] for s in m["signals"]] == ["INC1", "INC2"] and m["from"] == {"INC1": "s-INC1", "INC2": "s-INC2"}


def test_the_base_is_genericized_into_the_group_s_runbook_and_checked(lake_with_replays, monkeypatch):
    lake.put("groups/a-type-G1/group.json", json.dumps({"id": "G1", "label": "A type", "folder": "groups/a-type-G1/",
                                                       "members": ["INC1", "INC2"], "selected": ["INC1", "INC2"],
                                                       "base": {"incident": "INC2", "chosen_by": "Priya Raman, x"}}))
    doc = {"starts_with": [{"signal": "an alert", "acts": [1]}],
           "steps": [{"step": 1, "role": "primary on-call / SRE", "do": "Check it at 10:42", "reason": "", "acts": [1]}],
           "forks": [], "guardrails": []}
    tasks = []
    monkeypatch.setattr(runbook, "_generic_call", lambda task: tasks.append(task) or doc)
    r = runbook.build("G1")
    assert "RULES FOR EVERY ARTEFACT" in tasks[0] and "THE ROLES:" in tasks[0]       # under rules.md, roles given
    c = r["checks"]
    assert c["steps"] == 1 and c["numbered"] and c["left_out"] == [2] and c["clock_times"] == ["10:42"]
    assert c["names_left"] == [] and r["base"] == "INC2"
    assert lake.keys("groups/a-type-G1/") == ["groups/a-type-G1/group.json", "groups/a-type-G1/runbook.json"]   # no runbook.md
    assert "| 1 | primary on-call / SRE | Check it at 10:42 |" in runbook.status("G1")["text"]   # laid out when shown
    assert runbook.build("G1")["reused"] and len(tasks) == 1                          # unchanged: not redone
    doc["steps"][0]["do"] = "Ask Mei"
    monkeypatch.setattr(runbook, "_generic_call", lambda task: doc)
    lake.delete("groups/a-type-G1/runbook.json")
    assert runbook.build("G1")["checks"]["names_left"] == ["Mei"]                     # a name slipping through is caught
