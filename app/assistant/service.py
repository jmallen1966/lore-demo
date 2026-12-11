"""The conversation interface over HTTP (section 14): send a message, get the structured reply.

The caller's token arrives in the X-Lore-Token header (not Authorization, which the front door's own sign-in
uses) and is forwarded to the MCP server as a bearer token as is; the assistant asserts nothing about who the user
is. Sending a message answers with a stream of server-sent events: one per tool step as it starts and ends, then
the reply; so the panel can show what is happening while the run goes on. No business logic lives here.
"""
from __future__ import annotations

import json
import logging
import queue
import threading
from pathlib import Path
from typing import Iterator

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..shared import config
from .claude import ClaudeProvider

from .conversation import InMemoryConversationStore
from .fake import FakeProvider
from .loop import Assistant, NoTools
from .mcp_tools import MCPTools, http_connect
from .replays import ApiCore, Jobs, ReplayStarter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")   # names, sizes and timings only


def build_provider():
    name = config.assistant_provider()
    if name == "fake":
        return FakeProvider()
    if name == "claude":
        return ClaudeProvider()
    raise RuntimeError(f"LORE_ASSISTANT_PROVIDER={name}: no such adapter yet")


def build_replay_provider():
    """The replay job's model: its own settings, since one call writes a whole replay."""
    if config.assistant_provider() == "fake":
        return FakeProvider()
    return ClaudeProvider(model=config.replay_model(), max_tokens=config.replay_max_tokens(), effort=config.replay_effort(),
                          cache=False)   # one call per incident, nothing a later call reuses


SYSTEM_PROMPT = Path(__file__).with_name("prompts") / "system.md"


class Assistants:
    """One assistant per caller token: each holds its own MCP connection carrying that token."""

    def __init__(self) -> None:
        self.provider = build_provider()
        self.store = InMemoryConversationStore()
        self.system = SYSTEM_PROMPT.read_text().strip()
        self._by_token: dict[str, Assistant] = {}
        self.jobs = Jobs(build_replay_provider())

    def for_token(self, token: str) -> Assistant:
        if token not in self._by_token:
            url = config.mcp_url()
            tools = MCPTools(http_connect(url, token or None)) if url else NoTools()
            tools = ReplayStarter(tools, self.jobs, ApiCore(config.api_url(), token))
            self._by_token[token] = Assistant(self.provider, self.store, tools, system=self.system,
                                              max_iterations=config.assistant_max_iterations())
        return self._by_token[token]


class SendMessage(BaseModel):
    text: str


class StartReplays(BaseModel):
    number: str = ""
    all: bool = False       # every incident ticket in the lake without a replay; with rerun, every one
    rerun: bool = False


app = FastAPI(title="Lore assistant")
assistants = Assistants()


@app.post("/replays")
def start_replays(body: StartReplays, x_lore_token: str = Header(default="")) -> dict:
    """The panel's way to start replays, on the same path as the assistant's tool: the core records and authorises
    the request through incident_run_replay as the caller, then the job runs here for the incidents it named."""
    core = ApiCore(config.api_url(), x_lore_token.strip())
    try:
        asked = core.run("incident_run_replay", {"number": body.number, "all": body.all, "rerun": body.rerun})
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return assistants.jobs.start(core, asked["numbers"])


@app.get("/replays/{job_id}")
def replay_job(job_id: str) -> dict:
    state = assistants.jobs.status(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="no such job")
    return state




@app.get("/health")
def health() -> dict:
    return {"ok": True, "provider": assistants.provider.model}


@app.get("/sign-in")
def sign_in() -> dict:
    """How the page signs people in: the development picker, or Microsoft Entra ID with this tenant and app. Public
    by design; the two ids are what the sign-in page itself shows."""
    if config.identity() == "entra":
        return {"mode": "entra", **config.entra()}
    return {"mode": "stub"}


def _events(assistant: Assistant, conversation_id: str, text: str) -> Iterator[str]:
    """The run's events as they happen, the reply last. The loop runs in a thread; this generator drains its
    queue so each event reaches the client at once."""
    q: queue.Queue = queue.Queue()
    done = object()

    def work() -> None:
        try:
            reply = assistant.run(conversation_id, text, on_event=q.put)
            q.put({"event": "reply", **reply.to_dict()})
        except Exception as e:            # the panel shows the failure; the detail stays in the log
            q.put({"event": "error", "message": f"the assistant failed: {type(e).__name__}"})
        finally:
            q.put(done)

    threading.Thread(target=work, daemon=True).start()
    while (item := q.get()) is not done:
        yield f"data: {json.dumps(item)}\n\n"


@app.post("/conversations/{conversation_id}/messages")
def send(conversation_id: str, body: SendMessage, x_lore_token: str = Header(default="")) -> StreamingResponse:
    assistant = assistants.for_token(x_lore_token.strip())
    return StreamingResponse(_events(assistant, conversation_id, body.text), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
