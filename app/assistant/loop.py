"""The conversation loop (section 14): call the model, run its tool calls, repeat, up to an iteration cap.

What is true of a tool result at the moment the model reads it, and nowhere else, is said in a note in front of it:
that the person is looking at it on the canvas, that a pending action waits on them. The loop writes the notes
because it knows the door (architecture, "What goes where"); a channel without a canvas is built with canvas=False
and the model, seeing no note, answers with the facts."""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, Callable, Protocol

from .conversation import ConversationStore
from .provider import Message, ModelProvider, ToolCall, ToolDef, ToolResult
from .reply import Reply

log = logging.getLogger("lore.assistant")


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
                 system: str | None = None, max_iterations: int = 8, canvas: bool = True):
        self.provider = provider
        self.store = store
        self.tools = tools or NoTools()
        self.system = system
        self.max_iterations = max_iterations
        self.canvas = canvas

    def run(self, conversation_id: str, text: str, on_event: Callable[[dict[str, Any]], None] | None = None
            ) -> Reply:
        """on_event, when given, hears each step as it happens: {"event": "step", "tool", "status": "started"} and
        then {"event": "step", "tool", "status": "done", "ms", "error"}. Names and timings only, never arguments."""
        emit = on_event or (lambda e: None)
        history = self.store.load(conversation_id)
        user = Message(role="user", text=text)
        self.store.append(conversation_id, user)
        history.append(user)
        trace: list[dict] = []
        views: list[dict] = []
        actions: list[dict] = []
        usage: dict[str, int] = {"calls": 0, "input": 0, "output": 0, "cache_read": 0, "cache_written": 0, "cleared": 0}

        def done(text: str) -> Reply:
            log.info("turn conversation=%s calls=%d input=%d output=%d cache_read=%d cache_written=%d cleared=%d steps=%d",
                     conversation_id, usage["calls"], usage["input"], usage["output"], usage["cache_read"],
                     usage["cache_written"], usage["cleared"], sum(1 for t in trace if "tool" in t))
            return Reply(text=text, views=views, actions=actions, trace=trace, usage=dict(usage))

        for _ in range(self.max_iterations):
            tools = self.tools.tools()
            reply = self.provider.complete(history, tools, system=with_tool_map(self.system, tools))
            _count(usage, reply.usage)
            msg = reply.as_message()
            self.store.append(conversation_id, msg)
            history.append(msg)
            if reply.stop_reason == "max_tokens":
                trace.append({"event": "max_tokens"})      # the reply was cut off; the panel shows what there is
            if reply.stop_reason != "tool_use" or not reply.tool_calls:
                return done(reply.text or ("My reply was cut off before it finished." if reply.stop_reason
                                           == "max_tokens" else ""))
            results = []
            by_name = {t.name: t for t in tools}
            for call in reply.tool_calls:
                key = uuid.uuid4().hex   # generated here, never by the model (section 9)
                emit({"event": "step", "tool": call.name, "status": "started"})
                t0 = time.perf_counter()
                result = self.tools.run(call, idempotency_key=key)
                step = {"tool": call.name, "ms": round((time.perf_counter() - t0) * 1000), "error": result.is_error}
                trace.append(step)
                emit({"event": "step", "status": "done", **step})
                tool = by_name.get(call.name)
                if tool and not result.is_error:
                    action = action_for(result.content)
                    if action:
                        actions.append(action)
                    view = view_for(tool, call.arguments, result.content, by_name)
                    if view:
                        views.append(view)
                    note = result_note(bool(view), bool(action), canvas=self.canvas)
                    if note:
                        result = ToolResult(result.call_id, note + "\n\n" + result.content, is_error=False)
                results.append(result)
            follow = Message(role="user", tool_results=results)
            self.store.append(conversation_id, follow)
            history.append(follow)
        trace.append({"event": "iteration_cap", "cap": self.max_iterations})
        # the cap: one last call with no tools, so the user hears where things got to rather than nothing
        history.append(Message(role="user", text="Stop here. In one or two sentences, say what you did and what "
                                                 "is left; the user will tell you whether to go on."))
        reply = self.provider.complete(history, [], system=with_tool_map(self.system, tools))
        _count(usage, reply.usage)
        self.store.append(conversation_id, reply.as_message())
        return done(reply.text)


def tool_map(tools: list[ToolDef]) -> str:
    """One line per group the caller's model has a tool in, in the registry's order, so the model knows which
    deferred groups exist and searches for them (architecture, "What goes where"). Blank when the tools carry no
    groups, as a bare runner's do."""
    groups: dict[str, tuple[int, str]] = {}
    for t in tools:
        if t.group and t.group not in groups:
            groups[t.group] = (t.group_order, t.group_about)
    if not groups:
        return ""
    lines = [f"{g}: {about[0].lower() + about[1:]}" if about else g
             for g, (_, about) in sorted(groups.items(), key=lambda kv: kv[1][0])]
    return ("Your tools, by group; those not in your list are found by tool search. " + "; ".join(lines) + ".")


def with_tool_map(system: str | None, tools: list[ToolDef]) -> str | None:
    m = tool_map(tools)
    return (system + "\n\n" + m) if (system and m) else (system or m or None)


def _count(total: dict[str, int], usage: dict[str, int]) -> None:
    total["calls"] += 1
    for key in ("input", "output", "cache_read", "cache_written", "cleared"):
        total[key] += int(usage.get(key, 0))


CANVAS_NOTE = "The user is looking at this result on the canvas beside the chat. Do not repeat it; say what it shows."
PENDING_NOTE = ("This action is pending: nothing has changed yet. The person decides it{where}; "
                "do not ask them to confirm in words and do not call the tool again for the same thing.")


def result_note(shown: bool, pending: bool, *, canvas: bool) -> str:
    """The line in front of a tool result saying what is true of it now: shown on the canvas, waiting on a person.
    With no canvas (a channel), nothing is said to be shown and the decision is said to be the person's, nowhere."""
    parts = []
    if shown and canvas:
        parts.append(CANVAS_NOTE)
    if pending:
        parts.append(PENDING_NOTE.format(where=" on the canvas" if canvas else ""))
    return " ".join(parts)


def action_for(content: str) -> dict | None:
    """A pending action a confirm-tier tool returned: its id, for display, and what it would do. The panel shows
    the decision; the id commits nothing by itself, since nothing a model can call accepts it."""
    try:
        out = json.loads(content)
    except ValueError:
        return None
    if not isinstance(out, dict) or not out.get("pending_action"):
        return None
    return {"id": str(out["pending_action"]), "operation": str(out.get("operation", "")), "title": str(out.get("title", "")),
            "preview": out.get("preview") if isinstance(out.get("preview"), dict) else {}, "expires_at": str(out.get("expires_at", ""))}


def view_for(tool: ToolDef, arguments: dict, content: str, by_name: dict[str, ToolDef]) -> dict | None:
    """A reference the UI resolves itself, as the signed-in user: the read that was just made, or for a write
    <group>_<verb>_<thing>, the read <group>_get_<thing>, else the group's read with the write's display hint, when
    the write's result carries its arguments. Never the data itself."""
    if tool.kind == "read":
        return {"kind": tool.display_hint or tool.name, "operation": tool.name, "arguments": arguments}
    group, _, rest = tool.name.partition("_")
    _, _, thing = rest.partition("_")
    read = by_name.get(f"{group}_get_{thing}")
    if read is None and tool.display_hint:
        read = next((t for t in by_name.values() if t.kind == "read" and t.display_hint == tool.display_hint
                     and t.name.startswith(group + "_")), None)
    if read is None:
        return None
    try:
        out = json.loads(content)
    except ValueError:
        return None
    wanted = list((read.input_schema or {}).get("properties", {}))
    if not isinstance(out, dict) or any(k not in out for k in (read.input_schema or {}).get("required", [])):
        return None
    return {"kind": read.display_hint or read.name, "operation": read.name,
            "arguments": {k: out[k] for k in wanted if k in out}}
