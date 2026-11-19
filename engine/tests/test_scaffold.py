import pytest

from lore.engine import gateway


def test_index_creates_tables(tmp_index):
    names = {r["name"] for r in tmp_index.all("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "usage" in names
    assert tmp_index.one("PRAGMA journal_mode")["journal_mode"] == "wal"


def test_call_cap_blocks_calls(tmp_index, monkeypatch):
    monkeypatch.setenv("LORE_MAX_MODEL_CALLS", "0")
    with pytest.raises(gateway.CapReached):
        gateway._reserve_call()


def test_stable_hash_ignores_key_order():
    assert gateway.stable_hash({"a": 1, "b": 2}) == gateway.stable_hash({"b": 2, "a": 1})
