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
    # nothing deferred: no search tool, the list as it is
    assert [t["name"] for t in request_for("m", 100, [], [core], None)["tools"]] == ["explore_get_entity"]
    assert "system" not in request_for("m", 100, [], [core], None)
