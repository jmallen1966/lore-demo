"""Every model call goes through here: the call cap, token totals, retries and the disk cache."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import anthropic

from . import config
from .db import get_index


class CapReached(RuntimeError):
    """LORE_MAX_MODEL_CALLS has been reached; no further model calls are made."""


class NoApiKey(RuntimeError):
    pass


_client: anthropic.Anthropic | None = None
_client_lock = threading.Lock()


def client() -> anthropic.Anthropic:
    global _client
    with _client_lock:
        if _client is None:
            key = config.api_key()
            if not key:
                raise NoApiKey("Set LORE_ANTHROPIC_API_KEY (or ANTHROPIC_API_KEY).")
            # The SDK retries 408/409/429/5xx and connection errors with exponential backoff.
            _client = anthropic.Anthropic(api_key=key, max_retries=8, timeout=300.0)
        return _client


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


def _record_tokens(resp: Any) -> None:
    u = getattr(resp, "usage", None)
    if u is None:
        return
    inp = (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0) + (
        getattr(u, "cache_creation_input_tokens", 0) or 0)
    get_index().execute(
        "UPDATE usage SET input_tokens = input_tokens + ?, output_tokens = output_tokens + ? WHERE id=1",
        (inp, u.output_tokens or 0))


def count_external_call(input_tokens: int, output_tokens: int) -> None:
    """A model request made on our behalf elsewhere (Managed Agents), counted against the same cap."""
    get_index().execute("UPDATE usage SET calls = calls + 1, input_tokens = input_tokens + ?, "
                        "output_tokens = output_tokens + ? WHERE id=1", (input_tokens, output_tokens))


def note_cache_hit() -> None:
    get_index().execute("UPDATE usage SET cache_hits = cache_hits + 1 WHERE id=1")


# ---------------------------------------------------------------- calls

def create(**kwargs: Any) -> Any:
    """messages.create with the cap and the token count.

    The brief asks for temperature 0 where accepted. The installed SDK (2.x, API version
    2026-10-21) no longer accepts sampling parameters, so none are sent.
    """
    kwargs.setdefault("model", config.model())
    kwargs.pop("temperature", None)
    stream = kwargs.pop("stream_final", False)
    for attempt in range(3):
        _reserve_call()
        try:
            if stream:
                with client().messages.stream(**kwargs) as st:
                    resp = st.get_final_message()
            else:
                resp = client().messages.create(**kwargs)
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError):
            # The SDK already retried with backoff; wait longer and try again.
            if attempt == 2:
                raise
            time.sleep(20 * (attempt + 1))
            continue
        _record_tokens(resp)
        return resp
    raise RuntimeError("model call failed")


def text_of(resp: Any) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def json_call(system: str, user: str, schema: dict, max_tokens: int = 16000,
              effort: str | None = None, model: str | None = None, stream: bool = False) -> dict:
    """One call whose reply is JSON matching the schema (structured outputs)."""
    resp = create(
        model=model or config.model(),
        stream_final=stream,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort or config.effort(),
                       "format": {"type": "json_schema", "schema": schema}},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model refused the request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"reply cut off at max_tokens={max_tokens}")
    return json.loads(text_of(resp))


def json_call_cached(system: str, cached: str, task: str, schema: dict, max_tokens: int = 16000,
                     effort: str | None = None, model: str | None = None, cache: bool = True) -> tuple[dict, dict]:
    """A structured call whose long shared prefix (system + `cached`) is marked for prompt caching.
    Returns the parsed reply and the call's usage."""
    t0 = time.monotonic()
    resp = create(
        model=model or config.model(), stream_final=True, max_tokens=max_tokens,
        system=[{"type": "text", "text": system}],
        messages=[{"role": "user", "content": [
            ({"type": "text", "text": cached, "cache_control": {"type": "ephemeral"}} if cache
             else {"type": "text", "text": cached}),
            {"type": "text", "text": task}]}],
        output_config={"effort": effort or config.effort(),
                       "format": {"type": "json_schema", "schema": schema}},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model refused the request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"reply cut off at max_tokens={max_tokens}")
    u = resp.usage
    usage = {"input": u.input_tokens or 0, "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
             "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0, "output": u.output_tokens or 0,
             "seconds": round(time.monotonic() - t0, 1)}
    return json.loads(text_of(resp)), usage


# ---------------------------------------------------------------- disk cache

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
    resp = create(max_tokens=32, messages=[{"role": "user", "content": "Reply with the word ok."}],
                  output_config={"effort": "low"})
    return text_of(resp).strip()
