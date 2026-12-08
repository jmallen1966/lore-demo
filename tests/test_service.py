import json

from fastapi.testclient import TestClient

from app.assistant.service import app

client = TestClient(app)


def events(r) -> list[dict]:
    assert r.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[len("data: "):]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_health_names_the_provider():
    assert client.get("/health").json() == {"ok": True, "provider": "fake"}


def test_send_message_streams_the_steps_then_a_structured_reply():
    r = client.post("/conversations/c1/messages", json={"text": "who owns billing?"})
    assert r.status_code == 200
    got = events(r)
    assert [e["event"] for e in got] == ["reply"]          # the fake model calls no tools
    body = got[-1]
    assert body["text"] == "Fake model. You said: who owns billing?"
    assert body["views"] == [] and body["actions"] == [] and body["trace"] == []


def test_the_token_is_forwarded_not_interpreted():
    """The service runs one assistant per token; two tokens never share an MCP connection."""
    from app.assistant.service import assistants
    a = assistants.for_token("dev-viewer")
    b = assistants.for_token("dev-editor")
    assert a is not b and assistants.for_token("dev-viewer") is a


def test_the_system_prompt_file_is_sent_on_every_call():
    from app.assistant.service import SYSTEM_PROMPT, assistants
    client.post("/conversations/c2/messages", json={"text": "hi"}, headers={"X-Lore-Token": "dev-viewer"})
    sent = assistants.provider.calls[-1][2]
    assert sent == SYSTEM_PROMPT.read_text().strip() and "plainly" in sent
