"""explore_get_about: what Lore is, in words; every role may read it, no number and nothing from a store is on it."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.services.about import DELIVERS, HEADLINE, KINDS
from app.shared.context import RequestContext
from app.wiring import build_registry


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def test_the_page_is_words_only_and_the_same_whatever_the_stores_hold():
    lake = InMemoryObjectStore(read_only=False)
    lake.put("servicenow/incidents/INC0010001.json", b"{}")
    empty = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())
    full = Dispatcher(build_registry(lake, InMemoryObjectStore()), InMemoryAuditSink())
    out = empty.run(viewer(), "explore_get_about", {})
    assert out == full.run(viewer(), "explore_get_about", {})
    assert out["headline"] == HEADLINE and out["delivers"] == DELIVERS and len(DELIVERS) == 5
    assert [k["kind"] for k in out["kinds"]] == [k for k, _ in KINDS]
    assert "Infrastructure as code" in [k["kind"] for k in out["kinds"]] and "Service catalogue" in [k["kind"] for k in out["kinds"]]
    assert [h["what"] for h in out["holds"]] == ["Systems and services", "Teams and people", "Incidents", "Runbooks", "Lessons"]
    assert out["decides"].startswith("The assistant finds and proposes")
    assert not any(isinstance(v, (int, float)) for v in out.values()), "no number on the page"
