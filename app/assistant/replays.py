"""The replay job (architecture, section 23): one model call per incident over its records, the result filed as a
proposal. The job runs in the assistant service because the model provider lives here; it reaches the core as the
person who asked does from the panel, through the API with their token, since the two operations it uses are
panel-exposed and never a model's. Nothing here reads the lake or the workspace directly.

The task is the records as the lake holds them, first, each in a record tag saying what it is, then the owner's
prompt (prompts/replay.md, word for word), then one line asking for the replay: the long input first and the
instruction last, the records marked off from the words because they are untrusted text. The model's reply is handed to incident_create_replay with the manifest
the core gave for each record and the hash of the prompt it was written with. A reply cut off at max_tokens is a
failure, not a replay. Several incidents run a few at a time; a job's progress is counts and numbers only."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

from .provider import Message, ModelProvider, ToolCall, ToolDef, ToolResult

log = logging.getLogger("lore.assistant.replays")

PROMPT = Path(__file__).with_name("prompts") / "replay.md"
CLOSING = "Write the replay of this incident now, in the four sections above, from these records only."
KIND = {"servicenow": "ticket", "itsi": "monitoring", "pagerduty": "paging", "slack": "chat",
        "runbook": "runbook page", "postmortem": "post-mortem page"}
AT_A_TIME = 4


class Core(Protocol):
    """Runs a core operation as the caller: the API, with their token."""
    def run(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class CoreError(RuntimeError):
    """An operation refused through the API: the code the core named (a declared error of the operation, or the
    dispatcher's own), so a job can act on it, and the message for a person."""

    def __init__(self, name: str, status: int, code: str, message: str):
        super().__init__(f"{name}: {status} {code}: {message}" if code else f"{name}: {status} {message}")
        self.name, self.status, self.code, self.message = name, status, code, message


def core_error(name: str, status: int, body: str) -> CoreError:
    """The API's error body is {"error": code, "message": text}; anything else is a message with no code."""
    try:
        data = json.loads(body)
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    return CoreError(name, status, str(data.get("error", "")), str(data.get("message", body)))


class ApiCore:
    def __init__(self, url: str, token: str, timeout: float = 120):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def run(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(f"{self.url}/operations/{name}", data=json.dumps({"arguments": arguments}).encode(),
                                     headers={"Content-Type": "application/json", "X-Lore-Token": self.token}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise core_error(name, e.code, e.read().decode("utf-8", errors="replace")) from None


def prompt_text() -> str:
    return PROMPT.read_text()


def task_for(prompt: str, texts: dict[str, Any]) -> str:
    records = [f"<record kind=\"{KIND.get(s['source'], s['source'])}\" file=\"{s['key'].rsplit('/', 1)[-1]}\">\n"
               f"{s['text'].strip()}\n</record>" for s in texts["sources"]]
    return "<records>\n" + "\n".join(records) + "\n</records>\n\n" + prompt.strip() + "\n\n" + CLOSING


def write_replay(core: Core, provider: ModelProvider, number: str) -> dict[str, Any]:
    """One incident's replay: records in, one model call, the proposal filed. Returns what the core filed."""
    texts = core.run("incident_get_texts", {"number": number})
    if not texts["sources"]:
        raise RuntimeError(f"{number}: no records to replay")
    prompt = prompt_text()
    task = task_for(prompt, texts)
    log.info("replay %s: %d records, %d chars", number, len(texts["sources"]), len(task))
    reply = provider.complete([Message(role="user", text=task)], [], system=None)
    log.info("replay %s: tokens in %s, out %s", number,
             (reply.usage.get("input") or 0) + (reply.usage.get("cache_written") or 0) + (reply.usage.get("cache_read") or 0),
             reply.usage.get("output"))
    if reply.stop_reason == "max_tokens":
        raise RuntimeError(f"{number}: the reply was cut off; raise LORE_REPLAY_MAX_TOKENS")
    manifest = [{k: s[k] for k in ("source", "key", "version_id", "sha256", "size", "read_at")} for s in texts["sources"]]
    return core.run("incident_create_replay", {
        "number": number, "text": reply.text, "manifest": manifest,
        "model": getattr(provider, "model", "") or "", "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()})


class Busy(Exception):
    """The person already has a replay job running."""


class Jobs:
    """Replay jobs in flight, by id: whose, how many are done, which failed and why (the error's name, never content).
    One job per person at a time: a job can be fifty model calls, and nothing a model reads may start another fifty
    before the first is done."""

    def __init__(self, provider: ModelProvider, at_a_time: int = AT_A_TIME):
        self.provider = provider
        self.at_a_time = at_a_time
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(self, core: Core, numbers: list[str], *, owner: str) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        state = {"job": job_id, "owner": owner, "total": len(numbers), "done": 0, "failed": [], "running": True}
        with self._lock:
            if any(j["owner"] == owner and j["running"] for j in self._jobs.values()):
                raise Busy("a replay job of yours is still running; ask again when it has finished")
            self._jobs[job_id] = state

        def one(number: str) -> None:
            try:
                write_replay(core, self.provider, number)
            except Exception as e:
                log.warning("replay %s failed: %s", number, type(e).__name__)
                with self._lock:
                    state["failed"].append({"number": number, "why": str(e)[:200]})
            finally:
                with self._lock:
                    state["done"] += 1

        def all_of_them() -> None:
            with ThreadPoolExecutor(max_workers=self.at_a_time) as pool:
                list(pool.map(one, numbers))
            with self._lock:
                state["running"] = False

        threading.Thread(target=all_of_them, daemon=True).start()
        return _shown(state)

    def status(self, job_id: str, *, owner: str) -> dict[str, Any] | None:
        """The job's progress, to its owner only; anyone else learns nothing, not even that it exists."""
        with self._lock:
            s = self._jobs.get(job_id)
            return _shown(s) if s and s["owner"] == owner else None


def _shown(state: dict[str, Any]) -> dict[str, Any]:
    return {k: (list(v) if k == "failed" else v) for k, v in state.items() if k != "owner"}



RUN_TOOL = "incident_run_replay"


class ReplayStarter:
    """A ToolRunner that starts the replay job after the core has recorded a run request: the model calls
    incident_run_replay like any tool, the core authorises it and says which incidents, and the job starts here
    for them as the caller. Every other call passes straight through."""

    def __init__(self, inner, jobs: Jobs, core: Core, owner: str = ""):
        self.inner = inner
        self.jobs = jobs
        self.core = core
        self.owner = owner          # the person the connection acts for; the job is theirs and counts against them

    def tools(self) -> list[ToolDef]:
        return self.inner.tools()

    def who(self) -> str:
        return self.inner.who()

    def run(self, call: ToolCall) -> ToolResult:
        result = self.inner.run(call)
        if call.name == RUN_TOOL and not result.is_error:
            try:
                numbers = json.loads(result.content).get("numbers") or []
            except ValueError:
                numbers = []
            if numbers:
                try:
                    self.jobs.start(self.core, [n for n in numbers if isinstance(n, str)], owner=self.owner)
                except Busy as e:
                    return ToolResult(call.id, f"{call.name}: {e}", is_error=True)   # the run was recorded; the job was not started
        return result

    def close(self) -> None:
        close = getattr(self.inner, "close", None)
        if close:
            close()
