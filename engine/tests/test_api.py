"""Access rules: passcode when exposed, refusal to start without one, cap reached."""
import pytest
from fastapi.testclient import TestClient

from lore import cli
from lore.communication.app import app


BAD_PULL = {"source": "NOPE", "opened_from": "2020-01-01"}


def test_local_host_needs_no_passcode(tmp_index, monkeypatch):
    monkeypatch.setenv("HOST", "127.0.0.1")
    r = TestClient(app).post("/api/ingest/pull", json=BAD_PULL)
    assert r.status_code == 400  # reached the handler


def test_exposed_host_requires_passcode(tmp_index, monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("DEMO_PASSCODE", "s3cret")
    client = TestClient(app)
    for path, body in [("/api/ingest/pull", BAD_PULL), ("/api/ingest/remove", {"numbers": []}),
                       ("/api/estate/build", {})]:
        assert client.post(path, json=body).status_code == 401, path
        assert client.post(path, json=body, headers={"X-Demo-Passcode": "wrong"}).status_code == 401, path
    assert client.post("/api/ingest/pull", json=BAD_PULL, headers={"X-Demo-Passcode": "s3cret"}).status_code == 400
    assert client.get("/api/status").status_code == 200  # reading needs no passcode


@pytest.mark.parametrize("path", ["/api/status", "/api/ingest", "/api/ingest/incidents", "/api/estate", "/api/estate/trust",
                                  "/api/lake/list", "/api/learn", "/api/onboarding"])
def test_every_screen_opens_on_an_empty_lake(tmp_index, monkeypatch, path):
    """What each tab asks for first answers, so a route that outlives what it calls fails here, not on the screen."""
    monkeypatch.setenv("HOST", "127.0.0.1")
    assert TestClient(app).get(path).status_code == 200, path


def test_serve_refuses_exposed_host_without_passcode(monkeypatch, capsys):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.delenv("DEMO_PASSCODE", raising=False)
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: pytest.fail("server started"))
    assert cli.main(["serve"]) == 2
    assert "DEMO_PASSCODE" in capsys.readouterr().out


def test_cap_reached_is_reported(tmp_index, monkeypatch):
    monkeypatch.setenv("LORE_MAX_MODEL_CALLS", "0")
    monkeypatch.setenv("HOST", "127.0.0.1")
    r = TestClient(app).post("/api/estate/build", json={})
    assert r.status_code == 429 and "cap" in r.json()["detail"].lower()
    assert TestClient(app).get("/api/status").json()["usage"]["reached"] is True
