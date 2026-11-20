"""Summarize: plumbing only (records handed over by kind, summaries and brief stored, batches merged), with the
model stubbed."""
import json

import pytest

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import source_extract, summarize
from lore.storage import graph, lake
from lore.storage import set_store
from lore.storage.local import LocalStore
from tests.conftest import stub_replay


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
    replays = stub_replay(monkeypatch)
    calls = []

    def fake(system, task, kind):
        calls.append((kind, task))
        return f"{kind} text {len(calls)}"
    monkeypatch.setattr(summarize, "_call", fake)
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002", "INC0010003"])   # replays each
    for gid in ("G1", "G2"):                       # saved groups to brief, in their own folders
        lake.put(f"groups/test-group-{gid}/group.json", json.dumps({"id": gid}))
    yield calls, replays
    set_store(None)


def test_the_brief_reads_the_replays_and_is_reused_until_they_change(pulled):
    calls, replays = pulled
    assert replays.count("render") == 3 and calls == []                    # replayed at ingest; no brief yet
    lake.delete(ingest.key("INC0010002", "replay.json"))                   # one missing: the run makes it again
    r = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002"]})
    assert r["summarized"] == ["INC0010002"] and r["reused"] == ["INC0010001"] and r["batches"] == 1
    task = calls[0][1]
    assert "=== INCIDENT INC0010001 ===" in task and '"timeline":' in task and '"made_at"' not in task
    first = summarize.brief("G1")
    assert first["incidents"] == ["INC0010001", "INC0010002"] and r["brief"] == first["id"]
    assert first["replays"] == {n: source_extract.stamp_of(n) for n in ("INC0010001", "INC0010002")}
    assert lake.get(f"groups/test-group-G1/briefs/{first['id']}.json") and first["id"].startswith("brief-")
    n, m = len(calls), len(replays)
    r2 = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002"]})
    assert r2["reused"] == ["INC0010001", "INC0010002"] and len(calls) == n + 1 and len(replays) == m   # only the brief
    assert summarize.brief_names("G1") == [r2["brief"], first["id"]]               # newest first, both kept
    assert summarize.brief("G1")["id"] == r2["brief"] and summarize.brief("G1", first["id"]) == first
    summarize.run({"id": "G2", "label": "M", "selected": ["INC0010003"]})            # another group: its own brief
    assert summarize.brief("G2")["incidents"] == ["INC0010003"] and len(summarize.brief_names("G1")) == 2


def test_a_large_group_is_briefed_in_batches_then_merged(pulled, monkeypatch):
    calls, _ = pulled
    monkeypatch.setenv("LORE_BRIEF_BATCH", "2")
    r = summarize.run({"id": "G1", "label": "L", "selected": ["INC0010001", "INC0010002", "INC0010003"]})
    assert r["batches"] == 2
    kinds = [k for k, _ in calls]
    assert kinds.count("brief") == 2 and kinds[-1] == "merge"
    assert summarize.brief("G1")["brief"].startswith("merge text")


def test_the_brief_has_its_own_model_and_batch(monkeypatch):
    monkeypatch.delenv("LORE_BRIEF_MODEL", raising=False)
    monkeypatch.delenv("LORE_BRIEF_BATCH", raising=False)
    assert (summarize.brief_model(), summarize.batch_size()) == ("claude-opus-5-5", 8)
    monkeypatch.setenv("LORE_BRIEF_MODEL", "model-b")
    assert summarize.brief_model() == "model-b"
