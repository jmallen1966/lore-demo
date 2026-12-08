"""The Claude adapter for the ModelProvider port, on the Anthropic SDK directly (no framework in between).

Provider-specific content blocks (thinking, tool_use, anything new) are kept as the SDK returned them and sent
back unchanged on the next turn. Bedrock and Vertex would be the SDK's own clients here, chosen by a setting.
"""
from __future__ import annotations

from typing import Any

import anthropic

from ..shared import config
from .provider import Message, ModelReply, OnText, StopReason, ToolCall, ToolDef

_STOP: dict[str, StopReason] = {"end_turn": "end_turn", "stop_sequence": "end_turn", "tool_use": "tool_use",
                                "max_tokens": "max_tokens"}


class ClaudeProvider:
    def __init__(self, model: str | None = None, max_tokens: int | None = None, api_key: str | None = None):
        key = api_key or config.anthropic_api_key()
        if not key:
            raise RuntimeError("no API key: set LORE_ANTHROPIC_API_KEY")
        self.model = model or config.assistant_model()
        self.max_tokens = max_tokens or config.assistant_max_tokens()
        self._client = anthropic.Anthropic(api_key=key)

    def complete(self, messages: list[Message], tools: list[ToolDef], *, system: str | None = None,
                 on_text: OnText | None = None) -> ModelReply:
        request: dict[str, Any] = {"model": self.model, "max_tokens": self.max_tokens,
                                   "messages": [_to_api(m) for m in messages]}
        if system:
            request["system"] = system
        if tools:
            request["tools"] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                                for t in tools]
        with self._client.messages.stream(**request) as stream:
            for piece in stream.text_stream:
                if on_text:
                    on_text(piece)
            final = stream.get_final_message()
        blocks = [b.model_dump(exclude_none=True) for b in final.content]
        text = "".join(b["text"] for b in blocks if b.get("type") == "text")
        calls = [ToolCall(id=b["id"], name=b["name"], arguments=dict(b.get("input") or {}))
                 for b in blocks if b.get("type") == "tool_use"]
        return ModelReply(text=text, tool_calls=calls, stop_reason=_STOP.get(final.stop_reason or "", "end_turn"),
                          blocks=blocks,
                          usage={"input": final.usage.input_tokens, "output": final.usage.output_tokens})


def _to_api(m: Message) -> dict[str, Any]:
    if m.role == "assistant":
        return {"role": "assistant", "content": m.blocks if m.blocks else (m.text or "")}
    if m.tool_results:
        return {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r.call_id, "content": r.content, "is_error": r.is_error}
            for r in m.tool_results]}
    return {"role": "user", "content": m.text or ""}
