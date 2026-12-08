"""The MCP server, generated from the registry: one endpoint, one static tool list per role, every call through
the dispatcher. No business logic here."""
from __future__ import annotations

import asyncio
import json

from mcp.server.lowlevel import Server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from ..shared.errors import LoreError
from ..wiring import dispatcher, registry
from .identity import current_context


async def on_list_tools(ctx, params) -> ListToolsResult:
    who = current_context()
    tools = [Tool(name=op.name, description=op.description, input_schema=op.input_schema())
             for op in registry.for_roles(who.roles)]
    return ListToolsResult(tools=tools)


async def on_call_tool(ctx, params) -> CallToolResult:
    who = current_context()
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
