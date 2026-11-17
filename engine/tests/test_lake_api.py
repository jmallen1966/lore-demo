"""The data lake explorer is read-only and refuses paths outside the lake."""
from fastapi.testclient import TestClient

from lore.api.app import app


def test_bad_paths_are_refused():
    c = TestClient(app)
    assert c.get("/api/lake/object", params={"key": "../etc/passwd"}).status_code == 400
    assert c.get("/api/lake/object", params={"key": "sources/"}).status_code == 400
    assert c.get("/api/lake/list", params={"prefix": "../"}).status_code == 400


def test_there_is_no_way_to_write():
    c = TestClient(app)
    assert c.post("/api/lake/object", params={"key": "x.json"}).status_code in (404, 405)
