"""The onboarding agent's steps: research with its citations checked, a new source's files as its sample, drafts that
carry the person's answers, the test load, and approval making the draft the adapter in use. No model is called."""
import json

import pytest
from langchain_core.messages import AIMessage

from lore.collection import adapters
from lore.engine import adapter_builder, gateway, onboarding

ADAPTER = """
source: things
namespace: things
entity_mappings:
  - entity_type: Service
    source_file: services.json
    records: "items[]"
    external_id_field: id
    field_mappings: {name: name, kind: {value: technical}}
"""
FILES = {"services.json": json.dumps({"items": [{"id": "s1", "name": "orders-api"}, {"id": "s2", "name": "cart"}]})}


@pytest.fixture()
def lake_here(tmp_index, monkeypatch):
    """A throwaway local lake, whatever LORE_STORE says: these tests write, and must never reach the real one."""
    from lore import storage
    from lore.storage.local import LocalStore
    monkeypatch.setattr(storage, "_store", LocalStore())
    yield
    for s in [s for s in adapters.SOURCES if adapters.SOURCES[s][0].startswith(adapters.ONBOARDED)]:
        adapters.SOURCES.pop(s)
        adapters.LABELS.pop(s, None)


def test_research_keeps_each_point_and_flags_a_url_the_searches_never_returned(lake_here, monkeypatch):
    src = onboarding.add("Things DB", "an inventory of things")
    onboarding.start(src, "Ann")
    reply = ('```json\n{"summary": "An inventory.", "points": ['
             '{"topic": "items", "point": "id is stable", "sources": ["https://a.example/doc"]},'
             '{"topic": "codes", "point": "state 1 is live", "sources": ["https://made.up/x"]}], "open": ["paging"]}\n```')
    msg = AIMessage(content=[{"type": "web_search_tool_result", "tool_use_id": "t1",
                              "content": [{"type": "web_search_result", "url": "https://a.example/doc", "title": "Doc"}]},
                             {"type": "text", "text": reply}], response_metadata={"stop_reason": "end_turn"})
    seen = {}
    monkeypatch.setattr(gateway, "converse", lambda msgs, model, tools, **k: seen.update(tools=tools) or msg)
    st = onboarding.research(src)
    v = st["research"]["versions"][-1]
    assert seen["tools"][0]["name"] == "web_search"
    assert [p["not_from_search"] for p in v["points"]] == [[], ["https://made.up/x"]]
    assert v["open"] == ["paging"] and v["found"][0]["url"] == "https://a.example/doc"


def test_a_new_source_goes_from_its_files_to_an_approved_adapter_with_the_answers_carried(lake_here, monkeypatch):
    src = onboarding.add("Things DB", "")
    onboarding.start(src, "Ann")
    st = onboarding.current(src)
    st["research"]["versions"].append({"summary": "An inventory.", "points": [], "open": [], "found": []})
    onboarding.save(st)
    onboarding.agree(src, "research")
    st = onboarding.add_files(src, FILES)
    assert st["sample"]["files"] == ["services.json"]
    onboarding.agree(src, "sample")

    tasks = []
    monkeypatch.setattr(adapter_builder, "_call", lambda kind, task, model_name=None: tasks.append(task) or ADAPTER)
    monkeypatch.setattr(gateway, "json_call", lambda *a, **k: {"questions": [
        {"question": "Is every item a technical service?", "why": "kind", "assumed": "yes", "about": "services.json"}]})
    st = onboarding.draft(src)
    assert st["mapping"]["drafts"][0]["questions"][0]["answer"] is None
    st = onboarding.draft(src, {"0": "Yes, all of them."}, "Ids never change.")
    assert "Yes, all of them." in tasks[-1] and "Ids never change." in tasks[-1]

    st = onboarding.agree(src, "mapping")
    assert st["step"] == "test" and st["test"]["report"]["ok"]
    st = onboarding.approve(src, "Ann")
    name = st["approved"]["adapter"]
    assert adapters.latest_adapter(src)[0] == name
    assert adapters.decisions(src)[name] == "approved"
    assert adapters.loads(src)


def test_a_step_opens_only_once_the_one_before_it_is_agreed(lake_here):
    src = onboarding.add("Things DB", "")
    onboarding.start(src)
    with pytest.raises(ValueError):
        onboarding.agree(src, "research")
    with pytest.raises(ValueError):
        onboarding.draft(src)
