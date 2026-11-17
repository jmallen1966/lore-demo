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


def test_pull_copies_the_range_as_is(local_lake):
    r = ingest.pull("servicenow", "2026-06-01", "2026-08-31")
    assert len(r["new"]) == 12 and not r["updated"] and not r["unchanged"]
    assert json.loads(lake.get("servicenow/landing/INC0010004.json")) == servicenow.get_incident("INC0010004")


def test_pulling_again_updates_and_never_duplicates(local_lake):
    ingest.pull("servicenow", "2026-06-01", "2026-08-31")
    again = ingest.pull("servicenow", "2026-06-01", "2026-09-30")
    assert len(again["unchanged"]) == 12 and len(again["new"]) == 4
    assert len(lake.keys(ingest.LANDING)) == 16
    rows = ingest.tickets()
    assert len(rows) == 16 and all(r["zones"] == ["landing"] for r in rows)


def test_a_bad_range_is_refused(local_lake):
    with pytest.raises(ValueError):
        ingest.pull("servicenow", "2026-09-01", "2026-06-01")
