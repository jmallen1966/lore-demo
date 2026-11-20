"""The runbook of a type: the merge of its incidents' replays, by code alone."""
import json

import pytest

from lore import config
from lore.engine import runbook
from lore.storage import lake, set_store
from lore.storage.local import LocalStore


def _replay(n, first_at, people, acts):
    return {"incident": n, "clock": "UTC-04:00", "stamp": f"s-{n}", "manifests": {"mon": {}},
            "people": [{"name": p, "by_source": [{"source": "chat", "role": "x"}]} for p in people],
            "signals": [{"at": first_at, "title": f"{n} alert"}], "identifiers": [{"value": n}], "envelope": [],
            "timeline": [{"act": i + 1, "at": first_at if i == 0 else None, "records": [{"says": s}], "cite": [f"chat:{i}"]}
                         for i, s in enumerate(acts)]}


@pytest.fixture()
def lake_with_replays(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "records"))
    lake.put("incidents/INC2/replay.json", json.dumps(_replay("INC2", "2026-07-01T10:00:00-04:00", ["Ravi", "Mei"], ["a", "b"])))
    lake.put("incidents/INC1/replay.json", json.dumps(_replay("INC1", "2026-06-01T15:00:00+00:00", ["Ravi"], ["x", "y", "z"])))
    yield
    set_store(None)


def test_the_merge_keeps_each_incident_s_own_sequence_and_pools_the_rest_by_incident(lake_with_replays):
    m = runbook.merge(["INC2", "INC1", "INC9"])
    assert m["incidents"] == ["INC1", "INC2"] and m["not_merged"] == ["INC9"]            # in the order they opened
    s1, s2 = m["sequences"]
    assert [a["address"] for a in s1["acts"]] == ["INC1#1", "INC1#2", "INC1#3"]           # never interleaved
    assert [a["records"][0]["says"] for a in s2["acts"]] == ["a", "b"] and s2["acts"][0]["cite"] == ["chat:0"]
    assert {p["name"]: p["incidents"] for p in m["people"]} == {"Ravi": ["INC1", "INC2"], "Mei": ["INC2"]}
    assert [s["incident"] for s in m["signals"]] == ["INC1", "INC2"] and m["from"] == {"INC1": "s-INC1", "INC2": "s-INC2"}
