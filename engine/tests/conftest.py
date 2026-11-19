import os

import pytest

os.environ["LORE_OTEL"] = "off"   # tests record no telemetry (the app sets it up when imported)

from lore import config
from lore.storage import db


@pytest.fixture()
def tmp_index(tmp_path, monkeypatch):
    """A throwaway index and state folder, so tests never touch data/state."""
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(config, "db_path", lambda: tmp_path / "state" / "lore.db")
    idx = db.Index(tmp_path / "state" / "lore.db")
    db.set_index(idx)
    yield idx
    db.set_index(None)
