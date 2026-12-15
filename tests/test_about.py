"""explore_get_about: what Lore is, in words; every role may read it, and no number is on it."""
from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.services.about import ASKS, HEADLINE, KINDS
from app.shared.context import RequestContext
from app.wiring import build_registry


def viewer():
    return RequestContext(user_id="v", roles=("viewer",), client_id="c", channel="t")


def test_the_page_is_words_only_and_the_same_with_an_empty_lake():
    d = Dispatcher(build_registry(InMemoryObjectStore(read_only=True), InMemoryObjectStore()), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_about", {})
    assert out["headline"] == HEADLINE and out["asks"] == ASKS and out["here"] == []
    assert [k["kind"] for k in out["kinds"]] == [k for k, _, _ in KINDS]
    assert [h["what"] for h in out["holds"]] == ["Systems and services", "Teams and people", "Incidents", "Runbooks", "Lessons"]
    assert out["decides"].startswith("The assistant finds and proposes")
    assert not any(isinstance(v, (int, float)) for v in out.values()), "no number on the page"


def test_the_sources_here_are_the_lakes_by_their_plain_names_and_an_unknown_one_keeps_its_own():
    lake = InMemoryObjectStore(read_only=False)
    lake.put("servicenow/incidents/INC0010001.json", b"{}")
    lake.put("workday/workers/w1.json", b"{}")
    lake.put("backstage/catalog/c.json", b"{}")
    lake.put("homegrown/things/t.json", b"{}")
    d = Dispatcher(build_registry(lake, InMemoryObjectStore()), InMemoryAuditSink())
    out = d.run(viewer(), "explore_get_about", {})
    assert out["here"] == ["Backstage", "homegrown", "ServiceNow", "Workday"]
    assert all(name in {n for _, _, names in KINDS for n in names} for name in ("servicenow", "workday", "backstage"))
