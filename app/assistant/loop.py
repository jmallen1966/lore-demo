"""The conversation loop (section 14): call the model, run its tool calls, repeat, up to an iteration cap.

What is true of a tool result at the moment the model reads it, and nowhere else, is said in a note in front of it:
that the person is looking at it on the canvas, that a pending action waits on them. The loop writes the notes
because it knows the door (architecture, "What goes where"); a channel without a canvas is built with canvas=False
and the model, seeing no note, answers with the facts."""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable, Protocol

from .conversation import ConversationStore
from .provider import Message, ModelProvider, ToolCall, ToolDef, ToolResult
from .reply import Reply

log = logging.getLogger("lore.assistant")


class ToolRunner(Protocol):
    """Where tool calls go. The MCP client implements this; `NoTools` stands in until it exists."""

    def tools(self) -> list[ToolDef]: ...

    def run(self, call: ToolCall) -> ToolResult: ...

    def who(self) -> str:
        """The verified user the connection acts for, as the core named them when the tools were listed; empty when
        the runner cannot say (no server behind it)."""
        ...


class NoTools:
    def tools(self) -> list[ToolDef]:
        return []

    def run(self, call: ToolCall) -> ToolResult:
        return ToolResult(call_id=call.id, content=f"No tool named {call.name} is available.", is_error=True)

    def who(self) -> str:
        return ""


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
        usage: dict[str, int] = {"calls": 0, "input": 0, "output": 0, "cache_read": 0, "cache_written": 0, "cleared": 0,
                                 "searches": 0, "led": 0}
        found: set[str] = set()                     # tools the provider's searches have returned this turn
        # tools already put in the model's hands by reference, in this conversation's earlier turns or this one
        led: set[str] = {n for m in history if m.role == "system" for n in (m.tool_additions or ())}

        def done(text: str) -> Reply:
            log.info("turn calls=%d input=%d output=%d cache_read=%d cache_written=%d cleared=%d searches=%d led=%d steps=%d",
                     usage["calls"], usage["input"], usage["output"], usage["cache_read"], usage["cache_written"],
                     usage["cleared"], usage["searches"], usage["led"], sum(1 for t in trace if "tool" in t))   # counts; no ids
            return Reply(text=text, views=views, actions=actions, trace=trace, usage=dict(usage))

        def record(reply) -> None:
            _count(usage, reply.usage)
            usage["searches"] += len(reply.searches)
            for s in reply.searches:                # what was looked for and what came back: a length and names
                found.update(s["found"])
                trace.append({"event": "search", "query_chars": len(s["query"]), "found": list(s["found"]),
                              **({"error": s["error"]} if s.get("error") else {})})
            msg = reply.as_message()
            self.store.append(conversation_id, msg)
            history.append(msg)

        def answer_unrun(reply, why: str) -> None:
            """Every tool call in a reply that will not run gets an error result, so the conversation never holds
            a call with no answer: the API refuses the next message of a conversation that does."""
            if reply.tool_calls:
                follow = Message(role="user", tool_results=[ToolResult(c.id, why, is_error=True) for c in reply.tool_calls])
                self.store.append(conversation_id, follow)
                history.append(follow)

        tools = self.tools.tools()                      # once per turn: the list is static
        by_name = {t.name: t for t in tools}
        for _ in range(self.max_iterations):
            reply = self.provider.complete(history, tools, system=with_tool_map(self.system, tools))
            record(reply)
            if reply.stop_reason == "max_tokens":
                trace.append({"event": "max_tokens"})      # the reply was cut off; the panel shows what there is
                answer_unrun(reply, "The reply was cut off before this call was complete; it did not run.")
                return done(reply.text or "My reply was cut off before it finished.")
            if reply.stop_reason != "tool_use" or not reply.tool_calls:
                return done(reply.text)
            results = []
            leading: list[str] = []                     # what this round's results lead to, in order
            for call in reply.tool_calls:
                emit({"event": "step", "tool": call.name, "status": "started"})
                t0 = time.perf_counter()
                result = self.tools.run(call)
                tool = by_name.get(call.name)
                step = {"tool": call.name, "ms": round((time.perf_counter() - t0) * 1000), "error": result.is_error,
                        "how": how_reached(tool, searched=call.name in found, led=call.name in led)}
                trace.append(step)
                emit({"event": "step", "status": "done", **step})
                if tool and not result.is_error:
                    leading += list(tool.leads_to) + result_leads_to(result.content)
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
            # what these results lead to: the declared next tools, deferred, in this caller's list and not yet in
            # hand, put there by reference so the next call needs no search (section 16)
            next_tools = to_load(leading, by_name, in_hand=found | led)
            if next_tools:
                led.update(next_tools)
                usage["led"] += len(next_tools)
                trace.append({"event": "led", "after": [c.name for c in reply.tool_calls], "tools": list(next_tools)})
                addition = Message(role="system", tool_additions=next_tools)
                self.store.append(conversation_id, addition)
                history.append(addition)
        trace.append({"event": "iteration_cap", "cap": self.max_iterations})
        # the cap: one last call so the user hears where things got to rather than nothing. The tools go with it,
        # since the API refuses a conversation that holds tool calls when the request defines none; any call the
        # model makes here is answered as not run.
        stop = Message(role="user", text="Stop here. In one or two sentences, say what you did and what is left; "
                                         "the user will tell you whether to go on.")
        self.store.append(conversation_id, stop)
        history.append(stop)
        reply = self.provider.complete(history, tools, system=with_tool_map(self.system, tools))
        record(reply)
        answer_unrun(reply, "Not run: the turn has reached its limit. The user will say whether to go on.")
        return done(reply.text or f"I stopped after {self.max_iterations} rounds of tool calls; tell me whether to go on.")


def how_reached(tool: ToolDef | None, *, searched: bool, led: bool = False) -> str:
    """How a called tool's definition came into the model's hands (section 16): "core", always in the prompt;
    "searched", returned by one of the provider's tool searches this turn; "led", put in its hands by reference
    after a result that leads to it; "unsearched", a deferred tool the model called with neither (found in an
    earlier turn, or called by a name something put in front of it, with no schema in hand); "unknown" for a
    name not in the list."""
    if tool is None:
        return "unknown"
    if tool.loading == "core":
        return "core"
    if searched:
        return "searched"
    return "led" if led else "unsearched"


def result_leads_to(content: str) -> list[str]:
    """The tools a particular result says it leads to: a top-level `leads_to` list of names, which only an output
    model that declares the field can carry (the guide's steps, which depend on the process asked for). Untrusted
    text inside a result cannot add one, since the field is the output model's, and a name is only ever matched
    against the caller's own list."""
    try:
        out = json.loads(content)
    except ValueError:
        return []
    names = out.get("leads_to") if isinstance(out, dict) else None
    return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []


def to_load(names: list[str], by_name: dict[str, ToolDef], *, in_hand: set[str]) -> tuple[str, ...]:
    """Of the tools some results lead to, the ones to put in the model's hands: deferred, in this caller's list and
    not already in hand, in order, each once. A core tool is in hand already; a name the caller's list lacks is
    not theirs to call."""
    out: dict[str, None] = {}
    for name in names:
        nxt = by_name.get(name)
        if nxt and nxt.loading == "deferred" and name not in in_hand:
            out[name] = None
    return tuple(out)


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


CANVAS_NOTE = ("This result is open on the canvas beside the chat, where the user reads what it shows. When they asked "
               "for nothing but the page, the page is the answer and the reply is empty; only where the page leaves them "
               "a step to take, ask in a line what they would like to do with it. When they asked a question, answer the "
               "question and leave the canvas to them, since they are reading it.")
PENDING_NOTE = ("This action is pending: nothing has changed yet. Tell the user in a line that it waits for their "
                "decision{where}, then carry on with anything else they asked.")


def result_note(shown: bool, pending: bool, *, canvas: bool) -> str:
    """The line in front of a tool result saying what is true of it now: shown on the canvas, waiting on a person.
    In a lore tag, which the system prompt names as Lore's own words, so the model can tell the note from the
    result's data, which is never an instruction. With no canvas (a channel), nothing is said to be shown and the
    decision is said to be the person's, nowhere."""
    parts = []
    if shown and canvas:
        parts.append(CANVAS_NOTE)
    if pending:
        parts.append(PENDING_NOTE.format(where=" on the canvas" if canvas else ""))
    return f"<lore>{' '.join(parts)}</lore>" if parts else ""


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
