"""The Traces tab's data (DESIGN.md, "Observability"): Lore's own traces, read from the trace viewer's query API
(LORE_TRACES_URL, the local Jaeger by default). When Lore is connected to Splunk Observability Cloud, only this
source changes.

Two reads: the recent traces, each summed up (what it was, when, how long, its model calls, saved replies, tokens and
errors), and one trace's spans for its timeline. Runs (`lore.run …`) and pulls (`lore.collection.pull`) are listed by
default; API requests only when asked for. Read-only, and only metadata is ever there to read.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from .. import config
from ..observability import telemetry
from .app import app

SERVICE = telemetry.SERVICE


def _base() -> str:
    return config.env("LORE_TRACES_URL", "http://127.0.0.1:16686").rstrip("/")


def _fetch(path: str, query: dict | None = None) -> dict:
    url = f"{_base()}/api/v3/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def _value(v: dict):
    if "stringValue" in v:
        return v["stringValue"]
    if "intValue" in v:
        return int(v["intValue"])
    if "doubleValue" in v:
        return v["doubleValue"]
    if "boolValue" in v:
        return v["boolValue"]
    if "arrayValue" in v:
        return ", ".join(str(_value(x)) for x in v["arrayValue"].get("values", []))
    return None


def _spans(result: dict) -> list[dict]:
    """Every span in an OTLP result, flattened, with its attributes as plain values."""
    out = []
    for rs in result.get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            scope = (ss.get("scope") or {}).get("name", "")
            for s in ss.get("spans", []):
                out.append({"trace": s["traceId"], "id": s["spanId"], "parent": s.get("parentSpanId") or None,
                            "name": s["name"], "scope": scope, "start": int(s["startTimeUnixNano"]),
                            "end": int(s["endTimeUnixNano"]), "error": (s.get("status") or {}).get("code") == 2,
                            "attrs": {a["key"]: _value(a["value"]) for a in s.get("attributes", [])}})
    return out


def _kind(root: dict) -> str:
    n = root["name"]
    return "run" if n.startswith("lore.run ") else "pull" if n == "lore.collection.pull" else \
        "api" if root["scope"].startswith("opentelemetry.instrumentation") else "other"


def _summary(spans: list[dict]) -> dict:
    ids = {s["id"] for s in spans}
    root = min((s for s in spans if not s["parent"] or s["parent"] not in ids), key=lambda s: s["start"])
    calls = [s for s in spans if s["name"].startswith("chat ")]
    jobs = [s for s in spans if s["name"].startswith("lore.ai.job ")]
    return {"id": root["trace"], "name": root["name"], "kind": _kind(root),
            "started": datetime.fromtimestamp(root["start"] / 1e9, timezone.utc).isoformat(timespec="seconds"),
            "ms": round((max(s["end"] for s in spans) - root["start"]) / 1e6, 1), "spans": len(spans),
            "jobs": len(jobs), "saved_replies": sum(1 for s in jobs if s["attrs"].get("lore.saved_reply")),
            "model_calls": len(calls), "models": sorted({s["attrs"].get("gen_ai.request.model") for s in calls} - {None}),
            "tokens_in": sum(s["attrs"].get("gen_ai.usage.input_tokens", 0) for s in calls),
            "tokens_out": sum(s["attrs"].get("gen_ai.usage.output_tokens", 0) for s in calls),
            "errors": sum(1 for s in spans if s["error"]), "group": root["attrs"].get("lore.group")}


def _by_trace(spans: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for s in spans:
        out.setdefault(s["trace"], []).append(s)
    return out


@app.get("/api/traces")
def traces(hours: float = 24, limit: int = 50, api: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    window = {"query.service_name": SERVICE, "query.search_depth": max(1, min(limit, 200)),
              "query.start_time_min": (now - timedelta(hours=max(0.1, min(hours, 168)))).isoformat(),
              "query.start_time_max": (now + timedelta(minutes=5)).isoformat()}
    try:
        ops = [o["name"] for o in _fetch("operations", {"service": SERVICE}).get("operations", [])]
        wanted = [o for o in ops if o.startswith("lore.run ") or o == "lore.collection.pull"]
        found: dict[str, list[dict]] = {}
        for op in wanted:
            found.update(_by_trace(_spans(_fetch("traces", {**window, "query.operation_name": op}).get("result", {}))))
        if api:
            found.update(_by_trace(_spans(_fetch("traces", window).get("result", {}))))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {"available": False, "error": f"The trace viewer at {_base()} can't be reached ({type(e).__name__}).",
                "traces": []}
    rows = [_summary(sp) for sp in found.values()]
    rows = [r for r in rows if api or r["kind"] != "api"]
    rows.sort(key=lambda r: r["started"], reverse=True)
    return {"available": True, "error": None, "traces": rows[:limit]}


@app.get("/api/traces/{trace_id}")
def one_trace(trace_id: str) -> dict:
    if not all(c in "0123456789abcdef" for c in trace_id.lower()) or len(trace_id) != 32:
        raise HTTPException(400, "not a trace id")
    try:
        spans = _spans(_fetch(f"traces/{trace_id}").get("result", {}))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise HTTPException(404, "no such trace (the viewer may have been restarted)")
        raise HTTPException(502, f"the trace viewer answered {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise HTTPException(502, f"the trace viewer can't be reached ({type(e).__name__})")
    if not spans:
        raise HTTPException(404, "no such trace")
    start = min(s["start"] for s in spans)
    rows = [{"id": s["id"], "parent": s["parent"], "name": s["name"], "scope": s["scope"],
             "at_ms": round((s["start"] - start) / 1e6, 2), "ms": round((s["end"] - s["start"]) / 1e6, 2),
             "error": s["error"], "attrs": s["attrs"]} for s in sorted(spans, key=lambda s: s["start"])]
    return {"trace": {**_summary(spans), "timeline": rows}}
