"""explore_get_guide: Lore's manual, one page per job, each with the person's text and the assistant's steps."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.guides import GUIDES
from app.shared.context import RequestContext
from app.wiring import build_registry

PAGES = ["getting started", "load a source", "map a dataset", "ask about the estate", "judge matches", "confirm and correct",
         "incidents and replays", "reset"]


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def stack():
    return Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())


def test_with_no_page_named_the_manual_is_listed_in_order_with_when_each_page_applies():
    out = stack().run(viewer(), "explore_get_guide", {})
    assert [p["process"] for p in out["processes"]] == PAGES
    assert all(p["when"] and p["title"] for p in out["processes"]) and out["guide"] is None


def test_every_step_names_a_registered_tool_or_a_person_and_a_role_and_the_orders_run_from_one():
    d = stack()
    names = {op.name for op in d.registry.all()}
    for process, guide in GUIDES.items():
        out = d.run(viewer(), "explore_get_guide", {"process": process})["guide"]
        assert out["process"] == process and out["when"] and out["title"] and out["intro"]
        assert [s["order"] for s in out["steps"]] == list(range(1, len(out["steps"]) + 1))
        for s in out["steps"]:
            assert s["by"] in ("administrator", "reviewer", "editor", "viewer"), (process, s["order"])
            assert s["tool"] in names or (s["tool"] == "" and s["stop"]), (process, s["order"], s["tool"])


def test_the_pages_stop_where_a_person_acts():
    d = stack()
    steps = lambda p: d.run(viewer(), "explore_get_guide", {"process": p})["guide"]["steps"]   # noqa: E731
    load = steps("load a source")
    assert [s["tool"] for s in load] == ["explore_list_inventory"] and load[0]["stop"].startswith("Always")   # the load is the person's click
    mapped = steps("map a dataset")
    assert [s["tool"] for s in mapped] == ["explore_list_inventory"] and mapped[0]["stop"].startswith("Always")   # the job maps, a person approves
    match = steps("judge matches")
    assert match[1]["tool"] == "review_propose_match" and match[1]["stop"] and match[-1]["tool"] == ""
    confirm = steps("confirm and correct")
    assert all(s["stop"] for s in confirm if s["tool"].startswith("maintain_")) and confirm[2]["tool"] == ""
    replay = steps("incidents and replays")
    assert replay[-1]["tool"] == "" and replay[-1]["by"] == "reviewer" and "Approve or reject" in replay[-1]["does"]
    reset = steps("reset")
    assert reset[0]["tool"] == "admin_get_workspace" and all(s["stop"] for s in reset[1:4])
    assert steps("getting started") == [] and all(not s["stop"] for s in steps("ask about the estate"))


def test_a_page_lore_does_not_have_is_refused_by_the_schema():
    import pytest
    from app.shared.errors import InvalidInput
    with pytest.raises(InvalidInput):
        stack().run(viewer(), "explore_get_guide", {"process": "fly to the moon"})


def test_every_page_reads_as_a_manual_page_with_no_tool_name_in_the_persons_text():
    d = stack()
    names = {op.name for op in d.registry.all()}
    for process in GUIDES:
        g = d.run(viewer(), "explore_get_guide", {"process": process})["guide"]
        assert len(g["sections"]) >= 3
        assert any(s["title"] == "Prerequisites" for s in g["sections"]) or process == "getting started"
        text = [g["title"], g["intro"], g["when"]]
        for s in g["sections"]:
            assert s["title"] and (s["columns"] or s["items"] or s["text"]), (process, s["title"])
            if s["columns"]:
                assert s["rows"] and all(len(r) + (1 if s["numbered"] else 0) == len(s["columns"]) for r in s["rows"]), (process, s["title"])
            if s["numbered"]:
                assert s["columns"] == ["Step", "You", "Assistant"], (process, s["title"])
            text += [s["title"], s["text"], s["after"], *s["items"], *(c for r in s["rows"] for c in r)]
        joined = " ".join(text)
        assert not any(n in joined for n in names), process
