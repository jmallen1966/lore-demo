"""The data lake explorer is read-only and refuses paths outside the lake."""
from fastapi.testclient import TestClient

from lore.communication.app import app


def test_bad_paths_are_refused():
    c = TestClient(app)
    assert c.get("/api/lake/object", params={"key": "../etc/passwd"}).status_code == 400
    assert c.get("/api/lake/object", params={"key": "sources/"}).status_code == 400
    assert c.get("/api/lake/list", params={"prefix": "../"}).status_code == 400


def test_there_is_no_way_to_write():
    c = TestClient(app)
    assert c.post("/api/lake/object", params={"key": "x.json"}).status_code in (404, 405)


def test_a_large_file_is_cut_for_viewing_and_whole_for_copying(tmp_path, monkeypatch):
    from lore import config
    from lore.communication import routes_lake
    from lore.storage import lake
    from lore.storage import set_store
    from lore.storage.local import LocalStore
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(routes_lake, "MAX_BYTES", 10)
    set_store(LocalStore(tmp_path / "records"))
    try:
        lake.put("x/big.txt", "0123456789abcdef")
        c = TestClient(app)
        cut = c.get("/api/lake/object", params={"key": "x/big.txt"}).json()
        assert cut["truncated"] and cut["text"] == "0123456789"
        whole = c.get("/api/lake/object", params={"key": "x/big.txt", "full": "true"}).json()
        assert not whole["truncated"] and whole["text"] == "0123456789abcdef"
    finally:
        set_store(None)
