"""The conversation interface over HTTP (section 14): send a message, get the structured reply.

One endpoint for now. Streaming and pending actions come later. No business logic lives here.
"""
from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from ..shared import config
from .claude import ClaudeProvider
from .conversation import InMemoryConversationStore
from .fake import FakeProvider
from .loop import Assistant, NoTools
from .mcp_tools import MCPTools, http_connect


def build_assistant() -> Assistant:
    name = config.assistant_provider()
    if name == "fake":
        provider = FakeProvider()
    elif name == "claude":
        provider = ClaudeProvider()
    else:
        raise RuntimeError(f"LORE_ASSISTANT_PROVIDER={name}: no such adapter yet")
    url = config.mcp_url()
    tools = MCPTools(http_connect(url)) if url else NoTools()   # the user's token joins the header with identity
    return Assistant(provider, InMemoryConversationStore(), tools,
                     max_iterations=config.assistant_max_iterations())


class SendMessage(BaseModel):
    text: str


app = FastAPI(title="Lore assistant")
assistant = build_assistant()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "provider": assistant.provider.model}


@app.post("/conversations/{conversation_id}/messages")
def send(conversation_id: str, body: SendMessage) -> dict:
    return assistant.run(conversation_id, body.text).to_dict()
