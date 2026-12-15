"""The ModelProvider port (docs/architecture.md, section 7, "assistant side"): messages and tool definitions in;
text and tool calls out, with a stop reason.

The assistant owns this port because app.assistant may not import app.core. Every adapter and the fake pass the
same conformance suite. Provider-specific content (for example reasoning state a provider requires back with its
tool calls) travels in `blocks`, opaque to the loop and handed back exactly as received.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

Role = Literal["user", "assistant", "system"]
StopReason = Literal["end_turn", "tool_use", "max_tokens"]


@dataclass(frozen=True)
class ToolDef:
    """One tool as the model sees it. `input_schema` is a flat JSON schema (tool contract, section 11).
    `kind` and `display_hint` come from the registry through the tool's metadata; the loop uses them to hand the
    UI a view reference for each read. `loading` says whether the tool is always in the model's list (core) or
    found by the provider's tool search when the conversation needs it (deferred); the list itself is static."""
    name: str
    description: str
    input_schema: dict[str, Any]
    kind: str = "read"
    display_hint: str = ""
    loading: str = "core"
    group: str = ""             # the registry's group label, and its one line on what a person does with it: the
    group_about: str = ""       # loop builds the map of groups the model may use from these (section 14)
    group_order: int = 0        # the groups' order in the registry
    version: int = 1            # the tool definition's version, from the registry
    leads_to: tuple[str, ...] = ()   # the tools a result of this one leads to next (registry; section 16)


@dataclass(frozen=True)
class ToolCall:
    """The model asking for one tool to run. `id` is the provider's; the loop quotes it in the result."""
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """What a tool returned, going back to the model. `content` is untrusted text (section 14)."""
    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class Message:
    """One turn of the conversation, provider-neutral.

    A user message carries `text`, or `tool_results` after tool calls. An assistant message carries the model's
    `blocks` as the provider returned them, plus `text` for display; adapters send `blocks` back unchanged. A
    system message carries `tool_additions`: the names of declared tools whose definitions the model is to have
    in hand from here on, put there by reference after a result that leads to them (section 16); an adapter
    whose provider has no such mechanism sends the message as nothing.
    """
    role: Role
    text: str | None = None
    blocks: list[dict[str, Any]] | None = None
    tool_results: list[ToolResult] | None = None
    tool_additions: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ModelReply:
    """One model response. `usage` holds token counts only; never content (telemetry rule, section 6)."""
    text: str
    tool_calls: list[ToolCall]
    stop_reason: StopReason
    blocks: list[dict[str, Any]]
    usage: dict[str, int] = field(default_factory=dict)
    searches: list[dict[str, Any]] = field(default_factory=list)
    """The provider's own tool searches in this reply, in order, each {"query": str, "limit": int | None,
    "found": [tool names], "error": str}: how a deferred tool came into the model's hands. The loop records counts
    and names from these (section 16); the query text itself is for the evaluation, whose data is synthetic."""

    def as_message(self) -> Message:
        """The reply as the assistant turn to append to the conversation."""
        return Message(role="assistant", text=self.text, blocks=self.blocks)


OnText = Callable[[str], None]
"""Called with each piece of text as it streams; the pieces concatenate to `ModelReply.text`."""


class ModelProvider(Protocol):
    """One call to the model. `model` names what was called, for traces; it is a setting, never code."""

    model: str

    def complete(self, messages: list[Message], tools: list[ToolDef], *, system: str | None = None,
                 on_text: OnText | None = None) -> ModelReply: ...
