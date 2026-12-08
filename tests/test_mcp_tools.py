import socket
import threading
import time

import pytest
import uvicorn

from app.assistant.conversation import InMemoryConversationStore
from app.assistant.fake import FakeProvider
from app.assistant.loop import Assistant
from app.assistant.mcp_tools import MCPTools, http_connect, in_process_connect
from app.assistant.provider import ModelReply, ToolCall
from app.mcp_server.server import server


@pytest.fixture
def runner():
    r = MCPTools(in_process_connect(server))
    yield r
    r.close()


def test_lists_the_placeholder_tool_with_a_flat_schema(runner):
    tools = {t.name: t for t in runner.tools()}
    t = tools["explore_get_status"]
    assert "Use when" in t.description
    assert t.input_schema["type"] == "object" and "oneOf" not in t.input_schema and "anyOf" not in t.input_schema


def test_calls_the_tool_and_returns_its_text(runner):
    r = runner.run(ToolCall("c1", "explore_get_status", {}), idempotency_key="k1")
    assert r.call_id == "c1" and not r.is_error and '"connected"' in r.content and "true" in r.content


def test_unknown_tool_is_an_error_result_not_an_exception(runner):
    r = runner.run(ToolCall("c2", "explore_get_nothing", {}), idempotency_key="k2")
    assert r.is_error and r.call_id == "c2"


def test_loop_drives_a_tool_call_through_mcp(runner):
    script = [ModelReply(text="", tool_calls=[ToolCall("c1", "explore_get_status", {})], stop_reason="tool_use",
                         blocks=[{"type": "tool_use", "id": "c1", "name": "explore_get_status", "input": {}}]),
              ModelReply(text="Connected.", tool_calls=[], stop_reason="end_turn",
                         blocks=[{"type": "text", "text": "Connected."}])]
    provider = FakeProvider(script)
    reply = Assistant(provider, InMemoryConversationStore(), runner).run("conv", "is lore connected?")
    assert reply.text == "Connected."
    assert reply.trace == [{"tool": "explore_get_status", "ms": reply.trace[0]["ms"], "error": False}]
    assert [t.name for t in provider.calls[0][1]] == ["explore_get_status"]   # the model saw the tool list
    assert '"connected"' in provider.calls[1][0][-1].tool_results[0].content   # and got the result back


def test_over_real_http_transport():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg = uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port, log_level="warning")
    http = uvicorn.Server(cfg)
    threading.Thread(target=http.run, daemon=True).start()
    for _ in range(50):
        if http.started:
            break
        time.sleep(0.1)
    runner = MCPTools(http_connect(f"http://127.0.0.1:{port}/mcp", token="dev-token"))
    try:
        assert [t.name for t in runner.tools()] == ["explore_get_status"]
        r = runner.run(ToolCall("c1", "explore_get_status", {}), idempotency_key="k")
        assert not r.is_error and '"connected"' in r.content
    finally:
        runner.close()
        http.should_exit = True
