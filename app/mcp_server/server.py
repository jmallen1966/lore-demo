from __future__ import annotations

from mcp.server.mcpserver import MCPServer

server = MCPServer(
    "Lore",
    instructions="Lore holds an organisation's enterprise context as a graph. Use its tools to explore it.",
)


@server.tool(name="explore_get_status")
def explore_get_status() -> dict:
    """Returns whether Lore is reachable and what it holds. Use when the user asks whether Lore is connected, what
    data is available, or what you can do; not for questions about a particular entity."""
    return {"connected": True, "graph": "no graph attached yet", "tools": 1}
