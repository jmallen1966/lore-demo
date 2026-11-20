"""The AI gateway (DESIGN.md, "The AI framework"): Lore's own, and the one door every model call goes through,
whatever runs the job (the AI framework, or a single call) and whichever route reaches the model.

- The usage limit: every call is counted against LORE_MAX_MODEL_CALLS before it is made.
- Saved replies: each job is keyed on its inputs, its instructions and its model (the job builds the key); while the
  key is unchanged, the saved reply is used and no call is made. The route is not part of the key, so a reply saved on
  one route is reused on another. Each saved reply keeps a run record beside it: the route, and the trace it was made
  in.
- Token counts, and one span per job and per model call (metadata only: the model, the route, tokens, time, whether
  a saved reply was used; never the prompt or the reply).
- Retries: the route's client retries with backoff; on a rate limit, an overload or a dropped connection the gateway
  waits longer and tries again, twice.
"""
from __future__ import annotations

import hashlib
import json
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


class NoApiKey(RuntimeError):
    pass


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


# ---------------------------------------------------------------- calls

RETRY = (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError)


def _text(msg: Any) -> str:
    return str(msg.text)   # the reply's text blocks, joined (any thinking left out)


def _invoke(chat: Any, messages: list, model: str, max_tokens: int, output_config: dict | None) -> Any:
    """One model call, counted against the limit, traced and retried; the reply as the chat model gives it."""
    route = model_route.name()
    attrs = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": model_route.provider(),
             "gen_ai.request.model": model, "gen_ai.request.max_tokens": max_tokens, "lore.route": route,
             "lore.effort": (output_config or {}).get("effort")}
    for attempt in range(3):
        _reserve_call()
        started = time.monotonic()
        with telemetry.span(f"chat {model}", **attrs) as s:
            try:
                msg = chat.invoke(messages)
            except RETRY as e:
                s.set_attribute("error.type", type(e).__name__)
                telemetry.count("lore.ai.retries", description="model calls retried by the gateway", **{"lore.route": route})
                if attempt == 2:
                    raise
                time.sleep(20 * (attempt + 1))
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
        base = {"gen_ai.operation.name": "chat", "gen_ai.provider.name": model_route.provider(),
                "gen_ai.request.model": model, "lore.route": route}
        telemetry.record("gen_ai.client.token.usage", inp, "{token}", "tokens per model call",
                         **{**base, "gen_ai.token.type": "input"})
        telemetry.record("gen_ai.client.token.usage", out, "{token}", "tokens per model call",
                         **{**base, "gen_ai.token.type": "output"})
        telemetry.record("gen_ai.client.operation.duration", seconds, "s", "time per model call", **base)
        telemetry.count("lore.ai.calls", description="model calls made", **base)
        return msg
    raise RuntimeError("model call failed")


def call(system: str | None, user: str | list, model: str, max_tokens: int,
         output_config: dict | None = None, stream: bool = False) -> tuple[str, str | None]:
    """One model call on the current route: the reply's text and why it stopped. `user` is the text, or content
    blocks (see `cached`)."""
    from langchain_core.messages import HumanMessage, SystemMessage
    chat = model_route.chat_model(model, max_tokens, output_config, stream)
    messages = ([SystemMessage(system)] if system else []) + [HumanMessage(user)]
    msg = _invoke(chat, messages, model, max_tokens, output_config)
    return _text(msg), (msg.response_metadata or {}).get("stop_reason")


def converse(messages: list, model: str, tools: list[dict], max_tokens: int = 8000, effort: str = "medium") -> Any:
    """One turn of a conversation that can use tools (the expert interview): the model's reply, its tool calls
    included, on the current route. `messages` are LangChain messages, the system message first; `tools` are tool
    definitions (name, description, input schema). Counted, traced and retried like every other call."""
    output_config = {"effort": effort}
    chat = model_route.chat_model(model, max_tokens, output_config).bind_tools(tools)
    return _invoke(chat, messages, model, max_tokens, output_config)


def cached(text: str, marker: str) -> str | list[dict]:
    """The user text as two content blocks, split where `marker` begins, the part before it marked for the prompt
    cache: calls that start with the same text read it from the cache at a fraction of the price. The text sent is
    unchanged. Without the marker, the text as it is."""
    i = text.find(marker)
    if i <= 0:
        return text
    return [{"type": "text", "text": text[:i], "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": text[i:]}]


def json_call(system: str, user: str | list, schema: dict, max_tokens: int = 16000,
              effort: str | None = None, model: str | None = None, stream: bool = False) -> dict:
    """One call whose reply is JSON matching the schema (structured outputs)."""
    text, stop = call(system, user, model or config.model(), max_tokens,
                      {"effort": effort or config.effort(), "format": {"type": "json_schema", "schema": schema}},
                      stream)
    if stop == "refusal":
        raise RuntimeError("model refused the request")
    if stop == "max_tokens":
        raise RuntimeError(f"reply cut off at max_tokens={max_tokens}")
    return json.loads(text)


def job(kind: str, key_parts: dict, make: Callable[[], dict]) -> dict:
    """One AI job: its saved reply while its key is unchanged, else `make()` (the call), saved with its run record.
    `key_parts` is everything the reply depends on (the job's version, model, instructions and inputs)."""
    key = stable_hash(key_parts)
    with telemetry.span(f"lore.ai.job {kind}", **{"lore.job": kind, "gen_ai.request.model": key_parts.get("model")}) as s:
        hit = cache_get(kind, key)
        s.set_attribute("lore.saved_reply", hit is not None)
        telemetry.count("lore.ai.jobs", description="AI jobs run, saved replies included",
                        **{"lore.job": kind, "lore.saved_reply": hit is not None})
        if hit is not None:
            get_index().execute("UPDATE usage SET cache_hits = cache_hits + 1 WHERE id=1")
            return {k: v for k, v in hit.items() if k != "_run"}
        out = make()
        cache_put(kind, key, {**out, "_run": {"route": model_route.name(), "trace": telemetry.trace_id(),
                                              "model": key_parts.get("model")}})
        return out


# ---------------------------------------------------------------- saved replies

def stable_hash(obj: Any) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def _cache_path(kind: str, key: str) -> Path:
    return config.STATE_DIR / "cache" / kind / key[:2] / f"{key}.json"


def cache_get(kind: str, key: str) -> dict | None:
    p = _cache_path(kind, key)
    if p.exists():
        return json.loads(p.read_text())
    return None


def cache_put(kind: str, key: str, value: dict) -> None:
    p = _cache_path(kind, key)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=1, default=str))
    tmp.replace(p)


def ping() -> str:
    text, _ = call(None, "Reply with the word ok.", config.model(), 32, {"effort": "low"})
    return text.strip()
