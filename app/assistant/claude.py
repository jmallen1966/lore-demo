"""The Claude adapter for the ModelProvider port, on the Anthropic SDK directly (no framework in between).

Provider-specific content blocks (thinking, tool_use, anything new) are kept as the SDK returned them and sent
back unchanged on the next turn. Bedrock and Vertex would be the SDK's own clients here, chosen by a setting.

Old tool results are cleared server-side once the history is long (context editing): the model's own sentences
stay, so it still knows what it found and said; the raw result of a read many turns back is dropped, and it reads
again if it needs it. Effort is a setting, medium by default; the evaluation set decides where it goes.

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
BETAS = ["context-management-2025-06-27", "inline-tools-2026-09-15"]   # the second: tool_addition by reference
# once the history passes the trigger, the oldest tool results go, at least this many tokens of them, and the
# results of the last `keep` tool calls stay whole
CLEAR_OLD_RESULTS = {"type": "clear_tool_uses_20250919",
                     "trigger": {"type": "input_tokens", "value": 30_000},
                     "keep": {"type": "tool_uses", "value": 10},
                     "clear_at_least": {"type": "input_tokens", "value": 5_000}}


def request_for(model: str, max_tokens: int, messages: list[Message], tools: list[ToolDef],
                system: str | None, effort: str = "medium", cache: bool = True) -> dict[str, Any]:
    """The request body: the whole static tool list, deferred tools flagged and the search tool beside them when
    there are any, the system prompt and the tool list cached, the cache marker on the last message, old tool
    results cleared past the trigger, and the effort. `cache=False` is for a one-off call whose content no later
    call reuses (a job's single call): no cache markers, since a cache write costs more than a plain read."""
    request: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                               "messages": [_to_api(m) for m in messages],
                               "context_management": {"edits": [dict(CLEAR_OLD_RESULTS)]},
                               "output_config": {"effort": effort},
                               "betas": list(BETAS)}
    if cache:
        request["cache_control"] = {"type": "ephemeral"}
    if system:
        request["system"] = [{"type": "text", "text": system, **({"cache_control": {"type": "ephemeral"}} if cache else {})}]
    if tools:
        defs: list[dict[str, Any]] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema,
                                       **({"defer_loading": True} if t.loading == "deferred" else {})} for t in tools]
        if any(t.loading == "deferred" for t in tools):
            defs.insert(0, dict(TOOL_SEARCH))
        request["tools"] = defs
    return request


class ClaudeProvider:
    def __init__(self, model: str | None = None, max_tokens: int | None = None, api_key: str | None = None,
                 effort: str | None = None, cache: bool = True):
        key = api_key or config.anthropic_api_key()
        if not key:
            raise RuntimeError("no API key: set LORE_ANTHROPIC_API_KEY")
        self.model = model or config.assistant_model()
        self.max_tokens = max_tokens or config.assistant_max_tokens()
        self.effort = effort or config.assistant_effort()
        self.cache = cache
        self._client = anthropic.Anthropic(api_key=key)

    def complete(self, messages: list[Message], tools: list[ToolDef], *, system: str | None = None,
                 on_text: OnText | None = None) -> ModelReply:
        request = request_for(self.model, self.max_tokens, messages, tools, system, self.effort, self.cache)
        with self._client.beta.messages.stream(**request) as stream:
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
        edits = final.context_management.applied_edits if final.context_management else []
        return ModelReply(text=text, tool_calls=calls, stop_reason=stop, blocks=blocks,
                          usage={"input": final.usage.input_tokens, "output": final.usage.output_tokens,
                                 "cache_read": final.usage.cache_read_input_tokens or 0,
                                 "cache_written": final.usage.cache_creation_input_tokens or 0,
                                 "cleared": sum(getattr(e, "cleared_input_tokens", 0) for e in edits)},
                          searches=searches_in(blocks))


def searches_in(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tool searches in a reply's blocks, in order: each server_tool_use of the search tool paired with its
    tool_search_tool_result by id, as {"query", "limit", "found": [tool names], "error"}. A search is run by the
    provider inside the request and stops the model once; nothing else in the loop sees it, so this is where it
    is read (section 16)."""
    results: dict[str, dict[str, Any]] = {}
    for b in blocks:
        if b.get("type") == "tool_search_tool_result":
            results[str(b.get("tool_use_id", ""))] = b.get("content") or {}
    out = []
    for b in blocks:
        if b.get("type") != "server_tool_use" or b.get("name") != TOOL_SEARCH["name"]:
            continue
        inp = b.get("input") or {}
        content = results.get(str(b.get("id", "")), {})
        refs = content.get("tool_references") if isinstance(content, dict) else None
        out.append({"query": str(inp.get("query", "")), "limit": inp.get("limit"),
                    "found": [str(r.get("tool_name", "")) for r in (refs or []) if isinstance(r, dict)],
                    "error": str(content.get("error_code", "")) if isinstance(content, dict) else ""})
    return out


def _to_api(m: Message) -> dict[str, Any]:
    if m.role == "system":
        # a declared deferred tool, loaded by reference: the model gets its definition with no search
        return {"role": "system", "content": [{"type": "tool_addition", "tool": {"type": "tool_reference", "name": n}}
                                              for n in (m.tool_additions or ())]}
    if m.role == "assistant":
        return {"role": "assistant", "content": m.blocks if m.blocks else (m.text or "")}
    if m.tool_results:
        return {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r.call_id, "content": r.content, "is_error": r.is_error}
            for r in m.tool_results]}
    return {"role": "user", "content": m.text or ""}
