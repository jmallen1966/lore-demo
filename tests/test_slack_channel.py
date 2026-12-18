"""Lore in Slack, the question path: which events are for Lore, who the sender is to Lore, the call to the
conversation service and the reply. All on dicts and a fake service; no Slack SDK, no network."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.channels.slack.channel import FAILED, NOT_KNOWN, Lore, People, addressed, handle

BOT = "U0BOTBOTBOT"
PEOPLE = People({"U0123ABCDEF": "dev-editor"}, "development")


def said():
    out = []
    return out, (lambda channel, text, thread: out.append((channel, text, thread)))


def sse(*events) -> httpx.Response:
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events)
    return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})


def fake_service(respond):
    """A Lore client over a service made of one function: (request) -> response."""
    return Lore("http://lore", httpx.Client(transport=httpx.MockTransport(respond)))


def test_the_people_table_is_a_development_bridge_and_refuses_production():
    with pytest.raises(RuntimeError, match="LORE_ENV=production"):
        People({}, "production")
    assert PEOPLE.token_for("U0123ABCDEF") == "dev-editor" and PEOPLE.token_for("U0NOBODY00") is None


def test_a_direct_message_is_for_lore_and_is_one_conversation():
    event = {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF",
             "text": "who owns billing?", "ts": "1700000000.000100"}
    assert addressed(event, BOT) == ("who owns billing?", None, "slack-D0AAAAAAAAA")


def test_a_mention_in_a_channel_is_for_lore_and_the_thread_is_the_conversation():
    event = {"type": "app_mention", "channel": "C0INCIDENT1", "user": "U0123ABCDEF", "ts": "1700000001.000200",
             "thread_ts": "1700000000.000100", "text": f"<@{BOT}> what does the runbook say &amp; who is on call?"}
    assert addressed(event, BOT) == ("what does the runbook say & who is on call?", "1700000000.000100",
                                     "slack-C0INCIDENT1-1700000000-000100")
    top = dict(event, thread_ts=None)
    assert addressed(top, BOT)[1:] == ("1700000001.000200", "slack-C0INCIDENT1-1700000001-000200")


@pytest.mark.parametrize("event", [
    {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF", "text": "x", "bot_id": "B01"},
    {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF", "text": "x", "subtype": "message_changed"},
    {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": BOT, "text": "x"},
    {"type": "message", "channel_type": "channel", "channel": "C0INCIDENT1", "user": "U0123ABCDEF", "text": "not to lore"},
    {"type": "app_mention", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF", "text": f"<@{BOT}> twice", "ts": "1.2"},
    {"type": "app_mention", "channel": "C0INCIDENT1", "user": "U0123ABCDEF", "text": f"<@{BOT}>  ", "ts": "1.2"},
    {"type": "reaction_added", "channel": "C0INCIDENT1", "user": "U0123ABCDEF"},
])
def test_what_is_not_for_lore_gets_no_reply(event):
    assert addressed(event, BOT) is None
    out, say = said()
    assert handle(event, BOT, PEOPLE, fake_service(lambda r: pytest.fail("the service was called")), say) is None
    assert out == []


def test_a_known_person_is_forwarded_as_themselves_and_hears_the_reply():
    seen = {}

    def respond(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["token"], seen["body"] = request.url.path, request.headers["x-lore-token"], json.loads(request.content)
        return sse({"event": "step", "tool": "explore_find", "status": "started"},
                   {"event": "reply", "text": "Billing is owned by the Payments team.", "views": [], "actions": [], "trace": []})

    out, say = said()
    event = {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF", "text": "who owns billing?"}
    assert handle(event, BOT, PEOPLE, fake_service(respond), say) == "Billing is owned by the Payments team."
    assert seen == {"path": "/conversations/slack-D0AAAAAAAAA/messages", "token": "dev-editor", "body": {"text": "who owns billing?"}}
    assert out == [("D0AAAAAAAAA", "Billing is owned by the Payments team.", None)]


def test_a_stranger_is_told_lore_does_not_know_them_and_the_service_is_never_called():
    out, say = said()
    event = {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0STRANGER1", "text": "hello?"}
    handle(event, BOT, PEOPLE, fake_service(lambda r: pytest.fail("the service was called")), say)
    assert out == [("D0AAAAAAAAA", NOT_KNOWN, None)]


@pytest.mark.parametrize("response, says", [
    (lambda r: httpx.Response(401, json={"detail": "sign in first"}), NOT_KNOWN),
    (lambda r: sse({"event": "error", "message": "the assistant failed: TimeoutError"}), FAILED),
    (lambda r: sse({"event": "step", "tool": "x", "status": "started"}), FAILED),
    (lambda r: httpx.Response(503), FAILED),
])
def test_a_failure_is_one_plain_line_to_the_person(response, says):
    out, say = said()
    event = {"type": "app_mention", "channel": "C0INCIDENT1", "user": "U0123ABCDEF", "ts": "1.2", "text": f"<@{BOT}> hi"}
    handle(event, BOT, PEOPLE, fake_service(response), say)
    assert out == [("C0INCIDENT1", says, "1.2")]


def test_end_to_end_against_the_conversation_service_on_the_fake_model():
    from app.assistant.service import app
    lore = Lore("http://testserver", TestClient(app))
    out, say = said()
    event = {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": "U0123ABCDEF", "text": "who owns billing?"}
    handle(event, BOT, PEOPLE, lore, say)
    assert out == [("D0AAAAAAAAA", "Fake model. You said: who owns billing?", None)]
