"""The replay-load assistant (owner's ask of 2026-12-18): the chat's voice while the load of one approved replay
is on the canvas. It walks the draft's lines with the expert, one per turn, and proposes what each becomes on the
graph; the person accepts or skips a line on the canvas or asks for a change here, and nothing lands on the graph
until they approve the load. It is the assistant's own tool loop with its own prompt and six tools in hand: the
draft and the replay, the proposal, and the graph's search, entity and schema reads. One conversation per person
and incident; the tools are the person's own MCP connection, so every call is authorised and audited as theirs.
"""
from __future__ import annotations

import dataclasses
import re
import threading
from pathlib import Path

from .conversation import InMemoryConversationStore
from .loop import Assistant
from .provider import ModelProvider, ToolCall, ToolDef, ToolResult

PROMPT = Path(__file__).with_name("prompts") / "load.md"
LOAD_TOOLS = ("incident_get_load", "incident_get_replay", "incident_propose_load_part",
              "incident_propose_trigger", "incident_propose_signal", "incident_propose_action", "incident_propose_result",
              "incident_propose_lesson", "incident_propose_reference",
              "explore_search_entities", "explore_get_entity", "explore_get_schema")
NUMBER = re.compile(r"INC\d{7}")


def prompt_text() -> str:
    return PROMPT.read_text().strip()


class Only:
    """A tool runner over the person's own, with the load talk's tools alone, every one in the model's hands from
    the first call: a talk about one draft has no deferred groups to search for."""

    def __init__(self, inner, names: tuple[str, ...] = LOAD_TOOLS):
        self.inner = inner
        self.names = frozenset(names)

    def tools(self) -> list[ToolDef]:
        return [dataclasses.replace(t, loading="core") for t in self.inner.tools() if t.name in self.names]

    def run(self, call: ToolCall) -> ToolResult:
        if call.name not in self.names:
            return ToolResult(call_id=call.id, content=f"No tool named {call.name} is available here.", is_error=True)
        return self.inner.run(call)

    def who(self) -> str:
        return self.inner.who()


class LoadTalks:
    """The conversations about loads, one per person and incident, each an assistant of its own over the person's
    tools, with the load prompt and the incident's number as its system text."""

    def __init__(self, provider: ModelProvider, *, system: str | None = None, max_iterations: int = 8):
        self.provider = provider
        self.store = InMemoryConversationStore()
        self._system = system
        self.max_iterations = max_iterations
        self._talks: dict[tuple[str, str], Assistant] = {}
        self._lock = threading.Lock()

    def system(self, number: str) -> str:
        text = self._system if self._system is not None else prompt_text()
        return f"{text}\n\nThe load on the canvas is of incident {number}."

    def talk(self, tools, number: str, *, owner: str) -> tuple[Assistant, str]:
        """The person's assistant for this incident's load, made on first use over their tools as they are now, and
        the conversation id its history is kept under."""
        if not NUMBER.fullmatch(number):
            raise ValueError(f"{number} is not an incident number")
        with self._lock:
            talk = self._talks.get((owner, number))
            if talk is None:
                talk = Assistant(self.provider, self.store, Only(tools), system=self.system(number), max_iterations=self.max_iterations)
                self._talks[(owner, number)] = talk
            else:
                talk.tools = Only(tools)         # the person's newest connection
        return talk, f"load:{owner}:{number}"
