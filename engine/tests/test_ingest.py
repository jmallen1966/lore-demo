"""Ingest's pull: a date range from the source into the landing zone, as-is, never duplicated."""
import json

import pytest

from lore import config, ingest
from lore.sources import itsi, lake, pagerduty, servicenow, slack
from lore.store import set_store
from lore.store.local import LocalStore


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(config.RECORDS_DIR))
    for src in (servicenow, itsi, pagerduty, slack):
        src.seed()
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
    rec = json.loads(lake.get(ingest.key("INC0010004")))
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
    assert json.loads(lake.get(ingest.key("INC0010014")))["work_notes"][-1]["text"].startswith("Storage")
    assert ingest.batch()["numbers"] == r["new"] + r["updated"]


def test_a_failed_fingerprint_still_pulls_and_is_retried(local_lake, monkeypatch):
    _stub(monkeypatch, fail=("ledger-db-2",))
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["failed"] and "INC0010014" in r["new"]
    assert "vector" not in json.loads(lake.get(ingest.key("INC0010014")))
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
    assert ingest.clear() == {"removed": 10}            # 2 incidents, 5 files each
    assert lake.keys(ingest.INCIDENTS) == [] and ingest.tickets() == [] and len(lake.keys(servicenow.PREFIX)) == 18


def test_the_pull_follows_the_links_into_the_incident_folder(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    ticket = json.loads(lake.get(ingest.key("INC0010004")))
    ep = json.loads(lake.get(ingest.key("INC0010004", "itsi.json")))
    page = json.loads(lake.get(ingest.key("INC0010004", "pagerduty.json")))
    ch = json.loads(lake.get(ingest.key("INC0010004", "slack.json")))
    assert ep["episode_id"] == ticket["correlation_id"]
    assert page["id"] == ticket["pagerduty_incident"]["id"]
    assert ch["channel"]["id"] == page["conference_bridge"]["slack_channel"]["id"]
    man = json.loads(lake.get(ingest.key("INC0010004", "manifest.json")))
    assert [x["record"] for x in man["links"] if x["found"]] == ["itsi", "pagerduty", "slack"]
    assert ingest.tickets()[0]["holds"] == ["ticket", "itsi", "pagerduty", "slack"]


def test_a_link_that_cannot_be_followed_is_recorded_not_fatal(local_lake, monkeypatch):
    _stub(monkeypatch)
    src = servicenow.get_incident("INC0010004")
    del src["pagerduty_incident"]
    lake.put(f"{servicenow.PREFIX}INC0010004.json", json.dumps(src))
    r = ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    assert r["new"] == ["INC0010004"] and r["unlinked"] == ["INC0010004: pagerduty, slack"]
    row = ingest.tickets()[0]
    assert row["holds"] == ["ticket", "itsi"] and row["missing"] == ["pagerduty", "slack"]


def test_each_record_is_stamped_with_its_data_date_by_its_writer(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    ticket = json.loads(lake.get(ingest.key("INC0010004")))
    assert lake.data_date(ingest.key("INC0010004")) == ticket["opened_at"]
    ep = json.loads(lake.get(ingest.key("INC0010004", "itsi.json")))
    assert lake.data_date(ingest.key("INC0010004", "itsi.json")) == ep["first_event_time"]
    assert lake.data_date(ingest.key("INC0010004", "manifest.json")) is None      # ingest's own record
    listing = lake.list_dir("incidents/INC0010004/")
    assert [f["key"].rsplit("/", 1)[-1] for f in listing["files"]] == \
        ["itsi.json", "manifest.json", "pagerduty.json", "slack.json", "ticket.json"]   # no metadata files listed
    assert {f["key"].rsplit("/", 1)[-1]: f["data_date"] for f in listing["files"]}["ticket.json"] == ticket["opened_at"]


def test_remove_deletes_chosen_incidents_whole_and_updates_the_batch(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-09-20")                      # INC0010016, 17, 18
    assert [r["number"] for r in ingest.ingested()] == ["INC0010016", "INC0010017", "INC0010018"]
    assert ingest.remove(["INC0010017"]) == {"removed": ["INC0010017"]}
    assert lake.keys("incidents/INC0010017/") == []
    assert [r["number"] for r in ingest.ingested()] == ["INC0010016", "INC0010018"]
    assert ingest.batch()["numbers"] == ["INC0010016", "INC0010018"]
    assert len(lake.keys(servicenow.PREFIX)) == 18                # the source is untouched
    assert {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-09-20")}["INC0010017"] == "new"
    with pytest.raises(ValueError):
        ingest.remove(["../sources"])


def test_removing_every_incident_of_the_batch_forgets_it(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")                      # INC0010017, 18
    ingest.remove(["INC0010017", "INC0010018"])
    assert ingest.batch() == {"pulled_at": None, "from": None, "numbers": []} and ingest.ingested() == []
