"""Access rules: passcode when exposed, refusal to start without one, cap reached."""
import pytest
from fastapi.testclient import TestClient

from lore import cli
from lore.api.app import app


def test_local_host_needs_no_passcode(monkeypatch):
    monkeypatch.setenv("HOST", "127.0.0.1")
    r = TestClient(app).post("/api/walk/NOPE/clear")
    assert r.status_code == 404  # reached the handler


def test_exposed_host_requires_passcode(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("DEMO_PASSCODE", "s3cret")
    client = TestClient(app)
    for path, body in [("/api/walk/NOPE/clear", {}), ("/api/walk/clear-all", {}), ("/api/walk/NOPE/run", {}),
                       ("/api/virtual/build", {"key": "x"})]:
        assert client.post(path, json=body).status_code == 401, path
        assert client.post(path, json=body, headers={"X-Demo-Passcode": "wrong"}).status_code == 401, path
    assert client.post("/api/walk/NOPE/clear", headers={"X-Demo-Passcode": "s3cret"}).status_code == 404
    assert client.get("/api/status").status_code == 200  # reading needs no passcode


def test_serve_refuses_exposed_host_without_passcode(monkeypatch, capsys):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.delenv("DEMO_PASSCODE", raising=False)
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: pytest.fail("server started"))
    assert cli.main(["serve"]) == 2
    assert "DEMO_PASSCODE" in capsys.readouterr().out


def test_cap_reached_is_reported(tmp_index, monkeypatch):
    monkeypatch.setenv("LORE_MAX_MODEL_CALLS", "0")
    monkeypatch.setenv("HOST", "127.0.0.1")
    from lore.incidents import working_incidents
    r = TestClient(app).post(f"/api/walk/{working_incidents()[0]}/run")
    assert r.status_code == 429 and "cap" in r.json()["detail"].lower()
    assert TestClient(app).get("/api/status").json()["usage"]["reached"] is True
