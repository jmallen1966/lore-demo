from app.assistant.conversation import InMemoryConversationStore
from app.assistant.fake import FakeProvider
from app.assistant.loop import CANVAS_NOTE, Assistant, NoTools, tool_map
from app.assistant.provider import ModelReply, ToolCall, ToolDef, ToolResult


def text_reply(text):
    return ModelReply(text=text, tool_calls=[], stop_reason="end_turn", blocks=[{"type": "text", "text": text}])


def tool_reply(name):
    return ModelReply(text="", tool_calls=[ToolCall("c1", name, {})], stop_reason="tool_use",
                      blocks=[{"type": "tool_use", "id": "c1", "name": name, "input": {}}])


def test_the_turns_usage_is_summed_over_its_calls():
    provider = FakeProvider([
        ModelReply(text="", tool_calls=[ToolCall("c1", "nope_get_thing", {})], stop_reason="tool_use", blocks=[],
                   usage={"input": 100, "output": 10, "cache_read": 80, "cache_written": 20}),
        ModelReply(text="done", tool_calls=[], stop_reason="end_turn", blocks=[], usage={"input": 120, "output": 5, "cache_read": 100}),
    ])
    reply = Assistant(provider, InMemoryConversationStore()).run("c", "hi")
    assert reply.usage == {"calls": 2, "input": 220, "output": 15, "cache_read": 180, "cache_written": 20, "cleared": 0, "searches": 0, "led": 0}
    assert reply.to_dict()["usage"]["calls"] == 2


def test_plain_reply_is_stored_and_returned():
    store = InMemoryConversationStore()
    a = Assistant(FakeProvider([text_reply("hello")]), store)
    reply = a.run("conv1", "hi")
    assert reply.text == "hello" and reply.trace == []
    assert [m.role for m in store.load("conv1")] == ["user", "assistant"]


def test_history_is_sent_back_on_the_next_turn():
    provider = FakeProvider()
    a = Assistant(provider, InMemoryConversationStore())
    a.run("conv1", "first")
    a.run("conv1", "second")
    sent = provider.calls[1][0]
    assert [m.role for m in sent] == ["user", "assistant", "user"]
    assert sent[0].text == "first" and sent[2].text == "second"


def test_unknown_tool_gets_an_error_result_and_the_loop_continues():
    provider = FakeProvider([tool_reply("explore_get_entity"), text_reply("done")])
    a = Assistant(provider, InMemoryConversationStore(), NoTools())
    reply = a.run("conv1", "look up e1")
    assert reply.text == "done"
    assert reply.trace[0]["tool"] == "explore_get_entity" and reply.trace[0]["error"] is True
    follow = provider.calls[1][0][-1]
    assert follow.tool_results[0].is_error and "explore_get_entity" in follow.tool_results[0].content


def test_iteration_cap_stops_a_loop_that_keeps_calling_tools():
    provider = FakeProvider([tool_reply("x")] * 3)       # then the fake echoes
    a = Assistant(provider, InMemoryConversationStore(), max_iterations=3)
    reply = a.run("conv1", "go")
    assert len(provider.calls) == 4                        # three rounds, then one last call with no tools
    assert provider.calls[-1][1] == [] and reply.text.startswith("Fake model. You said: Stop here.")
    assert reply.trace[-1] == {"event": "iteration_cap", "cap": 3}


class OneReadTool:
    def tools(self):
        return [ToolDef("explore_get_entity", "d", {"type": "object"}, kind="read", display_hint="entity"),
                ToolDef("maintain_update_entity", "d", {"type": "object"}, kind="write", display_hint="entity")]

    def run(self, call):
        return ToolResult(call.id, "{}", is_error=call.name == "explore_get_missing")


def test_each_successful_read_becomes_a_view_reference_not_data():
    script = [ModelReply(text="", stop_reason="tool_use", blocks=[],
                         tool_calls=[ToolCall("c1", "explore_get_entity", {"entity_id": "e1"}),
                                     ToolCall("c2", "maintain_update_entity", {"entity_id": "e1"}),
                                     ToolCall("c3", "explore_get_missing", {})]),
              text_reply("done")]
    reply = Assistant(FakeProvider(script), InMemoryConversationStore(), OneReadTool()).run("c", "go")
    assert reply.views == [{"kind": "entity", "operation": "explore_get_entity", "arguments": {"entity_id": "e1"}}]


def test_a_write_shows_through_the_matching_read_when_its_result_names_the_id():
    class Runner:
        def tools(self):
            return [ToolDef("x_create_thing", "", {"type": "object"}, kind="write", display_hint="thing"),
                    ToolDef("x_get_thing", "", {"type": "object", "properties": {"thing_id": {"type": "string"}},
                                                "required": ["thing_id"]}, kind="read", display_hint="thing"),
                    ToolDef("x_run_job", "", {"type": "object"}, kind="write")]

        def run(self, call):
            return ToolResult(call.id, '{"thing_id": "t1", "status": "draft"}' if call.name == "x_create_thing"
                              else '{"ok": true}')

    provider = FakeProvider([tool_reply("x_create_thing"), tool_reply("x_run_job"), text_reply("done")])
    reply = Assistant(provider, InMemoryConversationStore(), Runner()).run("conv1", "make a thing")
    assert reply.views == [{"kind": "thing", "operation": "x_get_thing", "arguments": {"thing_id": "t1"}}]


def test_a_write_without_a_get_of_its_own_shows_through_its_groups_read_with_the_same_hint():
    class Runner:
        def tools(self):
            return [ToolDef("x_delete_things", "", {"type": "object"}, kind="write", display_hint="store"),
                    ToolDef("x_get_store", "", {"type": "object", "properties": {"source": {"type": "string"}}},
                            kind="read", display_hint="store"),
                    ToolDef("y_get_store", "", {"type": "object"}, kind="read", display_hint="store")]

        def run(self, call):
            return ToolResult(call.id, '{"source": "s1", "deleted": 3}')

    reply = Assistant(FakeProvider([tool_reply("x_delete_things"), text_reply("done")]), InMemoryConversationStore(),
                      Runner()).run("conv1", "reset s1")
    assert reply.views == [{"kind": "store", "operation": "x_get_store", "arguments": {"source": "s1"}}]


def test_each_tool_step_is_announced_as_it_starts_and_ends():
    class Runner:
        def tools(self):
            return [ToolDef("x_get_thing", "", {"type": "object"})]

        def run(self, call):
            return ToolResult(call.id, "{}")

    heard = []
    provider = FakeProvider([tool_reply("x_get_thing"), text_reply("done")])
    Assistant(provider, InMemoryConversationStore(), Runner()).run("conv1", "go", on_event=heard.append)
    assert heard[0] == {"event": "step", "tool": "x_get_thing", "status": "started"}
    assert heard[1]["status"] == "done" and heard[1]["error"] is False and "ms" in heard[1]
    assert len(heard) == 2 and all("arguments" not in e for e in heard)


class ReadAndDelete:
    def tools(self):
        return [ToolDef("explore_get_entity", "d", {"type": "object"}, kind="read", display_hint="entity"),
                ToolDef("admin_delete_graph", "d", {"type": "object"}, kind="write"),
                ToolDef("explore_get_missing", "d", {"type": "object"}, kind="read")]

    def run(self, call):
        if call.name == "admin_delete_graph":
            return ToolResult(call.id, '{"pending_action": "p1", "operation": "admin_delete_graph", "title": "Empty the graph"}')
        return ToolResult(call.id, "{}", is_error=call.name == "explore_get_missing")


def results_sent_after(provider):
    return {r.call_id: r for r in provider.calls[1][0][-1].tool_results}


def test_a_shown_result_carries_the_canvas_note_and_a_pending_one_says_the_person_decides():
    script = [ModelReply(text="", stop_reason="tool_use", blocks=[],
                         tool_calls=[ToolCall("c1", "explore_get_entity", {"entity_id": "e1"}),
                                     ToolCall("c2", "admin_delete_graph", {}),
                                     ToolCall("c3", "explore_get_missing", {})]),
              text_reply("done")]
    provider = FakeProvider(script)
    reply = Assistant(provider, InMemoryConversationStore(), ReadAndDelete()).run("c", "go")
    sent = results_sent_after(provider)
    assert sent["c1"].content.startswith(f"<lore>{CANVAS_NOTE}</lore>\n\n{{}}")      # the note tagged, then the data
    assert "pending: nothing has changed yet" in sent["c2"].content and "decision on the canvas" in sent["c2"].content
    assert sent["c2"].content.startswith("<lore>") and "</lore>\n\n" in sent["c2"].content
    assert sent["c2"].content.endswith('"title": "Empty the graph"}')
    assert sent["c3"].content == "{}" and sent["c3"].is_error         # an error gets no note
    assert reply.actions[0]["id"] == "p1"


def test_without_a_canvas_nothing_is_said_to_be_shown():
    script = [ModelReply(text="", stop_reason="tool_use", blocks=[],
                         tool_calls=[ToolCall("c1", "explore_get_entity", {"entity_id": "e1"}),
                                     ToolCall("c2", "admin_delete_graph", {})]),
              text_reply("done")]
    provider = FakeProvider(script)
    Assistant(provider, InMemoryConversationStore(), ReadAndDelete(), canvas=False).run("c", "go")
    sent = results_sent_after(provider)
    assert sent["c1"].content == "{}"
    assert sent["c2"].content.startswith("<lore>This action is pending") and "canvas" not in sent["c2"].content


def test_the_prompt_ends_with_one_line_per_group_the_caller_has_a_tool_in_in_registry_order():
    class Runner:
        def tools(self):
            return [ToolDef("admin_delete_graph", "", {"type": "object"}, kind="write", loading="deferred",
                            group="Reset", group_about="Empty the workspace or the graph", group_order=10),
                    ToolDef("explore_get_entity", "", {"type": "object"}, group="Explore",
                            group_about="Find and understand what is in the graph", group_order=0),
                    ToolDef("explore_search_entities", "", {"type": "object"}, group="Explore",
                            group_about="Find and understand what is in the graph", group_order=0)]

        def run(self, call):
            return ToolResult(call.id, "{}")

    provider = FakeProvider([text_reply("ok")])
    Assistant(provider, InMemoryConversationStore(), Runner(), system="You are Lore's assistant.").run("c", "hi")
    assert provider.calls[0][2] == ("You are Lore's assistant.\n\nYour tools, by group; those not in your list are "
                                    "found by tool search. Explore: find and understand what is in the graph; "
                                    "Reset: empty the workspace or the graph.")
    assert tool_map([ToolDef("x_get_thing", "", {"type": "object"})]) == ""      # no groups, no map


def test_without_tools_the_prompt_is_sent_as_it_is():
    provider = FakeProvider([text_reply("ok")])
    Assistant(provider, InMemoryConversationStore(), NoTools(), system="S").run("c", "hi")
    assert provider.calls[0][2] == "S"


class CountingTools(OneReadTool):
    listed = 0

    def tools(self):
        self.listed += 1
        return super().tools()


def test_the_tool_list_is_fetched_once_per_turn():
    provider = FakeProvider([tool_reply("explore_get_entity"), tool_reply("explore_get_entity"), text_reply("done")])
    runner = CountingTools()
    Assistant(provider, InMemoryConversationStore(), runner).run("c", "go")
    assert len(provider.calls) == 3 and runner.listed == 1


def test_at_the_cap_the_last_call_carries_the_tools_and_a_call_made_there_is_answered_as_not_run():
    provider = FakeProvider([tool_reply("explore_get_entity")] * 4)      # the model never stops asking
    store = InMemoryConversationStore()
    reply = Assistant(provider, store, OneReadTool(), max_iterations=3).run("c", "go")
    assert len(provider.calls) == 4
    assert [t.name for t in provider.calls[-1][1]] == ["explore_get_entity", "maintain_update_entity"]   # tools sent
    last = store.load("c")[-1]
    assert last.tool_results and last.tool_results[0].is_error and "Not run" in last.tool_results[0].content
    assert reply.text.startswith("I stopped after 3 rounds")


def test_a_reply_cut_off_mid_call_leaves_no_call_unanswered_so_the_conversation_goes_on():
    cut = ModelReply(text="Let me look", tool_calls=[ToolCall("c1", "explore_get_entity", {})], stop_reason="max_tokens",
                     blocks=[{"type": "text", "text": "Let me look"}, {"type": "tool_use", "id": "c1", "name": "explore_get_entity", "input": {}}])
    provider = FakeProvider([cut])
    store = InMemoryConversationStore()
    a = Assistant(provider, store, OneReadTool())
    first = a.run("c", "go")
    assert first.text == "Let me look" and first.trace == [{"event": "max_tokens"}]
    answered = store.load("c")[-1]
    assert answered.tool_results[0].call_id == "c1" and answered.tool_results[0].is_error
    second = a.run("c", "and then?")                                       # the next turn sends a consistent history
    sent = provider.calls[-1][0]
    assert sent[-3].blocks[-1]["type"] == "tool_use" and sent[-2].tool_results[0].call_id == "c1"
    assert second.text == "Fake model. You said: and then?"


def test_the_trace_records_each_search_and_how_every_called_tool_came_to_hand():
    class Runner:
        def tools(self):
            return [ToolDef("explore_get_entity", "d", {"type": "object"}, loading="core"),
                    ToolDef("admin_get_workspace", "d", {"type": "object"}, loading="deferred"),
                    ToolDef("admin_get_trust", "d", {"type": "object"}, loading="deferred")]

        def run(self, call):
            return ToolResult(call.id, "{}")

    searched = ModelReply(text="", stop_reason="tool_use", usage={"input": 1, "output": 1},
                          tool_calls=[ToolCall("c1", "admin_get_workspace", {}), ToolCall("c2", "explore_get_entity", {}),
                                      ToolCall("c3", "admin_get_trust", {})],
                          blocks=[{"type": "tool_use", "id": "c1", "name": "admin_get_workspace", "input": {}}],
                          searches=[{"query": "what the workspace holds", "limit": None,
                                     "found": ["admin_get_workspace", "admin_delete_graph"], "error": ""}])
    reply = Assistant(FakeProvider([searched, text_reply("done")]), InMemoryConversationStore(), Runner()).run("c", "go")
    assert reply.trace[0] == {"event": "search", "query_chars": len("what the workspace holds"),
                              "found": ["admin_get_workspace", "admin_delete_graph"]}      # a length and names, never the query
    assert [(t["tool"], t["how"]) for t in reply.trace if "tool" in t] == [
        ("admin_get_workspace", "searched"), ("explore_get_entity", "core"), ("admin_get_trust", "unsearched")]
    assert reply.usage["searches"] == 1
    # a reply with no searches adds nothing to the trace and counts none
    reply = Assistant(FakeProvider([text_reply("hi")]), InMemoryConversationStore(), Runner()).run("c2", "go")
    assert reply.trace == [] and reply.usage["searches"] == 0


def test_a_result_leads_to_its_next_tools_which_are_put_in_hand_by_reference_once_and_marked_led():
    class Runner:
        def tools(self):
            return [ToolDef("explore_get_guide", "d", {"type": "object"}, loading="core", leads_to=("admin_get_workspace",)),
                    ToolDef("explore_get_status", "d", {"type": "object"}, loading="core"),
                    ToolDef("admin_get_workspace", "d", {"type": "object"}, loading="deferred", leads_to=("admin_delete_graph",)),
                    ToolDef("admin_delete_graph", "d", {"type": "object"}, loading="deferred")]

        def run(self, call):
            if call.name == "explore_get_guide":        # a result may carry what it leads to: the guide's steps, per process
                return ToolResult(call.id, '{"leads_to": ["explore_get_status", "mapping_approve_draft", "admin_delete_graph", "admin_get_workspace"]}')
            return ToolResult(call.id, "{}")

    def call(i, name):
        return ModelReply(text="", stop_reason="tool_use", usage={"input": 1, "output": 1}, tool_calls=[ToolCall(i, name, {})],
                          blocks=[{"type": "tool_use", "id": i, "name": name, "input": {}}])
    store = InMemoryConversationStore()
    provider = FakeProvider([call("c1", "explore_get_guide"), call("c2", "admin_get_workspace"), call("c3", "admin_delete_graph"), text_reply("done")])
    reply = Assistant(provider, store, Runner()).run("c", "reset")
    # declared and result-carried names together: the core one is in hand already, the one not in the list is not theirs, so two go
    led = [t for t in reply.trace if t.get("event") == "led"]
    assert led == [{"event": "led", "after": ["explore_get_guide"], "tools": ["admin_get_workspace", "admin_delete_graph"]}]
    assert [(t["tool"], t["how"]) for t in reply.trace if "tool" in t] == [
        ("explore_get_guide", "core"), ("admin_get_workspace", "led"), ("admin_delete_graph", "led")]
    assert reply.usage["led"] == 2
    # the addition is a system message in the conversation, right after the results it follows, and the provider saw it
    history = store.load("c")
    system = [m for m in history if m.role == "system"]
    assert len(system) == 1 and system[0].tool_additions == ("admin_get_workspace", "admin_delete_graph")
    assert history[history.index(system[0]) - 1].tool_results is not None
    assert any(m.role == "system" for m in provider.calls[1][0])
    # a later turn in the same conversation does not load them again
    provider = FakeProvider([call("c4", "admin_get_workspace"), text_reply("again")])
    reply = Assistant(provider, store, Runner()).run("c", "once more")
    assert not [t for t in reply.trace if t.get("event") == "led"] and reply.usage["led"] == 0
    assert [t["how"] for t in reply.trace if "tool" in t] == ["led"]


def test_an_empty_reply_after_a_shown_result_passes_through_as_the_assistants_silence():
    """The page is the answer (2026-12-18): a model that ends its turn with no text after a shown read is passed
    through as an empty reply, and the panel draws no bubble for it; nothing is put in its mouth."""
    script = [ModelReply(text="", stop_reason="tool_use", blocks=[],
                         tool_calls=[ToolCall("c1", "explore_get_entity", {"entity_id": "e1"})]),
              text_reply("")]
    provider = FakeProvider(script)
    reply = Assistant(provider, InMemoryConversationStore(), ReadAndDelete()).run("c", "list my inventory")
    assert reply.text == "" and [v["operation"] for v in reply.views] == ["explore_get_entity"]
