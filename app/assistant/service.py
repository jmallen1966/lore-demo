"""The conversation interface over HTTP (section 14): send a message, get the structured reply.

The caller's token arrives in the X-Lore-Token header (not Authorization, which the front door's own sign-in
uses) and is forwarded to the MCP server as a bearer token as is; the assistant asserts nothing about who the user
is. One endpoint for now. Streaming and pending actions come later. No business logic lives here.
"""
from __future__ import annotations

from pathlib import Path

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


SYSTEM_PROMPT = Path(__file__).with_name("prompts") / "system.md"


class Assistants:
    """One assistant per caller token: each holds its own MCP connection carrying that token."""

    def __init__(self) -> None:
        self.provider = build_provider()
        self.store = InMemoryConversationStore()
        self.system = SYSTEM_PROMPT.read_text().strip()
        self._by_token: dict[str, Assistant] = {}

    def for_token(self, token: str) -> Assistant:
        if token not in self._by_token:
            url = config.mcp_url()
            tools = MCPTools(http_connect(url, token or None)) if url else NoTools()
            self._by_token[token] = Assistant(self.provider, self.store, tools, system=self.system,
                                              max_iterations=config.assistant_max_iterations())
        return self._by_token[token]


class SendMessage(BaseModel):
    text: str


app = FastAPI(title="Lore assistant")
assistants = Assistants()




@app.get("/health")
def health() -> dict:
    return {"ok": True, "provider": assistants.provider.model}


@app.post("/conversations/{conversation_id}/messages")
def send(conversation_id: str, body: SendMessage, x_lore_token: str = Header(default="")) -> dict:
    return assistants.for_token(x_lore_token.strip()).run(conversation_id, body.text).to_dict()
