from fastapi.testclient import TestClient

from app.assistant.service import app

client = TestClient(app)


def test_health_names_the_provider():
    assert client.get("/health").json() == {"ok": True, "provider": "fake"}


def test_send_message_returns_a_structured_reply():
    r = client.post("/conversations/c1/messages", json={"text": "who owns billing?"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "Fake model. You said: who owns billing?"
    assert body["views"] == [] and body["actions"] == [] and body["trace"] == []
