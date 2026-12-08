"""The request context (architecture.md, section 5.2): carried through every layer on every call.

Built only by an entry point from a verified token. Never from model output, tool arguments or request fields.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    user_id: str
    roles: tuple[str, ...]
    client_id: str
    scope: str = "all"          # which part of the graph; "all" until partitioning exists
    channel: str = ""           # web, mcp, slack, ...
    calling_agent: str = ""     # recorded from the agent's own credential
    trace_id: str = ""
