"""One suite for every ModelProvider adapter (architecture.md, section 7). The fake always runs; Claude runs only
with LORE_LIVE_TESTS=1 and an API key, since it calls the network."""
import os

import pytest

from app.assistant.fake import FakeProvider
from app.assistant.provider import Message, ModelReply, ToolCall, ToolDef, ToolResult
from app.shared import config

TOOL = ToolDef("explore_get_entity", "Returns one entity by its id. Use it whenever asked about a specific entity id.",
               {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]})


def text_reply(text):
    return ModelReply(text=text, tool_calls=[], stop_reason="end_turn", blocks=[{"type": "text", "text": text}])


def tool_reply(name, args):
    return ModelReply(text="", tool_calls=[ToolCall("c1", name, args)], stop_reason="tool_use",
                      blocks=[{"type": "tool_use", "id": "c1", "name": name, "input": args}])


@pytest.fixture(params=["fake", "claude"])
def make(request):
    """A factory: make(script) gives a provider. The fake plays the script; Claude ignores it."""
    if request.param == "fake":
        return lambda script: FakeProvider(script)
    if os.environ.get("LORE_LIVE_TESTS") != "1" or not config.anthropic_api_key():
        pytest.skip("live model test: set LORE_LIVE_TESTS=1 and an API key")
    from app.assistant.claude import ClaudeProvider
    return lambda script: ClaudeProvider(max_tokens=300)


def test_answers_with_text(make):
    p = make([text_reply("Hello.")])
    r = p.complete([Message("user", text="Say hello in one word.")], [])
    assert r.text.strip() and r.stop_reason == "end_turn" and r.tool_calls == []
    assert r.as_message().role == "assistant"


def test_calls_a_tool_then_uses_its_result(make):
    p = make([tool_reply("explore_get_entity", {"id": "e-42"}), text_reply("e-42 is Billing.")])
    history = [Message("user", text="Use the explore_get_entity tool to fetch entity e-42, then tell me its name.")]
    r = p.complete(history, [TOOL])
    assert r.stop_reason == "tool_use" and len(r.tool_calls) == 1
    call = r.tool_calls[0]
    assert call.name == "explore_get_entity" and call.arguments.get("id") == "e-42"
    history += [r.as_message(),
                Message("user", tool_results=[ToolResult(call.id, '{"id": "e-42", "name": "Billing"}')])]
    r2 = p.complete(history, [TOOL])
    assert r2.stop_reason == "end_turn" and "Billing" in r2.text


def test_streams_the_same_text_it_returns(make):
    p = make([text_reply("One two three.")])
    pieces = []
    r = p.complete([Message("user", text="Count to three in words, one line.")], [], on_text=pieces.append)
    assert "".join(pieces) == r.text and r.text


def test_reports_token_counts_only(make):
    p = make([text_reply("ok")])
    r = p.complete([Message("user", text="Reply with ok.")], [])
    assert set(r.usage) <= {"input", "output"} and all(isinstance(v, int) for v in r.usage.values())
