"""The tool runner for an evaluation: the registry's tools as the MCP server would list them for the role, each
call run through the dispatcher in this process, and every call recorded with its arguments for the grader. The
MCP transport is the one layer an evaluation does not exercise."""
from __future__ import annotations

import json
from typing import Any

from ..assistant.provider import ToolCall, ToolDef, ToolResult
from ..core.dispatcher import Dispatcher
from ..core.registry import GROUPS, Registry
from ..shared.context import RequestContext
from ..shared.errors import LoreError


def tool_defs(registry: Registry, roles: tuple[str, ...]) -> list[ToolDef]:
    """The static tool list a model acting for these roles sees, built from the same registry fields as the server's."""
    order = list(GROUPS)
    return [ToolDef(op.name, op.description, op.input_schema(), kind=op.kind, display_hint=op.display_hint,
                    loading=op.loading, group=op.group, group_about=GROUPS.get(op.group, ""),
                    group_order=order.index(op.group), version=op.version, leads_to=op.leads_to)
            for op in registry.for_model(roles)]


class DispatcherTools:
    def __init__(self, dispatcher: Dispatcher, registry: Registry, ctx: RequestContext):
        self.dispatcher = dispatcher
        self.registry = registry
        self.ctx = ctx
        self.calls: list[dict[str, Any]] = []       # name, arguments, error: the trace the grader reads

    def tools(self) -> list[ToolDef]:
        return tool_defs(self.registry, self.ctx.roles)

    def run(self, call: ToolCall) -> ToolResult:
        try:
            out = self.dispatcher.run(self.ctx, call.name, dict(call.arguments))
        except LoreError as e:
            self.calls.append({"tool": call.name, "arguments": dict(call.arguments), "error": e.code})
            return ToolResult(call.id, f"{e.code}: {e}", is_error=True)
        self.calls.append({"tool": call.name, "arguments": dict(call.arguments), "error": ""})
        return ToolResult(call.id, json.dumps(out))

    def who(self) -> str:
        return self.ctx.user_id
