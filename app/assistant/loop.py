"""The conversation loop (section 14): call the model, run its tool calls, repeat, up to an iteration cap."""
from __future__ import annotations

import time
import uuid
from typing import Protocol

from .conversation import ConversationStore
from .provider import Message, ModelProvider, ToolCall, ToolDef, ToolResult
from .reply import Reply


class ToolRunner(Protocol):
    """Where tool calls go. The MCP client implements this; `NoTools` stands in until it exists."""

    def tools(self) -> list[ToolDef]: ...

    def run(self, call: ToolCall, *, idempotency_key: str) -> ToolResult: ...


class NoTools:
    def tools(self) -> list[ToolDef]:
        return []

    def run(self, call: ToolCall, *, idempotency_key: str) -> ToolResult:
        return ToolResult(call_id=call.id, content=f"No tool named {call.name} is available.", is_error=True)


class Assistant:
    def __init__(self, provider: ModelProvider, store: ConversationStore, tools: ToolRunner | None = None, *,
                 system: str | None = None, max_iterations: int = 8):
        self.provider = provider
        self.store = store
        self.tools = tools or NoTools()
        self.system = system
        self.max_iterations = max_iterations

    def run(self, conversation_id: str, text: str) -> Reply:
        history = self.store.load(conversation_id)
        user = Message(role="user", text=text)
        self.store.append(conversation_id, user)
        history.append(user)
        trace: list[dict] = []
        views: list[dict] = []
        last_text = ""
        for _ in range(self.max_iterations):
            tools = self.tools.tools()
            reply = self.provider.complete(history, tools, system=self.system)
            msg = reply.as_message()
            self.store.append(conversation_id, msg)
            history.append(msg)
            last_text = reply.text
            if reply.stop_reason != "tool_use" or not reply.tool_calls:
                return Reply(text=reply.text, views=views, trace=trace)
            results = []
            by_name = {t.name: t for t in tools}
            for call in reply.tool_calls:
                key = uuid.uuid4().hex   # generated here, never by the model (section 9)
                t0 = time.perf_counter()
                result = self.tools.run(call, idempotency_key=key)
                trace.append({"tool": call.name, "ms": round((time.perf_counter() - t0) * 1000),
                              "error": result.is_error})
                tool = by_name.get(call.name)
                if tool and tool.kind == "read" and not result.is_error:
                    # a reference, not the data: the UI runs the same read itself, as the signed-in user
                    views.append({"kind": tool.display_hint or call.name, "operation": call.name,
                                  "arguments": call.arguments})
                results.append(result)
            follow = Message(role="user", tool_results=results)
            self.store.append(conversation_id, follow)
            history.append(follow)
        trace.append({"event": "iteration_cap", "cap": self.max_iterations})
        return Reply(text=last_text, views=views, trace=trace)
