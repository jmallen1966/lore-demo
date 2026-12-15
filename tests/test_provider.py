from app.assistant.provider import Message, ModelReply, ToolCall


def test_reply_becomes_assistant_message_with_blocks_intact():
    blocks = [{"type": "thinking", "signature": "opaque"}, {"type": "text", "text": "hi"}]
    reply = ModelReply(text="hi", tool_calls=[ToolCall("c1", "explore_get_entity", {"id": "e1"})],
                       stop_reason="tool_use", blocks=blocks, usage={"input": 3, "output": 2})
    msg = reply.as_message()
    assert msg == Message(role="assistant", text="hi", blocks=blocks)


def test_the_request_carries_the_whole_list_with_deferred_tools_flagged_and_the_prefix_cached():
    from app.assistant.claude import TOOL_SEARCH, request_for
    from app.assistant.provider import ToolDef
    core = ToolDef("explore_get_entity", "d", {"type": "object"}, loading="core")
    far = ToolDef("mapping_create_draft", "d", {"type": "object"}, loading="deferred")
    req = request_for("m", 100, [Message(role="user", text="hi")], [core, far], "be brief")
    assert req["tools"][0] == TOOL_SEARCH                                     # search sits beside the deferred tools
    assert [t["name"] for t in req["tools"][1:]] == ["explore_get_entity", "mapping_create_draft"]
    assert "defer_loading" not in req["tools"][1] and req["tools"][2]["defer_loading"] is True
    assert req["system"] == [{"type": "text", "text": "be brief", "cache_control": {"type": "ephemeral"}}]
    assert req["cache_control"] == {"type": "ephemeral"}
    assert req["context_management"] == {"edits": [{"type": "clear_tool_uses_20250919",
                                                    "trigger": {"type": "input_tokens", "value": 30_000},
                                                    "keep": {"type": "tool_uses", "value": 10},
                                                    "clear_at_least": {"type": "input_tokens", "value": 5_000}}]}
    assert req["output_config"] == {"effort": "medium"} and req["betas"] == ["context-management-2025-06-27", "inline-tools-2026-09-15"]
    assert request_for("m", 1, [], [core], None, "low")["output_config"] == {"effort": "low"}
    # nothing deferred: no search tool, the list as it is
    assert [t["name"] for t in request_for("m", 100, [], [core], None)["tools"]] == ["explore_get_entity"]
    assert "system" not in request_for("m", 100, [], [core], None)


def test_a_one_off_call_carries_no_cache_markers():
    from app.assistant.claude import request_for
    r = request_for("m", 10, [Message(role="user", text="hi")], [], "sys", "low", cache=False)
    assert "cache_control" not in r and r["system"] == [{"type": "text", "text": "sys"}]
    assert r["output_config"] == {"effort": "low"} and "tools" not in r


def test_the_searches_in_a_reply_are_read_from_its_blocks_and_paired_with_what_they_found():
    from app.assistant.claude import searches_in
    blocks = [{"type": "text", "text": "Let me look."},
              {"type": "server_tool_use", "id": "s1", "name": "tool_search_tool_bm25", "input": {"query": "workspace holds", "limit": 5}},
              {"type": "tool_search_tool_result", "tool_use_id": "s1",
               "content": {"type": "tool_search_tool_search_result",
                           "tool_references": [{"type": "tool_reference", "tool_name": "admin_get_workspace"},
                                               {"type": "tool_reference", "tool_name": "admin_delete_graph"}]}},
              {"type": "server_tool_use", "id": "s2", "name": "tool_search_tool_bm25", "input": {"query": "nothing"}},
              {"type": "tool_search_tool_result", "tool_use_id": "s2",
               "content": {"type": "tool_search_tool_result_error", "error_code": "unavailable", "error_message": "x"}},
              {"type": "server_tool_use", "id": "w1", "name": "web_search", "input": {"query": "not ours"}},
              {"type": "tool_use", "id": "c1", "name": "admin_get_workspace", "input": {}}]
    assert searches_in(blocks) == [
        {"query": "workspace holds", "limit": 5, "found": ["admin_get_workspace", "admin_delete_graph"], "error": ""},
        {"query": "nothing", "limit": None, "found": [], "error": "unavailable"}]
    assert searches_in([{"type": "text", "text": "hi"}]) == []


def test_a_system_message_with_tool_additions_goes_out_as_references_under_the_inline_tools_beta():
    from app.assistant.claude import _to_api
    from app.assistant.provider import Message
    assert _to_api(Message(role="system", tool_additions=("admin_get_workspace", "admin_delete_graph"))) == {
        "role": "system", "content": [{"type": "tool_addition", "tool": {"type": "tool_reference", "name": "admin_get_workspace"}},
                                      {"type": "tool_addition", "tool": {"type": "tool_reference", "name": "admin_delete_graph"}}]}
