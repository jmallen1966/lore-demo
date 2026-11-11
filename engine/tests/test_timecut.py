"""Milestone 1: the time cut is enforced in the storage layer."""
import json
from datetime import timedelta

import pytest

from lore import seed
from lore.agents.tools import VENDOR_TOOLS, run_tool
from lore.generate import build_records
from lore.seed import ts
from lore.store.local import LocalStore
from lore.store.timecut import AgentView, ForbiddenRecord, read_cut


def _hhmmss(t):
    return t.strftime("%H:%M:%S")


def _fake_gen(inc):
    """Deterministic stand-in for the model's text: entries on both sides of every cutoff."""
    tl, chat, tel = [], [], []
    start = ts(inc["start"])
    tl.append({"at": _hhmmss(start - timedelta(minutes=30)), "text": "deploy check"})
    for dp in inc["decision_points"]:
        c = ts(dp["cutoff"])
        for delta, tag in [(-60, "before"), (30, "after")]:
            t = _hhmmss(c + timedelta(seconds=delta))
            tl.append({"at": t, "text": f"{dp['type']} {tag}"})
            chat.append({"at": t, "author": "Ravi", "role": "SRE", "text": f"{dp['type']} {tag}"})
            tel.append({"at": t, "name": "payments-db", "kind": "metric", "text": f"{dp['type']} {tag}", "fact": None})
    return {"timeline": tl, "chat": chat, "telemetry": tel}


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    """Records built from the seed. With LORE_STORE=s3 they live in the lake, under a throwaway prefix."""
    import os
    import uuid
    if os.environ.get("LORE_STORE") in ("s3", "lake"):
        from lore.store.s3 import S3Store
        s = S3Store(prefix=f"pytest-{uuid.uuid4().hex[:8]}")
        s.ensure_bucket()
    else:
        s = LocalStore(tmp_path_factory.mktemp("records"))
    for inc in seed.incidents():
        for name, text in build_records(inc, _fake_gen(inc)).items():
            if not name.startswith("_"):
                s.write_text(inc["id"], name, text)
    if getattr(s, "name", "") == "s3":
        s._cache.clear()   # make the tests read from the lake, not from memory
    yield s
    if getattr(s, "name", "") == "s3":
        keys = [o["Key"] for page in s.s3.get_paginator("list_objects_v2").paginate(Bucket=s.bucket, Prefix=s.prefix)
                for o in page.get("Contents", [])]
        for i in range(0, len(keys), 500):
            s.s3.delete_objects(Bucket=s.bucket, Delete={"Objects": [{"Key": k} for k in keys[i:i + 500]]})


def _all_dps():
    return [(inc, dp) for inc in seed.incidents() for dp in inc["decision_points"]]


@pytest.mark.parametrize("inc,dp", _all_dps(), ids=lambda x: x["id"] if isinstance(x, dict) else str(x))
def test_reads_stop_at_the_cutoff(store, inc, dp):
    cutoff = ts(dp["cutoff"])
    view = AgentView(store, inc["id"], cutoff)
    entries = view.timeline() + view.chat() + view.telemetry("payments-db")["payments-db"]
    assert entries, "something before the cutoff is visible"
    assert all(ts(e["at"]) <= cutoff for e in entries)
    # The raw records do hold later entries, so the cut is doing the work.
    raw = store.read_json(inc["id"], "timeline.json")
    assert any(ts(e["at"]) > cutoff for e in raw)
    assert not any(e["text"] == f"{dp['type']} after" for e in view.timeline())


def test_read_after_cutoff_returns_nothing(store):
    inc = seed.incidents()[0]
    before = ts(inc["start"]) - timedelta(hours=2)
    view = AgentView(store, inc["id"], before)
    assert view.timeline() == [] and view.chat() == []
    assert view.alert() is None
    assert all(v == [] for v in read_cut(store, inc["id"], "telemetry.json", before).values())


@pytest.mark.parametrize("name", ["decisions.json", "meta.json", "../x", "other.txt"])
def test_decisions_and_summary_are_forbidden(store, name):
    with pytest.raises((ForbiddenRecord, ValueError)):
        read_cut(store, "INC-001", name, "2030-01-01T00:00:00-04:00")


def test_no_agent_tool_reaches_decisions_or_own_summary(store):
    """Call every tool of both vendors at every cutoff and at the end of time."""
    for inc in seed.incidents():
        summary = store.read_json(inc["id"], "meta.json")["summary"]
        decisions_text = store.read_text(inc["id"], "decisions.json")
        cutoffs = [dp["cutoff"] for dp in inc["decision_points"]] + ["2030-01-01T00:00:00-04:00"]
        for cutoff in cutoffs:
            view = AgentView(store, inc["id"], cutoff)
            for vendor, tools in VENDOR_TOOLS.items():
                for tool in tools:
                    args = {"name": "payments-db"} if tool == "get_telemetry" else {}
                    if tool == "search_past_incidents":
                        args = {"query": inc["title"] + " " + summary}
                    out = run_tool(view, vendor, tool, args)
                    assert summary not in out
                    for field in ("also_acceptable", "skip_reason", "leak_terms", "planted_item", "judge"):
                        assert f'"{field}"' not in out
                    assert decisions_text not in out
    # Tools a vendor does not have are not served.
    view = AgentView(store, "INC-001", "2030-01-01T00:00:00-04:00")
    assert "error" in run_tool(view, "vendor_b", "get_runbook", {})
    assert "error" in run_tool(view, "vendor_a", "search_past_incidents", {"query": "x"})


def test_past_search_never_returns_held_back_or_later(store):
    metas = {i: store.read_json(i, "meta.json") for i in store.list_incidents()}
    for inc_id, meta in metas.items():
        view = AgentView(store, inc_id, "2030-01-01T00:00:00-04:00")
        for query in ["", "payments-db connections", "deploy leak", "recon batch", "degraded primary"]:
            for r in view.search_past_incidents(query, limit=50):
                other = metas[r["id"]]
                assert other["split"] == "working"
                assert ts(other["end"]) < ts(meta["start"])
                assert r["id"] != inc_id
                assert set(r) == {"id", "date", "summary"}
    # A held-back incident sees the whole working set, and nothing held back.
    seen = {r["id"] for r in AgentView(store, "INC-018", "2030-01-01T00:00:00-04:00").search_past_incidents("", 50)}
    assert seen == {f"INC-{n:03d}" for n in range(1, 13)}


def test_real_records_validate_if_present():
    import os
    from lore import config
    from lore.store.local import LocalStore as LS
    from lore.validate import check_incident_files
    if os.environ.get("LORE_STORE") in ("s3", "lake"):
        from lore.store.s3 import S3Store
        s = S3Store()
    else:
        s = LS(config.RECORDS_DIR)
    if len(s.list_incidents()) < 18:
        pytest.skip("records not generated yet")
    for inc in seed.incidents():
        files = {f: s.read_text(inc["id"], f) for f in ["meta.json", "alert.json", "timeline.json", "chat.jsonl",
                                                        "telemetry.json", "runbook.md", "catalog.json", "decisions.json"]}
        assert check_incident_files(inc, files) == []
        json.loads(files["decisions.json"])
