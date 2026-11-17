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


def _stub(monkeypatch, fail=()):
    calls = []

    def fake_trigger(opening):
        calls.append(opening)
        if any(f in (opening.get("short_description") or "") for f in fail):
            raise RuntimeError("model down")
        return {"fired": "connections above the limit", "observed": "", "asset_kind": "a database",
                "signals": ["saturation"], "early_symptoms": ""}
    monkeypatch.setattr(ingest, "_trigger", fake_trigger)
    monkeypatch.setenv("LORE_EMBED_FAKE", "1")
    return calls


def test_find_copies_nothing(local_lake):
    found = ingest.find("servicenow", "2026-06-01")
    assert len(found) == 18 and {t["status"] for t in found} == {"new"} and lake.keys(ingest.INCIDENTS) == []


def test_pull_copies_as_is_and_fingerprints_in_one_pass(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    working = [t["number"] for t in ingest.find("servicenow", "2026-06-01") if t["opened_at"] < "2026-09"]
    r = ingest.pull("servicenow", "2026-06-01", working)
    assert len(r["new"]) == 12 and len(r["not_selected"]) == 6 and not r["failed"]
    rec = json.loads(lake.get("servicenow/incidents/INC0010004.json"))
    src = servicenow.get_incident("INC0010004")
    assert {k: rec[k] for k in src} == src                                  # the ticket, exactly as pulled
    assert rec["trigger"]["statement"].startswith("Fired: connections above the limit.")
    assert rec["vector"]["dimension"] == 384
    assert all(set(c) == set(ingest.OPENING_FIELDS) for c in calls)        # never the close-out
    assert [t["number"] for t in ingest.tickets()] == working               # the batch


def test_pull_again_brings_only_new_and_updated_and_keeps_fingerprints(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    ingest.pull("servicenow", "2026-09-01")
    src = servicenow.get_incident("INC0010014")
    src["sys_updated_on"] = "2026-10-20T09:00:00-04:00"
    src["work_notes"].append({"at": src["sys_updated_on"], "by": "Ravi", "text": "Storage provider ticket closed."})
    lake.put(f"{servicenow.PREFIX}INC0010014.json", json.dumps(src))
    n = len(calls)
    r = ingest.pull("servicenow", "2026-06-01")
    assert r["updated"] == ["INC0010014"] and len(r["new"]) == 12 and len(r["unchanged"]) == 5
    assert len(calls) == n + 12            # the updated ticket's opening fields did not change: no new call
    assert json.loads(lake.get("servicenow/incidents/INC0010014.json"))["work_notes"][-1]["text"].startswith("Storage")
    assert ingest.batch()["numbers"] == r["new"] + r["updated"]


def test_a_failed_fingerprint_still_pulls_and_is_retried(local_lake, monkeypatch):
    _stub(monkeypatch, fail=("ledger-db-2",))
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["failed"] and "INC0010014" in r["new"]
    assert "vector" not in json.loads(lake.get("servicenow/incidents/INC0010014.json"))
    assert {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-09-01")}["INC0010014"] == "updated"
    _stub(monkeypatch)
    assert "INC0010014" in ingest.pull("servicenow", "2026-09-01")["updated"]


def test_a_missing_from_date_is_refused(local_lake):
    with pytest.raises(ValueError):
        ingest.find("servicenow", "")


def test_the_statement_is_assembled_the_same_way_every_time():
    s = ingest.statement({"fired": "pool saturated.", "observed": "", "asset_kind": "an application service",
                          "signals": ["saturation", "errors"], "early_symptoms": "requests time out"})
    assert s == ("Fired: pool saturated. Asset: an application service. Signals: saturation, errors. "
                 "Early symptoms: requests time out.")


def test_clear_empties_the_zone_and_the_batch_never_the_source(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    assert ingest.clear() == {"removed": 2}
    assert lake.keys(ingest.INCIDENTS) == [] and ingest.tickets() == [] and len(lake.keys(servicenow.PREFIX)) == 18
