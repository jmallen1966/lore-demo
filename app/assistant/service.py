"""The conversation interface over HTTP (section 14): send a message, get the structured reply.

The caller's bearer token is forwarded to the MCP server as is; the assistant asserts nothing about who the user
is. One endpoint for now. Streaming and pending actions come later. No business logic lives here.
"""
from __future__ import annotations

from fastapi import FastAPI, Header
from pydantic import BaseModel

from ..shared import config
from .claude import ClaudeProvider
from .conversation import InMemoryConversationStore
from .fake import FakeProvider
from .loop import Assistant, NoTools
from .mcp_tools import MCPTools, http_connect


def build_provider():
    name = config.assistant_provider()
    if name == "fake":
        return FakeProvider()
    if name == "claude":
        return ClaudeProvider()
    raise RuntimeError(f"LORE_ASSISTANT_PROVIDER={name}: no such adapter yet")


class Assistants:
    """One assistant per caller token: each holds its own MCP connection carrying that token."""

    def __init__(self) -> None:
        self.provider = build_provider()
        self.store = InMemoryConversationStore()
        self._by_token: dict[str, Assistant] = {}

    def for_token(self, token: str) -> Assistant:
        if token not in self._by_token:
            url = config.mcp_url()
            tools = MCPTools(http_connect(url, token or None)) if url else NoTools()
            self._by_token[token] = Assistant(self.provider, self.store, tools,
                                              max_iterations=config.assistant_max_iterations())
        return self._by_token[token]


class SendMessage(BaseModel):
    text: str


app = FastAPI(title="Lore assistant")
assistants = Assistants()


def bearer(authorization: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


@app.get("/health")
def health() -> dict:
    return {"ok": True, "provider": assistants.provider.model}


@app.post("/conversations/{conversation_id}/messages")
def send(conversation_id: str, body: SendMessage, authorization: str | None = Header(default=None)) -> dict:
    return assistants.for_token(bearer(authorization)).run(conversation_id, body.text).to_dict()
