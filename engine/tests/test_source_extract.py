"""The per-source extract: plumbing and code checks only, the model stubbed."""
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
    lake.put("incidents/INC1/slack.json", json.dumps({"channel": {"name": "c"}, "messages": []}))
    lake.put("incidents/INC1/ticket.json", json.dumps({"number": "INC1", "trigger": {"x": 1}, "vector": [1, 2]}))
    tasks = []

    def fake(task):
        tasks.append(task)
        return json.dumps(GOOD) if "kind chat" in task else "not json"
    monkeypatch.setattr(source_extract, "_call", fake)
    yield tasks
    set_store(None)


def test_each_source_is_extracted_alone_checked_and_kept(incident):
    tasks = incident
    out = source_extract.extract_all("INC1")
    assert set(out) == {"chat", "ticket"} and len(tasks) == 2                  # no monitoring or paging record
    assert all(t.count("THE SOURCE:") == 1 for t in tasks)
    ticket = next(t for t in tasks if "kind ticket" in t)
    assert '"vector"' not in ticket and '"trigger"' not in ticket                # what Lore added is left out
    chat = source_extract.load("INC1", "chat")
    assert chat["extract"]["manifest"]["label"] == "chat" and chat["error"] is None
    assert chat["checks"]["wrong_label"] == ["mon:1"]
    assert chat["checks"]["envelope_cites_not_listed"] == ["chat:bots.name"]
    assert chat["checks"]["events"] == 1 and chat["checks"]["events_match_entries"] is False
    bad = source_extract.load("INC1", "ticket")
    assert bad["extract"] is None and bad["error"].startswith("not JSON") and bad["text"] == "not json"
    again = source_extract.extract_all("INC1")
    assert len(tasks) == 2 and again["chat"]["reused"]                         # unchanged: not redone
