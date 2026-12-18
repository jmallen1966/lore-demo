import pytest

from app.assistant.conversation import InMemoryConversationStore
from app.assistant.fake import FakeProvider
from app.assistant.loop import Assistant
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ModelReply, ToolCall


@pytest.fixture
def runner(mcp_url):
    r = MCPTools(http_connect(mcp_url, token="dev-viewer"))
    yield r
    r.close()


def test_lists_the_placeholder_tool_with_a_flat_schema(runner):
    tools = {t.name: t for t in runner.tools()}
    t = tools["explore_get_status"]
    assert "reachable" in t.description
    assert t.group == "Explore" and t.group_about.startswith("Find and understand") and t.group_order == 0
    assert tools["review_list_work"].leads_to == ("review_list_candidates", "review_propose_match")   # leads_to crosses MCP as meta
    assert t.input_schema["type"] == "object" and "oneOf" not in t.input_schema and "anyOf" not in t.input_schema
    assert t.kind == "read" and t.display_hint == "status"      # from the registry, through the tool's metadata


def test_calls_the_tool_and_returns_its_text(runner):
    r = runner.run(ToolCall("c1", "explore_get_status", {}))
    assert r.call_id == "c1" and not r.is_error and '"connected"' in r.content and "true" in r.content


def test_unknown_tool_is_an_error_result_not_an_exception(runner):
    r = runner.run(ToolCall("c2", "explore_get_nothing", {}))
    assert r.is_error and r.call_id == "c2"


def test_loop_drives_a_tool_call_through_mcp(runner):
    script = [ModelReply(text="", tool_calls=[ToolCall("c1", "explore_get_status", {})], stop_reason="tool_use",
                         blocks=[{"type": "tool_use", "id": "c1", "name": "explore_get_status", "input": {}}]),
              ModelReply(text="Connected.", tool_calls=[], stop_reason="end_turn",
                         blocks=[{"type": "text", "text": "Connected."}])]
    provider = FakeProvider(script)
    reply = Assistant(provider, InMemoryConversationStore(), runner).run("conv", "is lore connected?")
    assert reply.text == "Connected."
    assert reply.trace == [{"tool": "explore_get_status", "ms": reply.trace[0]["ms"], "error": False, "how": "core"}]   # core: in the list the server gave
    assert [t.name for t in provider.calls[0][1]] == ["explore_get_status", "explore_get_schema", "explore_search_entities", "explore_get_entity", "explore_count_entities", "explore_get_graph", "explore_get_guide", "explore_get_about", "explore_list_runbooks", "explore_get_runbook", "review_list_work"]   # the tool list
    assert '"connected"' in provider.calls[1][0][-1].tool_results[0].content   # and got the result back


def test_the_runner_learns_who_the_token_belongs_to_from_the_core(runner, mcp_url):
    runner.tools()
    assert runner.who() == "dev-viewer"
    nobody = MCPTools(http_connect(mcp_url, token="not-a-user"))
    try:
        assert nobody.tools() == [] and nobody.who() == ""      # the core names nobody, so the runner says nobody
    finally:
        nobody.close()
