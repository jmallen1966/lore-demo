"""The Claude adapter for the ModelProvider port, on the Anthropic SDK directly (no framework in between).

Provider-specific content blocks (thinking, tool_use, anything new) are kept as the SDK returned them and sent
back unchanged on the next turn. Bedrock and Vertex would be the SDK's own clients here, chosen by a setting.

The tool list is static per role (tool contract, section 11); what varies is how much of it is in the prompt.
Tools marked core are always there; deferred ones are declared with defer_loading and found by the provider's
tool search when the conversation needs them, so the prompt prefix, and its cache, stays the same from call to
call. The system prompt and the tool list are cached; the cache marker sits after the last message so each
turn's prefix is reused by the next.
"""
from __future__ import annotations

from typing import Any

import anthropic

from ..shared import config
from .provider import Message, ModelReply, OnText, StopReason, ToolCall, ToolDef

_STOP: dict[str, StopReason] = {"end_turn": "end_turn", "stop_sequence": "end_turn", "tool_use": "tool_use",
                                "max_tokens": "max_tokens", "pause_turn": "tool_use"}
TOOL_SEARCH = {"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"}


def request_for(model: str, max_tokens: int, messages: list[Message], tools: list[ToolDef],
                system: str | None) -> dict[str, Any]:
    """The request body: the whole static tool list, deferred tools flagged and the search tool beside them when
    there are any, the system prompt and the tool list cached, the cache marker on the last message."""
    request: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                               "messages": [_to_api(m) for m in messages],
                               "cache_control": {"type": "ephemeral"}}
    if system:
        request["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    if tools:
        defs: list[dict[str, Any]] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema,
                                       **({"defer_loading": True} if t.loading == "deferred" else {})} for t in tools]
        if any(t.loading == "deferred" for t in tools):
            defs.insert(0, dict(TOOL_SEARCH))
        request["tools"] = defs
    return request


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
        request = request_for(self.model, self.max_tokens, messages, tools, system)
        with self._client.messages.stream(**request) as stream:
            for piece in stream.text_stream:
                if on_text:
                    on_text(piece)
            final = stream.get_final_message()
        blocks = [b.model_dump(exclude_none=True) for b in final.content]
        text = "".join(b["text"] for b in blocks if b.get("type") == "text")
        calls = [ToolCall(id=b["id"], name=b["name"], arguments=dict(b.get("input") or {}))
                 for b in blocks if b.get("type") == "tool_use"]
        stop = _STOP.get(final.stop_reason or "", "end_turn")
        if stop == "tool_use" and not calls:
            stop = "end_turn"                       # a paused turn with nothing to run: the text is the reply
        return ModelReply(text=text, tool_calls=calls, stop_reason=stop, blocks=blocks,
                          usage={"input": final.usage.input_tokens, "output": final.usage.output_tokens,
                                 "cache_read": final.usage.cache_read_input_tokens or 0,
                                 "cache_written": final.usage.cache_creation_input_tokens or 0})


def _to_api(m: Message) -> dict[str, Any]:
    if m.role == "assistant":
        return {"role": "assistant", "content": m.blocks if m.blocks else (m.text or "")}
    if m.tool_results:
        return {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r.call_id, "content": r.content, "is_error": r.is_error}
            for r in m.tool_results]}
    return {"role": "user", "content": m.text or ""}
