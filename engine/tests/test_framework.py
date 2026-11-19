"""The AI framework, the AI gateway, the model route and the telemetry they record (no model is called)."""
import pytest
from langchain_core.messages import AIMessage
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from lore.engine import framework, gateway, model_route

SPANS = InMemorySpanExporter()
_tp = TracerProvider()
_tp.add_span_processor(SimpleSpanProcessor(SPANS))
trace.set_tracer_provider(_tp)


class FakeChat:
    """Stands in for the route's chat model: records what it was asked, answers with fixed JSON and token counts."""
    def __init__(self, seen):
        self.seen = seen

    def invoke(self, messages):
        self.seen.append(messages)
        return AIMessage(content='{"text": "the reply"}', usage_metadata={"input_tokens": 11, "output_tokens": 7,
                                                                          "total_tokens": 18},
                         response_metadata={"stop_reason": "end_turn", "model": "claude-test"})


@pytest.fixture()
def fake_route(tmp_index, monkeypatch):
    seen = []
    made = []

    def chat_model(model, max_tokens, output_config=None, stream=False):
        made.append({"model": model, "max_tokens": max_tokens, "output_config": output_config, "stream": stream})
        return FakeChat(seen)
    monkeypatch.setattr(model_route, "chat_model", chat_model)
    SPANS.clear()
    return {"seen": seen, "made": made}


def test_route_is_a_setting(monkeypatch):
    monkeypatch.delenv("LORE_MODEL_ROUTE", raising=False)
    assert model_route.name() == "anthropic" and model_route.provider() == "anthropic"
    monkeypatch.setenv("LORE_MODEL_ROUTE", "bedrock")
    assert model_route.name() == "bedrock" and model_route.provider() == "aws.bedrock"
    monkeypatch.setenv("LORE_MODEL_ROUTE", "carrier-pigeon")
    with pytest.raises(model_route.RouteError):
        model_route.name()


def test_bedrock_never_guesses_a_model_id(monkeypatch):
    monkeypatch.setenv("LORE_BEDROCK_MODELS", '{"claude-opus-5-5": "an-opus-profile"}')
    assert model_route.bedrock_model("claude-opus-5-5") == "an-opus-profile"
    with pytest.raises(model_route.RouteError, match="no Bedrock model ID"):
        model_route.bedrock_model("claude-sonnet-5-5")


def test_json_call_sends_effort_and_format_as_given(fake_route):
    out = gateway.json_call("the system", "the task", {"type": "object"}, max_tokens=99, effort="low", model="m-1",
                            stream=True)
    assert out == {"text": "the reply"}
    assert fake_route["made"] == [{"model": "m-1", "max_tokens": 99, "stream": True, "output_config": {
        "effort": "low", "format": {"type": "json_schema", "schema": {"type": "object"}}}}]
    assert gateway.usage()["calls"] == 1 and gateway.usage()["input_tokens"] == 11


def test_job_saves_and_reuses_with_the_same_key(fake_route):
    parts = {"v": 1, "model": "m-1", "system": "s", "task": "t"}
    make = lambda: gateway.json_call("s", "t", {}, model="m-1")   # noqa: E731
    first = gateway.job("gates", parts, make)
    again = gateway.job("gates", parts, make)
    assert first == again == {"text": "the reply"}           # the run record is kept beside the reply, not in it
    assert len(fake_route["seen"]) == 1                        # the second one was the saved reply
    saved = gateway.cache_get("gates", gateway.stable_hash(parts))   # the key is the one jobs have always used
    assert saved["_run"]["route"] == "anthropic" and saved["_run"]["model"] == "m-1"
    assert gateway.usage()["cache_hits"] == 1


def test_a_run_is_its_steps_in_order(fake_route):
    order = []
    out = framework.run("demo", [("a", lambda s: order.append("a") or {"x": 1}),
                                 ("b", lambda s: order.append("b") or {"y": s["x"] + 1}),
                                 ("c", lambda s: order.append("c"))], {"given": True})
    assert order == ["a", "b", "c"] and out == {"given": True, "x": 1, "y": 2}


def test_one_trace_per_run_and_no_text_in_it(fake_route):
    secret = "THE TASK TEXT THAT MUST NOT LEAVE"
    framework.run("build-runbook", [("gates", lambda s: {"g": gateway.job(
        "gates", {"v": 1, "model": "m-1", "task": secret}, lambda: gateway.json_call("sys", secret, {}, model="m-1"))})],
        {})
    spans = {s.name: s for s in SPANS.get_finished_spans()}
    assert {"lore.run build-runbook", "lore.step gates", "lore.ai.job gates", "chat m-1"} <= set(spans)
    assert len({s.context.trace_id for s in spans.values()}) == 1
    chat = spans["chat m-1"].attributes
    assert chat["gen_ai.operation.name"] == "chat" and chat["gen_ai.provider.name"] == "anthropic"
    assert chat["gen_ai.usage.input_tokens"] == 11 and chat["gen_ai.usage.output_tokens"] == 7
    assert spans["lore.ai.job gates"].attributes["lore.saved_reply"] is False
    for s in spans.values():
        assert not any(secret in str(v) or "the reply" in str(v) for v in s.attributes.values())
