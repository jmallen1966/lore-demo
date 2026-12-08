"""The AI gateway: the one door every model call goes through, whichever route reaches the model (model_route).

- `prompt(path, **fields)` reads a prompt file and fills its {fields}; a field named but not given, or given but not
  named, is an error, so a prompt can't quietly go out half-filled.
- `ask(job, task, ...)` is one model call for a job in config.JOBS: the job's model, reply cap and effort come from
  there; the reply is text, or the JSON the schema asks for (structured output). A refusal or a reply cut off at the
  cap is an error, never a half answer. `mark` splits the task where the part every call shares ends, so that part
  is read from the prompt cache at a fraction of the price. `check` is how code checks a judgement without making
  it: the problems it finds go back to the model once, and what is still wrong is the caller's to flag, never to fix.
- `converse(messages, job, tools)` is one turn of a conversation that can use tools (the Onboarding research).
- Every call is counted against LORE_MAX_MODEL_CALLS before it is made; nothing is saved beside the lake.
- One span per job and per model call (metadata only: the model, the route, tokens, time; never the prompt or the
  reply), and token counts.
- Retries: the route's client retries with backoff; on a rate limit, an overload or a dropped connection the gateway
  waits longer and tries again, twice.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

import anthropic

from .. import config
from ..observability import telemetry
from ..storage.db import get_index
from . import model_route


class CapReached(RuntimeError):
    """LORE_MAX_MODEL_CALLS has been reached; no further model calls are made."""


# ---------------------------------------------------------------- usage and cap

def usage() -> dict[str, int]:
    row = get_index().one("SELECT calls, input_tokens, output_tokens, cache_hits FROM usage WHERE id=1")
    return dict(row) if row else {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cache_hits": 0}


def cap_status() -> dict[str, Any]:
    u = usage()
    cap = config.max_model_calls()
    return {**u, "cap": cap, "remaining": max(0, cap - u["calls"]), "reached": u["calls"] >= cap}


def _reserve_call() -> None:
    idx = get_index()
    cap = config.max_model_calls()
    with idx.tx() as c:
        calls = c.execute("SELECT calls FROM usage WHERE id=1").fetchone()[0]
        if calls >= cap:
            raise CapReached(f"Model-call cap of {cap} reached.")
        c.execute("UPDATE usage SET calls = calls + 1 WHERE id=1")


def _record_tokens(inp: int, out: int) -> None:
    get_index().execute(
        "UPDATE usage SET input_tokens = input_tokens + ?, output_tokens = output_tokens + ? WHERE id=1", (inp, out))


# ---------------------------------------------------------------- prompts

def prompt(path: Path, **fields: str) -> str:
    """A prompt file, its {field}s filled. The fields the file names must be exactly the ones given."""
    text = path.read_text()
    named = set(re.findall(r"\{([a-z_]+)\}", text))
    if named != set(fields):
        raise KeyError(f"{path.name}: names {sorted(named)}, given {sorted(fields)}")
    return re.sub(r"\{([a-z_]+)\}", lambda m: fields[m.group(1)], text) if fields else text


# ---------------------------------------------------------------- calls

RETRY = (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError)
ATTEMPTS = 3        # the gateway's own tries, over the client's (LORE_MODEL_RETRIES)
WAIT_S = 20         # the first wait between them; the second is twice that


def _invoke(chat: Any, messages: list, model: str, max_tokens: int, output_config: dict | None) -> Any:
    """One model call, counted against the limit, traced and retried; the reply as the chat model gives it."""
    route = model_route.name()
    attrs = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": model_route.provider(),
             "gen_ai.request.model": model, "lore.route": route}
    for attempt in range(ATTEMPTS):
        _reserve_call()
        started = time.monotonic()
        with telemetry.span(f"chat {model}", **attrs, **{"gen_ai.request.max_tokens": max_tokens,
                                                        "lore.effort": (output_config or {}).get("effort")}) as s:
            try:
                msg = chat.invoke(messages)
            except RETRY as e:
                s.set_attribute("error.type", type(e).__name__)
                telemetry.count("lore.ai.retries", description="model calls retried by the gateway", **{"lore.route": route})
                if attempt == ATTEMPTS - 1:
                    raise
                time.sleep(WAIT_S * (attempt + 1))
                continue
            seconds = time.monotonic() - started
            u = msg.usage_metadata or {}
            inp, out = int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
            stop = (msg.response_metadata or {}).get("stop_reason")
            s.set_attribute("gen_ai.usage.input_tokens", inp)
            s.set_attribute("gen_ai.usage.output_tokens", out)
            details = u.get("input_token_details") or {}
            s.set_attribute("gen_ai.usage.cache_read.input_tokens", int(details.get("cache_read", 0) or 0))
            s.set_attribute("gen_ai.usage.cache_write.input_tokens", int(details.get("cache_creation", 0) or 0))
            if stop:
                s.set_attribute("gen_ai.response.finish_reasons", [stop])
            resp_model = (msg.response_metadata or {}).get("model") or (msg.response_metadata or {}).get("model_name")
            if resp_model:
                s.set_attribute("gen_ai.response.model", resp_model)
        _record_tokens(inp, out)
        telemetry.record("gen_ai.client.token.usage", inp, "{token}", "tokens per model call",
                         **{**attrs, "gen_ai.token.type": "input"})
        telemetry.record("gen_ai.client.token.usage", out, "{token}", "tokens per model call",
                         **{**attrs, "gen_ai.token.type": "output"})
        telemetry.record("gen_ai.client.operation.duration", seconds, "s", "time per model call", **attrs)
        telemetry.count("lore.ai.calls", description="model calls made", **attrs)
        return msg
    raise RuntimeError("model call failed")


def _call(system: str | None, user: str | list, model: str, max_tokens: int,
          output_config: dict | None = None, stream: bool = False) -> tuple[str, str | None]:
    """One model call on the current route: the reply's text and why it stopped."""
    from langchain_core.messages import HumanMessage, SystemMessage
    chat = model_route.chat_model(model, max_tokens, output_config, stream)
    messages = ([SystemMessage(system)] if system else []) + [HumanMessage(user)]
    msg = _invoke(chat, messages, model, max_tokens, output_config)
    return str(msg.text), (msg.response_metadata or {}).get("stop_reason")


def _cached(text: str, mark: str | None) -> str | list[dict]:
    """The task as two content blocks, split where `mark` begins, the part before it marked for the prompt cache.
    The text sent is unchanged. Without a mark, or a mark not found, the text as it is."""
    i = text.find(mark) if mark else -1
    if i <= 0:
        return text
    return [{"type": "text", "text": text[:i], "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": text[i:]}]


def ask(job: str, task: str, *, schema: dict | None = None, system: str | None = None, mark: str | None = None,
        kind: str | None = None, model: str | None = None, max_tokens: int | None = None, effort: str | None = None,
        stream: bool = True, check: Callable[[Any], list[str]] | None = None) -> Any:
    """One model call for `job` (config.JOBS): the reply's text, or the JSON object the `schema` asks for. `kind`
    names the call in traces when a job makes more than one kind of call. `model`, `max_tokens` and `effort` stand
    in for the job's own only when given. `check(reply)` lists what is wrong with the reply: when it finds anything,
    the task is sent once more with the problems under "Your last answer was wrong", and the second reply is
    returned as it is, for the caller to flag what is still wrong. Never a third call."""
    model = model or config.model(job)
    max_tokens = max_tokens or config.max_tokens(job)
    output_config: dict = {"effort": effort or config.effort(job)}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    name = kind or job

    def once(text: str) -> Any:
        reply, stop = _call(system, _cached(text, mark), model, max_tokens, output_config, stream)
        if stop == "refusal":
            raise RuntimeError(f"{name}: the model refused the request")
        if stop == "max_tokens":
            raise RuntimeError(f"{name}: the reply was cut off at max_tokens={max_tokens}")
        return json.loads(reply) if schema is not None else reply

    with telemetry.span(f"lore.ai.job {name}", **{"lore.job": name, "gen_ai.request.model": model}):
        telemetry.count("lore.ai.jobs", description="AI jobs run", **{"lore.job": name})
        reply = once(task)
        problems = check(reply) if check is not None else []
        if problems:
            telemetry.count("lore.ai.reasked", description="AI replies sent back once with their problems", **{"lore.job": name})
            reply = once(task + "\n\n## Your last answer was wrong\n" + "\n".join(f"- {p}" for p in problems))
    return reply


def converse(messages: list, job: str, tools: list[dict]) -> Any:
    """One turn of a conversation that can use tools, for `job`: the model's reply, its tool calls included.
    `messages` are LangChain messages, the system message first; `tools` are tool definitions (name, description,
    input schema). Counted, traced and retried like every other call."""
    model, max_tokens = config.model(job), config.max_tokens(job)
    output_config = {"effort": config.effort(job)}
    chat = model_route.chat_model(model, max_tokens, output_config).bind_tools(tools)
    with telemetry.span(f"lore.ai.job {job}", **{"lore.job": job, "gen_ai.request.model": model}):
        telemetry.count("lore.ai.jobs", description="AI jobs run", **{"lore.job": job})
        return _invoke(chat, messages, model, max_tokens, output_config)


def stable_hash(obj: Any) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def ping() -> str:
    text, _ = _call(None, "Reply with the word ok.", config.model(), 32, {"effort": "low"})
    return text.strip()
