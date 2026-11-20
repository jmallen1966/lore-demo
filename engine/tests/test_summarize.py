"""Summarize: plumbing only (records handed over by kind, summaries and brief stored, batches merged), with the
model stubbed."""
import json

import pytest

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import summarize
from lore.storage import graph, lake
from lore.storage import set_store
from lore.storage.local import LocalStore


@pytest.fixture()
def pulled(tmp_path, monkeypatch):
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
    calls = []

    def fake(system, task, kind):
        calls.append((kind, task))
        return json.dumps({"narrative": f"{kind} text {len(calls)}"}) if kind == "incident" else f"{kind} text {len(calls)}"
    monkeypatch.setattr(summarize, "_call", fake)
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002", "INC0010003"])   # summarizes each
    for gid in ("G1", "G2"):                       # saved groups to brief, in their own folders
        lake.put(f"groups/test-group-{gid}/group.json", json.dumps({"id": gid}))
    yield calls
    set_store(None)


def test_records_are_handed_over_by_kind_without_lore_fields_or_product_names_in_labels(pulled):
    t = summarize.records("INC0010001")
    for kind in ("MONITORING", "TICKET", "PAGING", "CHAT"):
        assert f"=== {kind} RECORD ===" in t
    assert '"vector"' not in t and '"trigger": {' not in t
    assert "<@U" not in t                        # chat mentions are named


def test_summaries_are_stored_and_reused_until_the_records_change(pulled):
    calls = pulled
    assert [k for k, _ in calls] == ["incident"] * 3                     # made at ingest
    lake.delete(ingest.key("INC0010002", "summary.json"))                # one missing: Summarize selected makes it
    r = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002"]})
    assert r["summarized"] == ["INC0010002"] and r["reused"] == ["INC0010001"] and r["batches"] == 1
    s = summarize.summary("INC0010001")
    assert s["record"]["narrative"].startswith("incident text") and s["error"] is None and "text" not in s
    assert "incident text" in summarize.summary_text(s)
    first = summarize.brief("G1")
    assert first["incidents"] == ["INC0010001", "INC0010002"] and r["brief"] == first["id"]
    assert lake.get(f"groups/test-group-G1/briefs/{first['id']}.json") and first["id"].startswith("brief-")
    n = len(calls)
    r2 = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002"]})
    assert r2["reused"] == ["INC0010001", "INC0010002"] and len(calls) == n + 1   # only the brief again
    assert summarize.brief_names("G1") == [r2["brief"], first["id"]]               # newest first, both kept
    assert summarize.brief("G1")["id"] == r2["brief"] and summarize.brief("G1", first["id"]) == first
    summarize.run({"id": "G2", "label": "M", "selected": ["INC0010003"]})            # another group: its own brief
    assert summarize.brief("G2")["incidents"] == ["INC0010003"] and len(summarize.brief_names("G1")) == 2


def test_a_large_group_is_briefed_in_batches_then_merged(pulled, monkeypatch):
    calls = pulled
    monkeypatch.setenv("LORE_BRIEF_BATCH", "2")
    r = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002", "INC0010003"]})
    assert r["batches"] == 2
    kinds = [k for k, _ in calls]
    assert kinds.count("brief") == 2 and kinds[-1] == "merge"
    assert summarize.brief("G1")["brief"].startswith("merge text")


def test_the_brief_has_its_own_model(monkeypatch):
    monkeypatch.delenv("LORE_BRIEF_MODEL", raising=False)
    monkeypatch.delenv("LORE_SUMMARY_MODEL", raising=False)
    assert (summarize.model(), summarize.brief_model()) == ("claude-sonnet-5-5", "claude-opus-5-5")
    monkeypatch.setenv("LORE_BRIEF_MODEL", "model-b")
    assert summarize.brief_model() == "model-b"


def test_a_reply_that_is_not_json_is_kept_as_written(pulled, monkeypatch):
    monkeypatch.setattr(summarize, "_call", lambda system, task, kind: "not json at all")
    lake.delete(ingest.key("INC0010003", "summary.json"))
    s = summarize.summarize_incident("INC0010003")
    assert s["record"] is None and s["error"].startswith("not JSON") and s["text"] == "not json at all"
    assert summarize.summary_text(s) == "not json at all"
