"""explore_get_guide: Lore's processes as ordered steps, each a registered tool or a person's act."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.guides import GUIDES
from app.shared.context import RequestContext
from app.wiring import build_registry


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def stack():
    return Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())


def test_with_no_process_named_the_guides_are_listed_with_when_each_applies():
    out = stack().run(viewer(), "explore_get_guide", {})
    assert [p["process"] for p in out["processes"]] == ["ingest", "replay an incident", "reset the demo"]
    assert all(p["when"] for p in out["processes"]) and out["guide"] is None


def test_every_step_names_a_registered_tool_or_a_person_and_a_role_and_the_orders_run_from_one():
    d = stack()
    names = {op.name for op in d.registry.all()}
    for process, guide in GUIDES.items():
        out = d.run(viewer(), "explore_get_guide", {"process": process})["guide"]
        assert out["process"] == process and out["when"] and out["ends"]
        assert [s["order"] for s in out["steps"]] == list(range(1, len(out["steps"]) + 1))
        for s in out["steps"]:
            assert s["by"] in ("administrator", "reviewer", "editor", "viewer"), (process, s["order"])
            assert s["tool"] in names or (s["tool"] == "" and s["stop"]), (process, s["order"], s["tool"])


def test_the_three_guides_stop_where_a_person_acts():
    d = stack()
    onboard = d.run(viewer(), "explore_get_guide", {"process": "ingest"})["guide"]["steps"]
    assert onboard[4]["tool"] == "mapping_get_draft" and "update" in onboard[4]["stop"]
    assert onboard[7]["tool"] == "mapping_preview_draft" and "Approval" in onboard[7]["stop"]
    replay = d.run(viewer(), "explore_get_guide", {"process": "replay an incident"})["guide"]["steps"]
    assert replay[-1]["tool"] == "" and replay[-1]["by"] == "reviewer" and "Approve or reject" in replay[-1]["does"]
    reset = d.run(viewer(), "explore_get_guide", {"process": "reset the demo"})["guide"]["steps"]
    assert reset[0]["tool"] == "admin_get_workspace" and all(s["stop"] for s in reset[1:4])


def test_a_process_lore_does_not_have_is_refused_by_the_schema():
    import pytest
    from app.shared.errors import InvalidInput
    with pytest.raises(InvalidInput):
        stack().run(viewer(), "explore_get_guide", {"process": "fly to the moon"})


def test_every_guide_has_the_persons_text_in_their_words_and_no_tool_name_in_it():
    d = stack()
    names = {op.name for op in d.registry.all()}
    for process in GUIDES:
        g = d.run(viewer(), "explore_get_guide", {"process": process})["guide"]
        assert len(g["sections"]) >= 3 and g["helps"]
        for section in g["sections"]:
            assert section["title"] and section["asks"]
            for ask in section["asks"]:
                assert ask["happens"]
                text = ask["say"] + " " + ask["happens"] + " " + g["helps"]
                assert not any(n in text for n in names), (process, section["title"], ask["say"])
