"""The artefact life cycle: labels kept in a log, Draft unless the log says otherwise; the newest Approved is used."""
import json

import pytest

from lore import config
from lore.engine import lifecycle
from lore.storage import lake, set_store
from lore.storage.local import LocalStore


@pytest.fixture()
def a_type(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "records"))
    lake.put("groups/a-type-T1/group.json", json.dumps({"id": "T1", "folder": "groups/a-type-T1/", "members": []}))
    yield "T1"
    set_store(None)


def test_everything_is_draft_until_the_log_says_otherwise(a_type):
    assert lifecycle.label(a_type, "virtual-runbook-1", "gates") == "draft" and lifecycle.states(a_type) == {}


def test_review_then_approval_and_the_newest_approved_is_used(a_type):
    for art in lifecycle.ARTEFACTS:
        lifecycle.record(a_type, "virtual-runbook-1", art, "in_review", by="Dana")
    assert lifecycle.states(a_type) == {"virtual-runbook-1": {"gates": "in_review", "procedure": "in_review"}}
    lifecycle.record(a_type, "virtual-runbook-1", "procedure", "approved", by="Dana", why="matches what we do")
    lifecycle.record(a_type, "virtual-runbook-2", "procedure", "approved", by="Dana")
    assert lifecycle.current(a_type, "procedure", ["virtual-runbook-2", "virtual-runbook-1"]) == "virtual-runbook-2"
    assert lifecycle.current(a_type, "gates", ["virtual-runbook-2", "virtual-runbook-1"]) is None
    assert [e["state"] for e in lifecycle.events(a_type)] == ["in_review", "in_review", "approved", "approved"]
    assert lake.get("groups/a-type-T1/lifecycle.jsonl").count("\n") == 4         # one line per change


def test_only_the_guardrails_and_playbook_are_labelled_and_approval_names_who(a_type):
    with pytest.raises(ValueError):
        lifecycle.record(a_type, "virtual-runbook-1", "audit", "approved", by="Dana")
    with pytest.raises(ValueError):
        lifecycle.record(a_type, "virtual-runbook-1", "gates", "approved")
    with pytest.raises(ValueError):
        lifecycle.record(a_type, "virtual-runbook-1", "gates", "pending")
