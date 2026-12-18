"""The replay-load assistant: a tool loop of its own over the person's tools, with the load's six tools alone in
hand, one conversation per person and incident."""
import pytest

from app.assistant.fake import FakeProvider
from app.assistant.loads import LOAD_TOOLS, LoadTalks, Only
from app.assistant.provider import ToolCall, ToolDef, ToolResult


class Tools:
    """A person's tools as the MCP connection lists them: the load's, core and deferred, and others."""
    def __init__(self):
        self.ran = []

    def tools(self):
        return [ToolDef(name=n, description="", input_schema={}, loading="deferred" if n != "explore_search_entities" else "core")
                for n in LOAD_TOOLS + ("admin_delete_graph", "review_approve_match")]

    def run(self, call):
        self.ran.append(call.name)
        return ToolResult(call_id=call.id, content="{}")

    def who(self):
        return "dev-reviewer"


def test_the_talk_holds_the_loads_tools_alone_all_in_hand_and_refuses_the_rest():
    inner = Tools()
    only = Only(inner)
    assert sorted(t.name for t in only.tools()) == sorted(LOAD_TOOLS)
    assert all(t.loading == "core" for t in only.tools()) and only.who() == "dev-reviewer"
    assert only.run(ToolCall("c1", "incident_get_load", {"number": "INC0010001"})).content == "{}"
    out = only.run(ToolCall("c2", "admin_delete_graph", {}))
    assert out.is_error and inner.ran == ["incident_get_load"]


def test_one_conversation_per_person_and_incident_with_the_prompt_and_the_number_as_its_system_text():
    talks = LoadTalks(FakeProvider(), system="You load one replay.")
    a, conv = talks.talk(Tools(), "INC0010001", owner="dev-reviewer")
    assert conv == "load:dev-reviewer:INC0010001"
    assert a.system == "You load one replay.\n\nThe load on the canvas is of incident INC0010001."
    assert talks.talk(Tools(), "INC0010001", owner="dev-reviewer")[0] is a           # the same person and incident
    assert talks.talk(Tools(), "INC0010002", owner="dev-reviewer")[0] is not a       # another incident
    assert talks.talk(Tools(), "INC0010001", owner="dev-admin")[0] is not a          # another person
    reply = a.run(conv, "go")
    assert reply.text == "Fake model. You said: go"
    with pytest.raises(ValueError):
        talks.talk(Tools(), "not-a-number", owner="dev-reviewer")
