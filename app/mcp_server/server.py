"""The MCP server, generated from the registry: one endpoint, one static tool list per role, every call through
the dispatcher. No business logic here."""
from __future__ import annotations

import asyncio
import json

from mcp.server.lowlevel import Server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from ..shared.errors import LoreError
from ..core.registry import GROUPS
from ..wiring import dispatcher, registry
from .identity import context_from


async def on_list_tools(ctx, params) -> ListToolsResult:
    who = context_from(ctx)
    order = list(GROUPS)
    tools = [Tool(name=op.name, description=op.description, input_schema=op.input_schema(),
                  meta={"kind": op.kind, "display_hint": op.display_hint, "loading": op.loading, "group": op.group,
                        "version": op.version, "leads_to": list(op.leads_to),
                        "group_about": GROUPS.get(op.group, ""), "group_order": order.index(op.group)})
             for op in registry.for_model(who.roles)]
    # who the token resolved to, so the assistant can file the conversation under that person and nobody else
    return ListToolsResult(tools=tools, meta={"user_id": who.user_id})


async def on_call_tool(ctx, params) -> CallToolResult:
    who = context_from(ctx)
    try:
        out = await asyncio.to_thread(dispatcher.run, who, params.name, dict(params.arguments or {}))
    except LoreError as e:
        return CallToolResult(content=[TextContent(type="text", text=f"{e.code}: {e}")], is_error=True)
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(out))])


server = Server(
    "Lore",
    instructions="Lore holds an organisation's enterprise context as a graph. Use its tools to explore it.",
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
)
