"""The ToolRunner over MCP: the assistant lists and calls tools on the MCP server the way any outside agent would.

The MCP client is async; the loop is not. One thread owns the connection and services calls from a queue, so the
transport's context is entered and left by the same task. If the server forgets the session (it restarted), the
thread reconnects and the call is retried once.
"""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Future
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .provider import ToolCall, ToolDef, ToolResult


class Session(Protocol):
    async def list_tools(self) -> Any: ...
    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any: ...


Connect = Callable[[], AbstractAsyncContextManager[Session]]


def _session_lost(e: Exception) -> bool:
    return "session" in str(e).lower() and "not found" in str(e).lower()


def http_connect(url: str, token: str | None = None) -> Connect:
    """A connection to an MCP server over Streamable HTTP, carrying the user's token as a bearer header."""

    @asynccontextmanager
    async def connect() -> AsyncIterator[Session]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx2.AsyncClient(headers=headers, timeout=60) as http:
            async with streamable_http_client(url, http_client=http) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

    return connect



class MCPTools:
    def __init__(self, connect: Connect, *, timeout: float = 60):
        self._connect = connect
        self._timeout = timeout
        self._who = ""
        self._queue: asyncio.Queue | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        ready: Future = Future()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._main(ready)), daemon=True)
        self._thread.start()
        ready.result(timeout=timeout)

    async def _main(self, ready: Future) -> None:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        pending: tuple | None = None
        while True:
            try:
                async with self._connect() as session:
                    if not ready.done():
                        ready.set_result(None)
                    while True:
                        job, fut = pending or await self._queue.get()
                        pending = None
                        if job is None:
                            return
                        try:
                            fut.set_result(await job(session))
                        except Exception as e:
                            if _session_lost(e) and not getattr(fut, "retried", False):
                                fut.retried = True
                                pending = (job, fut)
                                break          # leave the dead session; reconnect and retry this job
                            fut.set_exception(e)
            except Exception as e:
                if not ready.done():
                    ready.set_exception(e)
                    return
                if pending:
                    pending[1].set_exception(e)
                    pending = None

    def _call(self, job: Callable[[Session], Any]) -> Any:
        assert self._loop and self._queue
        fut: Future = Future()
        self._loop.call_soon_threadsafe(self._queue.put_nowait, (job, fut))
        return fut.result(timeout=self._timeout)

    def tools(self) -> list[ToolDef]:
        result = self._call(lambda s: s.list_tools())
        self._who = str((result.meta or {}).get("user_id") or "")
        return [ToolDef(t.name, t.description or "", t.input_schema, kind=(t.meta or {}).get("kind", "read"),
                        display_hint=(t.meta or {}).get("display_hint", ""),
                        loading=(t.meta or {}).get("loading", "core"),
                        group=(t.meta or {}).get("group", ""), group_about=(t.meta or {}).get("group_about", ""),
                        group_order=int((t.meta or {}).get("group_order", 0)),
                        version=int((t.meta or {}).get("version", 1)),
                        leads_to=tuple((t.meta or {}).get("leads_to") or ())) for t in result.tools]

    def run(self, call: ToolCall) -> ToolResult:
        try:
            result = self._call(lambda s: s.call_tool(call.name, call.arguments))
        except Exception as e:
            return ToolResult(call.id, f"{call.name} failed: {type(e).__name__}", is_error=True)
        text = "\n".join(c.text for c in result.content if getattr(c, "type", None) == "text")
        return ToolResult(call.id, text, is_error=bool(result.is_error))

    def who(self) -> str:
        """Who the server says the token belongs to, learned when the tools were last listed; empty until then or
        when the token resolved to nobody."""
        return self._who

    def close(self) -> None:
        if self._loop and self._queue:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, (None, None))
        self._thread.join(timeout=self._timeout)
