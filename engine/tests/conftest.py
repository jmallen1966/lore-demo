import os

import pytest

os.environ["LORE_OTEL"] = "off"   # tests record no telemetry (the app sets it up when imported)

from lore import config
from lore.storage import db


@pytest.fixture()
def tmp_index(tmp_path, monkeypatch):
    """A throwaway index and state folder, so tests never touch data/state."""
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(config, "db_path", lambda: tmp_path / "state" / "lore.db")
    idx = db.Index(tmp_path / "state" / "lore.db")
    db.set_index(idx)
    yield idx
    db.set_index(None)


@pytest.fixture(autouse=True)
def no_real_model_calls(monkeypatch):
    """No test ever reaches a model: a call that is not stubbed fails at once instead of going out and costing money.
    A test that fakes the route (test_framework) sets its own chat model over this one."""
    from lore.engine import model_route

    def refuse(*a, **k):
        raise RuntimeError("a test tried to call a real model; stub the step that calls it")
    monkeypatch.setattr(model_route, "chat_model", refuse)


@pytest.fixture()
def fake_replay(monkeypatch):
    """The replay's three model steps stubbed (stub_replay). Returns the steps called, in order."""
    return stub_replay(monkeypatch)


def stub_replay(monkeypatch, fail=()):
    """The replay's three model steps stubbed: each source extracts to one event, every record is its own act, and
    the render is a table of the acts. An incident in `fail` fails its extract, as a model that is down would.
    Returns the steps called, in order, so a test can count them."""
    import json
    import re
    from lore.engine import source_extract as se
    calls: list[str] = []

    def extract(task):
        kind, label = re.search(r"THE SOURCE: kind (\w+), label (\w+)", task).groups()
        if any(f'"{n}"' in task for n in fail):
            raise RuntimeError("model down")
        calls.append(f"source:{kind}")
        return json.dumps({"manifest": {"kind": kind, "label": label, "covers": [], "entries": 1}, "identifiers": [],
                           "envelope_fields_found": [], "envelope": [], "people": [], "signals": [],
                           "events": [{"at": "2026-06-01T10:00:00+00:00", "actor": "x", "actor_kind": "person",
                                       "says": f"{kind} entry", "entry_kind": "entry", "cite": [f"{label}:1"]}],
                           "unextracted": []})

    def group(task):
        calls.append("group")
        records = json.loads(task.split("THE RECORDS (group them by their id):\n", 1)[1])
        return json.dumps({"groups": [[r["id"]] for r in records]})

    def render(task):
        calls.append("render")
        rep = json.loads(task.split("THE REPLAY:\n", 1)[1].split("\n\n=== END OF THE REPLAY ===", 1)[0])
        rows = "\n".join(f"| {a['act']} | t | x | y | | | {', '.join(a['cite'])} |" for a in rep["timeline"])
        return "| # | time | who | what | why | result | cite |\n|---|---|---|---|---|---|---|\n" + rows + "\n\nIt happened."
    monkeypatch.setattr(se, "_call", extract)
    monkeypatch.setattr(se, "_group_call", group)
    monkeypatch.setattr(se, "_render_call", render)

    def guardrails(task):
        calls.append("guardrails")
        return json.dumps({"guardrails": []})
    monkeypatch.setattr(se, "_guard_call", guardrails)

    def forks(task):
        calls.append("forks")
        return json.dumps({"forks": []})
    monkeypatch.setattr(se, "_fork_call", forks)

    def statement(task):
        calls.append("statement")
        rep = json.loads(task.split("THE REPLAY:\n", 1)[1])
        return {"symptom": f"a short statement of {rep['incident']}", "entities": ["a database"], "signals": [],
                "cause": "", "action": "ended it"}
    from lore.collection import ingest
    monkeypatch.setattr(ingest, "_restate_call", statement)
    return calls
