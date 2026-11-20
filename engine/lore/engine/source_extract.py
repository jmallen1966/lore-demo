"""Extract each source (DESIGN.md, "Ingest", the first of the summary's two passes): one model call per source of an
incident, each handed one record exactly as ingested, labelled with its kind and short label, returning a structured
extract of what that source says (prompts/summarize/source.md). The second pass, which will stitch the extracts into
one account of the incident, is not built yet; nothing reads the extracts so far.

Code does plumbing and checks only. Each extract is kept beside its incident, `incidents/<number>/extracts/<kind>.json`:
the extract as JSON (or null, with the reply as written, when it is not JSON), the code checks, the model, the prompt
version and a stamp of the source, so it is redone only when the source, the prompt or the model changes.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..collection import ingest
from ..storage import lake
from . import gateway

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "summarize" / "source.md"
# Each source: its kind as the prompt names it, its short label for citations, and the file it is kept in.
SOURCES = (("monitoring", "mon", "itsi.json"), ("ticket", "ticket", "ticket.json"),
           ("paging", "page", "pagerduty.json"), ("chat", "chat", "slack.json"))
LORE_FIELDS = ("trigger", "vector")   # what Lore added to the ticket at ingest; not part of the record
MAX_TOKENS = 64000


def model() -> str:
    """Sonnet by default, the user's choice. LORE_SOURCE_MODEL overrides it."""
    return config.env("LORE_SOURCE_MODEL", "claude-sonnet-5-5")


def prompt() -> str:
    return PROMPT.read_text()


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]


def _key(number: str, kind: str) -> str:
    return ingest.key(number, f"extracts/{kind}.json")


def source(number: str, fname: str) -> str | None:
    """One record of the incident, exactly as ingested (the ticket without what Lore added to it)."""
    body = lake.get(ingest.key(number, fname))
    if body is None:
        return None
    if fname == "ticket.json":
        rec = json.loads(body)
        return json.dumps({k: v for k, v in rec.items() if k not in LORE_FIELDS}, indent=1)
    return body


def _task(kind: str, label: str, text: str) -> str:
    return f"{prompt()}\n\nTHE SOURCE: kind {kind}, label {label}\n\n{text}"


def _call(task: str) -> str:
    """One model call: the reply as written."""
    m = model()

    def make() -> dict:
        text, stop = gateway.call(None, task, m, MAX_TOKENS, {"effort": "medium"}, stream=True)
        if stop == "refusal":
            raise RuntimeError("model refused the request")
        if stop == "max_tokens":
            raise RuntimeError(f"reply cut off at max_tokens={MAX_TOKENS}")
        return {"text": text}
    return gateway.job("extract-source", {"v": 1, "model": m, "task": task}, make)["text"]


def _parse(text: str) -> tuple[dict | None, str | None]:
    try:
        v = json.loads(text)
    except ValueError as e:
        return None, f"not JSON: {e}"
    return (v, None) if isinstance(v, dict) else (None, "not a JSON object")


def _cites(v) -> list[str]:
    """Every citation key anywhere in the extract."""
    if isinstance(v, dict):
        return [c for k, x in v.items() for c in (x if k in ("cite", "role_cite", "mentions") and isinstance(x, list)
                                                  else _cites(x)) if isinstance(c, str)]
    if isinstance(v, list):
        return [c for x in v for c in _cites(x)]
    return []


def _path(cite: str) -> str:
    """A citation's field path with any index or key in brackets made generic: users[alex].title -> users[].title."""
    return re.sub(r"\[[^\]]*\]", "[]", cite.split(":", 1)[1] if ":" in cite else cite)


def check(extract: dict, label: str) -> dict:
    """The code checks: every citation uses this source's label; every envelope value cites a path the extract lists
    as found; the events counted against the manifest's entries."""
    wrong_label = sorted({c for c in _cites(extract) if not c.startswith(label + ":")})
    found = {re.sub(r"\[[^\]]*\]", "[]", str(p)) for p in extract.get("envelope_fields_found") or []}
    unlisted = sorted({c for e in extract.get("envelope") or [] for c in e.get("cite") or []
                       if isinstance(c, str) and _path(c) not in found})
    events = len(extract.get("events") or [])
    entries = (extract.get("manifest") or {}).get("entries")
    return {"wrong_label": wrong_label, "envelope_cites_not_listed": unlisted, "events": events, "entries": entries,
            "events_match_entries": events == entries}


def load(number: str, kind: str) -> dict | None:
    body = lake.get(_key(number, kind))
    return json.loads(body) if body else None


def extract(number: str, kind: str, label: str, fname: str) -> dict | None:
    """One source's extract, redone only when the source, the prompt or the model changes; None when the incident
    has no such source."""
    text = source(number, fname)
    if text is None:
        return None
    stamp = _hash(text, prompt(), model())
    have = load(number, kind)
    if have and have.get("stamp") == stamp:
        return {**have, "reused": True}
    reply = _call(_task(kind, label, text))
    parsed, error = _parse(reply)
    rec = {"incident": number, "kind": kind, "label": label, "extract": parsed, "error": error,
           **({"text": reply} if parsed is None else {}), "checks": check(parsed, label) if parsed else None,
           "model": model(), "prompt": _hash(prompt()), "stamp": stamp,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lake.put(_key(number, kind), json.dumps(rec, indent=1) + "\n")
    return rec


def extract_all(number: str) -> dict[str, dict]:
    """Every source the incident has, one call each."""
    out = {}
    for kind, label, fname in SOURCES:
        rec = extract(number, kind, label, fname)
        if rec is not None:
            out[kind] = rec
    return out
