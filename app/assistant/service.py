"""The conversation interface over HTTP (section 14): send a message, get the structured reply.

The caller's token arrives in the X-Lore-Token header (not Authorization, which the front door's own sign-in
uses) and is forwarded to the MCP server as a bearer token as is; the assistant asserts nothing about who the user
is. The core says, in the tool list's metadata, who the token belongs to, and that name is what a conversation is
filed under: a conversation id names a thread within one person's own conversations, never anyone else's, and a
token the core cannot name is refused. Sending a message answers with a stream of server-sent events: one per tool
step as it starts and ends, then the reply; so the panel can show what is happening while the run goes on. No
business logic lives here.
"""
from __future__ import annotations

import hashlib
import json
import logging
import queue
import threading
from collections import OrderedDict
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
from .judging import JudgeJobs, McpCore
from .loads import LoadTalks
from .mappings import MappingJobs
from .replays import ApiCore, Busy, Jobs, ReplayStarter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")   # names, sizes and timings only
log = logging.getLogger("lore.assistant.service")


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


def build_mapping_provider():
    """The mapping job's model: its own settings, since one call writes a mapping or its additions."""
    if config.assistant_provider() == "fake":
        return FakeProvider()
    return ClaudeProvider(model=config.mapping_model(), max_tokens=config.mapping_max_tokens(), effort=config.mapping_effort(),
                          cache=False)


def build_load_provider():
    """The replay-load assistant's model: a tool loop over one draft, turn by turn with the expert."""
    if config.assistant_provider() == "fake":
        return FakeProvider()
    return ClaudeProvider(model=config.load_model(), max_tokens=config.load_max_tokens(), effort=config.load_effort())


def build_judge_provider():
    """The judging pass's model: its own settings, since one call judges a batch of pairs."""
    if config.assistant_provider() == "fake":
        return FakeProvider()
    return ClaudeProvider(model=config.judge_model(), max_tokens=config.judge_max_tokens(), effort=config.judge_effort(),
                          cache=False)


SYSTEM_PROMPT = Path(__file__).with_name("prompts") / "system.md"


AT_MOST = 100       # assistants kept at once; past that the least recently used one is closed


class Unknown(Exception):
    """The core could not say who the token belongs to."""


class Assistants:
    """One assistant per person: each holds its own MCP connection carrying that person's token. The person is who
    the core names when the tools are listed; the cache is keyed by that name, so a fresh token for the same person
    replaces their connection rather than adding one, and it is bounded."""

    def __init__(self) -> None:
        self.provider = build_provider()
        self.store = InMemoryConversationStore()
        self.system = SYSTEM_PROMPT.read_text().strip()
        self._by_user: OrderedDict[str, tuple[str, Assistant]] = OrderedDict()
        self._user_of: dict[str, str] = {}      # token -> the person the core named for it, while it is held
        self._lock = threading.Lock()
        self.jobs = Jobs(build_replay_provider())
        self.mappings = MappingJobs(build_mapping_provider())
        self.judging = JudgeJobs(build_judge_provider())
        self.loads = LoadTalks(build_load_provider(), max_iterations=config.assistant_max_iterations())

    def for_token(self, token: str) -> tuple[str, Assistant]:
        """The person and their assistant. Raises Unknown when the core names nobody for the token. With no MCP
        server configured there is no core to ask, and a person is the token itself, hashed, never stored raw."""
        url = config.mcp_url()
        if not url:
            return self._cached(hashlib.sha256(token.encode()).hexdigest()[:16], token,
                                lambda user: ReplayStarter(NoTools(), self.jobs, ApiCore(config.api_url(), token), owner=user))
        with self._lock:
            known = self._user_of.get(token)
            held = self._by_user.get(known) if known else None
            if held and held[0] == token:
                self._by_user.move_to_end(known)
                return known, held[1]       # a token already held: no new connection, no new question to the core
        tools = MCPTools(http_connect(url, token or None))
        try:
            tools.tools()
            user = tools.who()
            if not user:
                raise Unknown("the token names nobody")
        except BaseException:
            tools.close()
            raise
        return self._cached(user, token, lambda user: ReplayStarter(tools, self.jobs, ApiCore(config.api_url(), token), owner=user))

    def _cached(self, user: str, token: str, make) -> tuple[str, Assistant]:
        with self._lock:
            held = self._by_user.get(user)
            if held and held[0] == token:
                self._by_user.move_to_end(user)
                return user, held[1]
            if held:
                _close(held[1].tools)       # a new token for the same person: the old connection goes
                self._user_of.pop(held[0], None)
            assistant = Assistant(self.provider, self.store, make(user), system=self.system,
                                  max_iterations=config.assistant_max_iterations())
            self._by_user[user] = (token, assistant)
            self._user_of[token] = user
            while len(self._by_user) > AT_MOST:
                _, (old_token, old) = self._by_user.popitem(last=False)
                self._user_of.pop(old_token, None)
                _close(old.tools)
            return user, assistant


def _close(tools) -> None:
    close = getattr(tools, "close", None)
    if close:
        close()


class SendMessage(BaseModel):
    text: str


class StartReplays(BaseModel):
    number: str = ""
    numbers: list[str] = []  # several named together, as the tickets table's selection sends them
    all: bool = False       # every incident ticket in the lake without a replay; with rerun, every one
    rerun: bool = False


class StartMapping(BaseModel):
    source: str
    dataset: str
    snapshot: str = ""      # the pull to map against; empty means the newest


class StartJudging(BaseModel):
    type: str = ""          # one entity type; blank for every type with match rules
    kind: str = ""          # one kind of finding; blank or duplicates for the pairs; all for every kind in turn


app = FastAPI(title="Lore assistant")
assistants = Assistants()


def _person(token: str) -> str:
    """Who the token belongs to, as the core names them; 401 when it names nobody."""
    try:
        return assistants.for_token(token)[0]
    except Unknown:
        raise HTTPException(status_code=401, detail="sign in first") from None


@app.post("/replays")
def start_replays(body: StartReplays, x_lore_token: str = Header(default="")) -> dict:
    """The panel's way to start replays, on the same path as the assistant's tool: the core records and authorises
    the request through incident_run_replay as the caller, then the job runs here for the incidents it named, one
    job per person at a time."""
    token = x_lore_token.strip()
    owner = _person(token)
    core = ApiCore(config.api_url(), token)
    try:
        asked = core.run("incident_run_replay", {"number": body.number, "numbers": body.numbers, "all": body.all, "rerun": body.rerun})
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    try:
        return assistants.jobs.start(core, asked["numbers"], owner=owner)
    except Busy as e:
        raise HTTPException(status_code=409, detail=str(e)) from None


@app.get("/replays/{job_id}")
def replay_job(job_id: str, x_lore_token: str = Header(default="")) -> dict:
    """A job's progress, to the person who started it."""
    state = assistants.jobs.status(job_id, owner=_person(x_lore_token.strip()))
    if state is None:
        raise HTTPException(status_code=404, detail="no such job")
    return state




@app.post("/mappings")
def start_mapping(body: StartMapping, x_lore_token: str = Header(default="")) -> dict:
    """The panel's way to map a dataset: the tick on the inventory list, Map, or Remap against a pull. The job runs
    here as the signed-in person through the API, so the core authorises every step as theirs, and ends with the
    mapping model's opening words; one job per person at a time."""
    token = x_lore_token.strip()
    owner = _person(token)
    try:
        return assistants.mappings.start(ApiCore(config.api_url(), token), body.model_dump(), owner=owner)
    except Busy as e:
        raise HTTPException(status_code=409, detail=str(e)) from None


@app.get("/mappings/{job_id}")
def mapping_job(job_id: str, x_lore_token: str = Header(default="")) -> dict:
    """A mapping job's progress, to the person who started it."""
    state = assistants.mappings.status(job_id, owner=_person(x_lore_token.strip()))
    if state is None:
        raise HTTPException(status_code=404, detail="no such job")
    return state


@app.post("/judgements")
def start_judging(body: StartJudging, x_lore_token: str = Header(default="")) -> dict:
    """The panel's way to run the judging pass over the pairs nobody has judged: after a load, or Judge them on the
    decisions list or the candidates. The pass runs here over the person's own MCP connection, so the core records
    each proposal as theirs via the assistant, as it does one the chat makes; one pass per person at a time."""
    token = x_lore_token.strip()
    if not config.mcp_url():
        raise HTTPException(status_code=503, detail="no core is configured for the assistant")
    try:
        owner, assistant = assistants.for_token(token)
    except Unknown:
        raise HTTPException(status_code=401, detail="sign in first") from None
    try:
        return assistants.judging.start(McpCore(assistant.tools), body.type, owner=owner, kind=body.kind)
    except Busy as e:
        raise HTTPException(status_code=409, detail=str(e)) from None


@app.get("/judgements/{job_id}")
def judging_job(job_id: str, x_lore_token: str = Header(default="")) -> dict:
    """A judging pass's progress, to the person who started it."""
    state = assistants.judging.status(job_id, owner=_person(x_lore_token.strip()))
    if state is None:
        raise HTTPException(status_code=404, detail="no such job")
    return state


def _talk_events(talk, text: str) -> Iterator[str]:
    """The talk's stages as they happen, the reply last, as the chat route streams them."""
    q: queue.Queue = queue.Queue()
    done = object()

    def work() -> None:
        try:
            result = talk.say(text, progress=lambda stage: q.put({"event": "stage", "stage": stage}))
            q.put({"event": "reply", **result})
        except Busy as e:
            q.put({"event": "error", "message": str(e)})
        except Exception as e:            # the panel shows the failure's name; the detail stays in the log
            log.warning("mapping talk %s/%s failed: %s", talk.source, talk.dataset, type(e).__name__)
            q.put({"event": "error", "message": f"the mapping model failed: {type(e).__name__}"})
        finally:
            q.put(done)

    threading.Thread(target=work, daemon=True).start()
    while (item := q.get()) is not done:
        yield f"data: {json.dumps(item)}\n\n"


@app.post("/mappings/{source}/{dataset}/messages")
def talk_mapping(source: str, dataset: str, body: SendMessage, x_lore_token: str = Header(default="")) -> StreamingResponse:
    """The chat panel's turn while the dataset's mapping or its preview is on the canvas: the person's words go to
    the mapping model with the mapping's whole state, as the signed-in person through the API. The conversation is
    the person's own for that dataset, started by the job or on the first message."""
    token = x_lore_token.strip()
    owner = _person(token)
    talk = assistants.mappings.talk(ApiCore(config.api_url(), token), source, dataset, owner=owner)
    return StreamingResponse(_talk_events(talk, body.text), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/loads/{number}/messages")
def talk_load(number: str, body: SendMessage, x_lore_token: str = Header(default="")) -> StreamingResponse:
    """The chat panel's turn while the load of an incident's replay is on the canvas: the person's words go to the
    replay-load assistant, a tool loop of its own over the person's tools, so every call is theirs. One conversation
    per person and incident."""
    try:
        user, assistant = assistants.for_token(x_lore_token.strip())
    except Unknown:
        raise HTTPException(status_code=401, detail="sign in first") from None
    try:
        talk, conversation = assistants.loads.talk(assistant.tools, number, owner=user)
    except ValueError:
        raise HTTPException(status_code=404, detail="not an incident number") from None
    return StreamingResponse(_events(talk, conversation, body.text), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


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
    try:
        user, assistant = assistants.for_token(x_lore_token.strip())
    except Unknown:
        raise HTTPException(status_code=401, detail="sign in first") from None
    # the thread is the person's own: the id the page made up names one of their conversations, nobody else's
    return StreamingResponse(_events(assistant, f"{user}/{conversation_id}", body.text), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
