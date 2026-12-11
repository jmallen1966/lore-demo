"""The replay job (architecture, section 23): one model call per incident over its records, the result filed as a
proposal. The job runs in the assistant service because the model provider lives here; it reaches the core as the
person who asked does from the panel, through the API with their token, since the two operations it uses are
panel-exposed and never a model's. Nothing here reads the lake or the workspace directly.

The task is the owner's prompt (prompts/replay.md, word for word) followed by the records as the lake holds them,
each under a heading saying what it is. The model's reply is handed to incident_create_replay with the manifest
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
MARK = "\n\n=== THE INCIDENT'S RECORDS ===\n\n"
KIND = {"servicenow": "ticket", "itsi": "monitoring", "pagerduty": "paging", "slack": "chat",
        "runbook": "runbook page", "postmortem": "post-mortem page"}
AT_A_TIME = 4


class Core(Protocol):
    """Runs a core operation as the caller: the API, with their token."""
    def run(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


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
            body = e.read().decode("utf-8", errors="replace")
            try:
                message = json.loads(body).get("message", body)
            except ValueError:
                message = body
            raise RuntimeError(f"{name}: {e.code} {message}") from None


def prompt_text() -> str:
    return PROMPT.read_text()


def task_for(prompt: str, texts: dict[str, Any]) -> str:
    parts = [f"--- the {KIND.get(s['source'], s['source'])} record ({s['key'].rsplit('/', 1)[-1]}) ---\n{s['text'].strip()}"
             for s in texts["sources"]]
    return prompt + MARK + "\n\n".join(parts)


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


class Jobs:
    """Replay jobs in flight, by id: how many are done, which failed and why (the error's name, never content)."""

    def __init__(self, provider: ModelProvider, at_a_time: int = AT_A_TIME):
        self.provider = provider
        self.at_a_time = at_a_time
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(self, core: Core, numbers: list[str]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        state = {"job": job_id, "total": len(numbers), "done": 0, "failed": [], "running": True}
        with self._lock:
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
        return dict(state)

    def status(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            s = self._jobs.get(job_id)
            return {**s, "failed": list(s["failed"])} if s else None



RUN_TOOL = "incident_run_replay"


class ReplayStarter:
    """A ToolRunner that starts the replay job after the core has recorded a run request: the model calls
    incident_run_replay like any tool, the core authorises it and says which incidents, and the job starts here
    for them as the caller. Every other call passes straight through."""

    def __init__(self, inner, jobs: Jobs, core: Core):
        self.inner = inner
        self.jobs = jobs
        self.core = core

    def tools(self) -> list[ToolDef]:
        return self.inner.tools()

    def run(self, call: ToolCall, *, idempotency_key: str) -> ToolResult:
        result = self.inner.run(call, idempotency_key=idempotency_key)
        if call.name == RUN_TOOL and not result.is_error:
            try:
                numbers = json.loads(result.content).get("numbers") or []
            except ValueError:
                numbers = []
            if numbers:
                self.jobs.start(self.core, [n for n in numbers if isinstance(n, str)])
        return result

    def close(self) -> None:
        close = getattr(self.inner, "close", None)
        if close:
            close()
