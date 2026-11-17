"""The virtual runbook: plumbing only (the brief handed over, the header and the citation check written by code,
the runbook stored in the group's folder and versioned), with the model stubbed."""
import json

import pytest

from lore import config, graph, incident_types, ingest, runbook, summarize
from lore.sources import itsi, lake, pagerduty, servicenow, slack
from lore.store import set_store
from lore.store.local import LocalStore


@pytest.fixture()
def group(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("LORE_GRAPH_FAKE", "1")
    monkeypatch.setenv("LORE_EMBED_FAKE", "1")
    graph.set_graph(None)
    set_store(LocalStore(config.RECORDS_DIR))
    for src in (servicenow, itsi, pagerduty, slack):
        src.seed()
    monkeypatch.setattr(ingest, "_trigger", lambda opening: {
        "problem": "p", "fired": "f", "observed": "", "asset_kind": "a database", "signals": ["saturation"],
        "early_symptoms": ""})
    monkeypatch.setattr(summarize, "_call", lambda system, task, kind: f"{kind} text")
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002"])
    lake.put("groups/a-group-G1/group.json", json.dumps({"id": "G1", "name": "a-group-G1", "label": "A group",
                                                         "count": 2, "selected": ["INC0010001", "INC0010002"]}))
    calls = []

    def fake(system, task, name="write"):
        calls.append(task)
        return "## Procedure as practised\n1. [check-it] (check) Responders checked.\n   - Done in: INC0010001, INC0010002"
    monkeypatch.setattr(runbook, "_call", fake)
    yield calls
    set_store(None)


def test_a_group_without_a_brief_is_refused(group):
    with pytest.raises(ValueError):
        runbook.build("G1")
    with pytest.raises(ValueError):
        runbook.build("NOPE")


def test_the_runbook_is_written_from_the_brief_and_kept_in_the_group_folder(group):
    calls = group
    summarize.run({"id": "G1", "label": "A group", "selected": ["INC0010001", "INC0010002"]})
    r = runbook.build("G1")
    assert "THE BRIEF:\nbrief text" in calls[0] and "INC0010001, INC0010002" in calls[0]   # the brief alone
    assert "THE RUNBOOK:\n## Procedure" in calls[1] and "THE BRIEF:\nbrief text" in calls[1]   # audit reads both
    assert r["parts"]["write"] and r["parts"]["audit"] and set(r["prompts"]) == {"write", "audit"}
    assert r["version"] == 1 and r["brief_version"] == 1 and r["incidents"] == ["INC0010001", "INC0010002"]
    assert lake.get("groups/a-group-G1/runbook.json") and lake.get("groups/a-group-G1/runbook.v1.json")
    assert r["check"] == {"cited": ["INC0010001", "INC0010002"], "outside_group": [], "not_cited": []}
    again = runbook.build("G1")                                    # nothing changed: the stored one, no new version
    assert again["reused"] and again["version"] == 1 and len(calls) == 2
    summarize.run({"id": "G1", "label": "A group", "selected": ["INC0010001", "INC0010002"]})   # a new brief
    assert runbook.build("G1")["version"] == 2 and lake.get("groups/a-group-G1/runbook.v2.json")
    rows = runbook.groups()
    assert rows[0]["brief"]["version"] == 2 and rows[0]["runbook"]["version"] == 2


def test_the_check_flags_incidents_cited_outside_the_group_and_those_never_cited():
    c = runbook.check("Done in: INC0010001; also INC0010009 (chat, 16:31).", ["INC0010001", "INC0010002"])
    assert c == {"cited": ["INC0010001"], "outside_group": ["INC0010009"], "not_cited": ["INC0010002"]}



def test_the_audit_pass_can_use_its_own_model(monkeypatch):
    monkeypatch.delenv("LORE_RUNBOOK_MODEL", raising=False)
    monkeypatch.delenv("LORE_RUNBOOK_AUDIT_MODEL", raising=False)
    assert (runbook.model("write"), runbook.model("audit")) == ("claude-opus-5-5", "claude-sonnet-5-5")   # defaults
    monkeypatch.setenv("LORE_RUNBOOK_MODEL", "model-a")
    monkeypatch.setenv("LORE_RUNBOOK_AUDIT_MODEL", "model-b")
    assert (runbook.model("write"), runbook.model("audit")) == ("model-a", "model-b")
