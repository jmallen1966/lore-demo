"""The AI gateway, the model route and the telemetry they record (no model is called)."""
import pytest
from langchain_core.messages import AIMessage
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from lore import config
from lore.engine import gateway, model_route

SPANS = InMemorySpanExporter()
_tp = TracerProvider()
_tp.add_span_processor(SimpleSpanProcessor(SPANS))
trace.set_tracer_provider(_tp)


class FakeChat:
    """Stands in for the route's chat model: records what it was asked, answers with fixed JSON and token counts."""
    def __init__(self, seen, stop="end_turn"):
        self.seen, self.stop = seen, stop

    def invoke(self, messages):
        self.seen.append(messages)
        return AIMessage(content='{"text": "the reply"}', usage_metadata={"input_tokens": 11, "output_tokens": 7,
                                                                          "total_tokens": 18},
                         response_metadata={"stop_reason": self.stop, "model": "claude-test"})


@pytest.fixture()
def fake_route(tmp_index, monkeypatch):
    seen = []
    made = []
    route = {"seen": seen, "made": made, "stop": "end_turn"}

    def chat_model(model, max_tokens, output_config=None, stream=False):
        made.append({"model": model, "max_tokens": max_tokens, "output_config": output_config, "stream": stream})
        return FakeChat(seen, route["stop"])
    monkeypatch.setattr(model_route, "chat_model", chat_model)
    for name in ("LORE_REPLAY_MODEL", "LORE_REPLAY_MAX_TOKENS", "LORE_REPLAY_EFFORT", "LORE_EFFORT"):
        monkeypatch.delenv(name, raising=False)
    SPANS.clear()
    return route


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


def test_ask_takes_a_job_s_model_cap_and_effort_from_config(fake_route):
    out = gateway.ask("replay", "the task", schema={"type": "object"})
    assert out == {"text": "the reply"}
    assert fake_route["made"] == [{"model": "claude-opus-5-5", "max_tokens": 64000, "stream": True, "output_config": {
        "effort": "medium", "format": {"type": "json_schema", "schema": {"type": "object"}}}}]
    assert gateway.usage()["calls"] == 1 and gateway.usage()["input_tokens"] == 11


def test_ask_sends_what_is_given_over_the_job_s_own(fake_route):
    out = gateway.ask("replay", "the task", system="the system", max_tokens=99, effort="high", model="m-1")
    assert out == '{"text": "the reply"}'                                    # no schema: the text as written
    assert fake_route["made"] == [{"model": "m-1", "max_tokens": 99, "stream": True, "output_config": {"effort": "high"}}]
    assert [type(m).__name__ for m in fake_route["seen"][0]] == ["SystemMessage", "HumanMessage"]


def test_the_part_before_the_mark_is_sent_for_the_prompt_cache(fake_route):
    gateway.ask("replay", "the instructions\n\n=== THE RECORDS ===\n\nthe records", mark="\n\n=== THE RECORDS ===")
    blocks = fake_route["seen"][0][0].content
    assert [b["text"] for b in blocks] == ["the instructions", "\n\n=== THE RECORDS ===\n\nthe records"]
    assert blocks[0]["cache_control"] == {"type": "ephemeral"} and "cache_control" not in blocks[1]


def test_a_check_sends_the_problems_back_once_and_the_second_answer_is_returned_as_it_is(fake_route):
    checks = []

    def check(reply):
        checks.append(reply)
        return ["the reply is wrong"]
    out = gateway.ask("replay", "the task", schema={}, check=check)
    assert out == {"text": "the reply"} and len(checks) == 1 and len(fake_route["seen"]) == 2    # never a third call
    assert fake_route["seen"][0][0].content == "the task"
    assert fake_route["seen"][1][0].content == "the task\n\n## Your last answer was wrong\n- the reply is wrong"
    fake_route["seen"].clear()
    gateway.ask("replay", "the task", schema={}, check=lambda r: [])
    assert len(fake_route["seen"]) == 1


@pytest.mark.parametrize("stop, said", [("refusal", "refused"), ("max_tokens", "cut off")])
def test_a_refusal_or_a_cut_off_reply_is_an_error_not_a_half_answer(fake_route, stop, said):
    fake_route["stop"] = stop
    with pytest.raises(RuntimeError, match=said):
        gateway.ask("replay", "the task")


def test_every_ask_is_a_real_call_and_nothing_is_saved(fake_route):
    first = gateway.ask("replay", "t", schema={})
    again = gateway.ask("replay", "t", schema={})
    assert first == again == {"text": "the reply"} and len(fake_route["seen"]) == 2
    assert not (config.STATE_DIR / "cache").exists()


def test_one_trace_per_job_and_no_text_in_it(fake_route):
    secret = "THE TASK TEXT THAT MUST NOT LEAVE"
    gateway.ask("learn", secret, schema={}, model="m-1", kind="learn-draft")
    spans = {s.name: s for s in SPANS.get_finished_spans()}
    assert {"lore.ai.job learn-draft", "chat m-1"} <= set(spans)
    assert len({s.context.trace_id for s in spans.values()}) == 1
    chat = spans["chat m-1"].attributes
    assert chat["gen_ai.operation.name"] == "chat" and chat["gen_ai.provider.name"] == "anthropic"
    assert chat["gen_ai.usage.input_tokens"] == 11 and chat["gen_ai.usage.output_tokens"] == 7
    for s in spans.values():
        assert not any(secret in str(v) or "the reply" in str(v) for v in s.attributes.values())


def test_a_prompt_s_fields_must_be_exactly_the_ones_given(tmp_path):
    f = tmp_path / "p.md"
    f.write_text("Do {task} for {who}.\n{\"json\": \"stays\"}")
    assert gateway.prompt(f, task="this", who="Ann") == 'Do this for Ann.\n{"json": "stays"}'
    with pytest.raises(KeyError, match="who"):
        gateway.prompt(f, task="this")
    with pytest.raises(KeyError, match="extra"):
        gateway.prompt(f, task="this", who="Ann", extra="no")
