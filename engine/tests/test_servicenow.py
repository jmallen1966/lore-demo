"""The faux ServiceNow (DESIGN.md, "Ingest", "The faux ServiceNow"), run against a local folder."""
import pytest

from lore import config
from lore.collection import servicenow as sn
from lore.storage import set_store
from lore.storage.local import LocalStore


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(config.RECORDS_DIR))
    sn.seed()
    yield
    set_store(None)


def test_a_record_carries_the_episode_the_way_the_integration_writes_it():
    rec = sn.record("INC-004")
    assert rec["number"] == "INC0010004"
    assert rec["description"].startswith("ITSI episode: ") and "Details: " in rec["description"]
    assert rec["correlation_id"] == sn.episode_id("INC-004") and rec["correlation_display"] == "Splunk ITSI"
    assert list(rec).index("description") == list(rec).index("short_description") + 1


def test_episode_ids_are_stable_and_distinct():
    assert sn.episode_id("INC-001") == sn.episode_id("INC-001") != sn.episode_id("INC-002")


def test_list_by_opened_date_is_inclusive_and_ordered(local_lake):
    june_aug = sn.list_incidents("2026-06-01", "2026-08-31")
    assert [r["number"] for r in june_aug] == [f"INC00100{n:02d}" for n in range(1, 13)]
    one_day = sn.list_incidents("2026-06-24", "2026-06-24")
    assert [r["number"] for r in one_day] == ["INC0010004"]
    assert sn.list_incidents("2025-01-01", "2025-12-31") == []


def test_get_one_ticket(local_lake):
    assert sn.get_incident("INC0010004")["cmdb_ci"]["display_value"] == "payments-db"
    assert sn.get_incident("INC9999999") is None
