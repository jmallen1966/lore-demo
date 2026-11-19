"""The faux ITSI (DESIGN.md, "Ingest", "The faux sources")."""
import pytest

from lore import config
from lore.collection import itsi, servicenow
from lore.storage import set_store
from lore.storage.local import LocalStore

KP = {"conn": {"title": "Connections", "unit": "%", "medium": 80, "high": 90, "critical": 95},
      "rate": {"title": "Request rate", "unit": "/s"}}


def r(at, kpi, value, entity="db"):
    return {"at": f"2026-01-01T10:{at}:00-04:00", "entity": entity, "kpi": kpi, "value": value}


def test_levels_follow_the_thresholds():
    assert [itsi.level(KP["conn"], v) for v in (79, 80, 90, 95, 99)] == ["normal", "medium", "high", "critical", "critical"]
    assert itsi.level(KP["rate"], 1000) is None


def test_an_event_only_when_the_severity_changes():
    from datetime import datetime
    reads = [r("00", "conn", 50), r("01", "conn", 85), r("02", "conn", 86), r("03", "conn", 96), r("04", "conn", 40),
             r("05", "rate", 999)]
    ev = itsi.notable_events(reads, KP, datetime.fromisoformat("2026-01-01T09:00:00-04:00"),
                             datetime.fromisoformat("2026-01-01T11:00:00-04:00"))
    assert [(e["time"][14:16], e["severity"]) for e in ev] == [("01", "medium"), ("03", "critical"), ("04", "normal")]


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(config.RECORDS_DIR))
    itsi.seed()
    yield
    set_store(None)


def test_the_episode_matches_its_ticket(local_lake):
    ep = itsi.get_episode(servicenow.episode_id("INC-004"))
    sn = servicenow.record("INC-004")
    assert ep["tickets"] == [{"system": "ServiceNow", "number": sn["number"]}]
    assert ep["first_event_time"] <= sn["opened_at"]
    assert any(e["source"] == "pool-monitor" for e in ep["notable_events"])
    assert itsi.get_episode("no-such-episode") is None
