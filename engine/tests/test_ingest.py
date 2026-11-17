"""Ingest's pull: a date range from the source into the landing zone, as-is, never duplicated."""
import json

import pytest

from lore import config, ingest
from lore.sources import lake, servicenow
from lore.store import set_store
from lore.store.local import LocalStore


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(config.RECORDS_DIR))
    servicenow.seed()
    yield
    set_store(None)


def test_pull_brings_the_range_as_is(local_lake):
    r = ingest.pull("servicenow", "2026-06-01")
    assert len(r["new"]) == 18 and not r["updated"] and not r["unchanged"]
    assert json.loads(lake.get("servicenow/landing/INC0010004.json")) == servicenow.get_incident("INC0010004")


def test_pull_again_brings_only_new_and_updated(local_lake):
    ingest.pull("servicenow", "2026-09-01")
    # The source updates one ticket after it was landed.
    src = servicenow.get_incident("INC0010014")
    src["sys_updated_on"] = "2026-10-20T09:00:00-04:00"
    src["work_notes"].append({"at": src["sys_updated_on"], "by": "Ravi", "text": "Storage provider ticket closed."})
    lake.put(f"{servicenow.PREFIX}INC0010014.json", json.dumps(src))
    r = ingest.pull("servicenow", "2026-06-01")
    assert r["updated"] == ["INC0010014"] and len(r["new"]) == 12 and len(r["unchanged"]) == 5
    assert json.loads(lake.get("servicenow/landing/INC0010014.json"))["work_notes"][-1]["text"].startswith("Storage")
    assert len(lake.keys(ingest.LANDING)) == 18


def test_a_missing_from_date_is_refused(local_lake):
    with pytest.raises(ValueError):
        ingest.pull("servicenow", "")


def _stub(monkeypatch):
    calls = []

    def fake_trigger(opening):
        calls.append(opening)
        return {"fired": "connections above the limit", "observed": "", "asset_kind": "a primary database",
                "signals": ["saturation"], "early_symptoms": ""}
    monkeypatch.setattr(ingest, "_trigger", fake_trigger)
    monkeypatch.setenv("LORE_EMBED_FAKE", "1")
    return calls


def test_vectorize_reads_only_the_opening_fields_and_skips_what_is_done(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    r = ingest.vectorize()
    assert len(r["vectorized"]) == 2 and not r["failed"]
    assert all(set(c) == set(ingest.OPENING_FIELDS) for c in calls)   # never the close-out
    rec = json.loads(lake.get("servicenow/vector/INC0010017.json"))
    assert rec["trigger"]["statement"].startswith("Fired: connections above the limit.")
    assert rec["vector"]["dimension"] == 384 and abs(sum(x * x for x in rec["vector"]["values"]) - 1) < 1e-3
    again = ingest.vectorize()
    assert not again["vectorized"] and len(again["unchanged"]) == 2 and len(calls) == 2
    assert all(r["zones"] == ["landing", "vector"] for r in ingest.tickets())


def test_the_statement_is_assembled_the_same_way_every_time():
    s = ingest.statement({"fired": "pool saturated.", "observed": "", "asset_kind": "an application service",
                          "signals": ["saturation", "errors"], "early_symptoms": "requests time out"})
    assert s == ("Fired: pool saturated. Asset: an application service. Signals: saturation, errors. "
                 "Early symptoms: requests time out.")


def test_clearing_a_zone_leaves_the_source_and_the_other_zone(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    ingest.vectorize()
    assert ingest.clear("vector") == {"zone": "vector", "removed": 2}
    assert lake.keys(ingest.VECTOR) == [] and len(lake.keys(ingest.LANDING)) == 2
    ingest.clear("landing")
    assert lake.keys(ingest.LANDING) == [] and len(lake.keys(servicenow.PREFIX)) == 18
    with pytest.raises(ValueError):
        ingest.clear("sources")


def test_find_copies_nothing_and_pull_takes_only_the_selected(local_lake):
    found = ingest.find("servicenow", "2026-06-01")
    assert len(found) == 18 and {t["status"] for t in found} == {"new"} and lake.keys(ingest.LANDING) == []
    working = [t["number"] for t in found if t["opened_at"] < "2026-09"]
    r = ingest.pull("servicenow", "2026-06-01", working)
    assert len(r["new"]) == 12 and len(r["not_selected"]) == 6 and len(lake.keys(ingest.LANDING)) == 12
    again = {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-06-01")}
    assert list(again.values()).count("unchanged") == 12 and list(again.values()).count("new") == 6
