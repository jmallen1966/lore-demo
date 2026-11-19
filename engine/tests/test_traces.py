"""The Traces tab's reads, against a stand-in for the trace viewer's query API."""
from fastapi.testclient import TestClient

from lore.communication import routes_traces
from lore.communication.app import app

T = "ab" * 16


def attr(k, v):
    key = "boolValue" if isinstance(v, bool) else "intValue" if isinstance(v, int) else "stringValue"
    return {"key": k, "value": {key: str(v) if key == "intValue" else v}}


def span(sid, parent, name, start, end, attrs=None):
    return {"traceId": T, "spanId": sid, "parentSpanId": parent, "name": name, "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(end), "status": {}, "attributes": [attr(k, v) for k, v in (attrs or {}).items()]}


RESULT = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "lore"}, "spans": [
    span("01", "", "lore.run build-runbook", 1_000_000_000, 3_000_000_000, {"lore.group": "g1"}),
    span("02", "01", "lore.step gates", 1_100_000_000, 1_200_000_000),
    span("03", "02", "lore.ai.job gates", 1_100_000_000, 1_200_000_000, {"lore.saved_reply": True}),
    span("04", "01", "lore.step procedure", 1_200_000_000, 2_900_000_000),
    span("05", "04", "lore.ai.job procedure", 1_200_000_000, 2_900_000_000, {"lore.saved_reply": False}),
    span("06", "05", "chat m-1", 1_300_000_000, 2_800_000_000, {"gen_ai.request.model": "m-1",
         "gen_ai.usage.input_tokens": 100, "gen_ai.usage.output_tokens": 40}),
]}]}]}


def fake_fetch(path, query=None):
    if path == "operations":
        return {"operations": [{"name": "lore.run build-runbook"}, {"name": "chat m-1"}]}
    return {"result": RESULT}


def test_runs_summed_up(monkeypatch):
    monkeypatch.setattr(routes_traces, "_fetch", fake_fetch)
    d = TestClient(app).get("/api/traces").json()
    assert d["available"] and len(d["traces"]) == 1
    t = d["traces"][0]
    assert (t["kind"], t["group"], t["ms"]) == ("run", "g1", 2000.0)
    assert (t["jobs"], t["saved_replies"], t["model_calls"], t["tokens_in"], t["tokens_out"]) == (2, 1, 1, 100, 40)
    assert t["models"] == ["m-1"]


def test_one_trace_timeline(monkeypatch):
    monkeypatch.setattr(routes_traces, "_fetch", fake_fetch)
    tl = TestClient(app).get(f"/api/traces/{T}").json()["trace"]["timeline"]
    assert [s["name"] for s in tl][:2] == ["lore.run build-runbook", "lore.step gates"]
    assert tl[0]["at_ms"] == 0 and tl[-1]["attrs"]["gen_ai.usage.input_tokens"] == 100


def test_viewer_down_is_said_not_raised(monkeypatch):
    def down(path, query=None):
        raise OSError("refused")
    monkeypatch.setattr(routes_traces, "_fetch", down)
    d = TestClient(app).get("/api/traces").json()
    assert d["available"] is False and "can't be reached" in d["error"]


def test_bad_trace_id_refused():
    assert TestClient(app).get("/api/traces/not-an-id").status_code == 400
