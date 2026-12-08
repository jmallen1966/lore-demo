from app.assistant.provider import Message, ModelReply, ToolCall


def test_reply_becomes_assistant_message_with_blocks_intact():
    blocks = [{"type": "thinking", "signature": "opaque"}, {"type": "text", "text": "hi"}]
    reply = ModelReply(text="hi", tool_calls=[ToolCall("c1", "explore_get_entity", {"id": "e1"})],
                       stop_reason="tool_use", blocks=blocks, usage={"input": 3, "output": 2})
    msg = reply.as_message()
    assert msg == Message(role="assistant", text="hi", blocks=blocks)
