"""A scripted ModelProvider for tests and for running the assistant with no model behind it."""
from __future__ import annotations

from .provider import Message, ModelReply, OnText, ToolDef


class FakeProvider:
    """Returns `script` replies in order; once the script is used up, echoes the last user text.

    Every call is recorded in `calls` as (messages, tools, system) so tests can check what the loop sent.
    """

    model = "fake"

    def __init__(self, script: list[ModelReply] | None = None):
        self.script = list(script or [])
        self.calls: list[tuple[list[Message], list[ToolDef], str | None]] = []

    def complete(self, messages: list[Message], tools: list[ToolDef], *, system: str | None = None,
                 on_text: OnText | None = None) -> ModelReply:
        self.calls.append((list(messages), list(tools), system))
        if self.script:
            reply = self.script.pop(0)
        else:
            last = next((m.text for m in reversed(messages) if m.role == "user" and m.text), "")
            text = f"Fake model. You said: {last}"
            reply = ModelReply(text=text, tool_calls=[], stop_reason="end_turn",
                               blocks=[{"type": "text", "text": text}], usage={"input": 0, "output": 0})
        if on_text and reply.text:
            on_text(reply.text)
        return reply
