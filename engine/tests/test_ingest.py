"""Ingest's pull: a date range from the source into the landing zone, as-is, never duplicated; then each incident's
graph, replay, and statement with its vector, indexed for the similarity search."""
import json
import re

import pytest

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import incident_graph
from lore.storage import graph, lake
from lore.storage import set_store
from lore.storage.local import LocalStore


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("LORE_GRAPH_FAKE", "1")
    graph.set_graph(None)
    set_store(LocalStore(config.RECORDS_DIR))
    for src in (servicenow, itsi, pagerduty, slack):
        src.seed()
    yield
    set_store(None)


def fake_graph(n: str) -> dict:
    """A small incident graph: a Trigger ON one service, a second service with a Signal on an IF edge, and a third
    only checked (ruled out)."""
    node = lambda i, t, **p: {"id": i, "type": t, **p, "basis": "recorded", "suggested": [], "sources": ["ticket.json"]}
    edge = lambda t, a, b, **p: {"type": t, "from": a, "to": b, **p, "basis": "recorded", "sources": ["ticket.json"]}
    return {"incident": n, "nodes": [
        node("trg", "Trigger", short_description=f"a trigger of {n}"),
        node("api", "Service", name="the api", service_type="tech"), node("db", "Service", name="the db", service_type="infra"),
        node("job", "Service", name="the job", service_type="job"),
        node("lat", "Signal", name="latency", kind="kpi", title="Latency", unit="ms", thresholds=[]),
        node("run", "Signal", name="run_state", kind="state", title="Run state", unit="", thresholds=[]),
        node("fo", "Action", name="Fail over", caveats=[], outcome="resolved")],
        "edges": [edge("ON", "trg", "api"), edge("CHECK", "trg", "db"), edge("CHECK", "trg", "job"),
                  edge("HAS", "db", "lat"), edge("HAS", "job", "run"), edge("IF", "lat", "fo", condition="critical")],
        "unplaced": []}


def _stub(monkeypatch, summary_fail=()):
    """The graph and replay calls stubbed. An incident in `summary_fail` fails its graph, as a model that is down
    would. Returns the calls made, by kind."""
    monkeypatch.setenv("LORE_EMBED_FAKE", "1")
    calls: list[str] = []

    def call(kind, model, task):
        n = re.search(r'"number": "(INC\d+)"', task).group(1)
        if n in summary_fail:
            raise RuntimeError("model down")
        calls.append(kind)
        return json.dumps(fake_graph(n)) if kind == "incident-graph" else f"# {n}\n\nIt happened."
    monkeypatch.setattr(incident_graph, "_call", call)
    return calls


def test_find_copies_nothing(local_lake):
    found = ingest.find("servicenow", "2026-06-01")
    assert len(found) == 18 and {t["status"] for t in found} == {"new"} and lake.keys(ingest.INCIDENTS) == []


def test_pull_copies_as_is_and_ends_with_the_replay(local_lake, monkeypatch):
    _stub(monkeypatch)
    working = [t["number"] for t in ingest.find("servicenow", "2026-06-01") if t["opened_at"] < "2026-09"]
    r = ingest.pull("servicenow", "2026-06-01", working)
    assert len(r["new"]) == 12 and len(r["not_selected"]) == 6 and not r["failed"]
    rec = json.loads(lake.get(ingest.key("INC0010004")))
    src = servicenow.get_incident("INC0010004")
    assert rec == src                                                       # the ticket, exactly as pulled
    assert lake.get(ingest.key("INC0010004", "replay.md")) == "# INC0010004\n\nIt happened.\n"   # the replay, last
    assert [t["number"] for t in ingest.tickets()] == working               # the batch


def test_pull_again_brings_only_new_and_updated_and_keeps_fingerprints(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    ingest.pull("servicenow", "2026-09-01")
    src = servicenow.get_incident("INC0010014")
    src["sys_updated_on"] = "2026-10-20T09:00:00-04:00"
    src["work_notes"].append({"at": src["sys_updated_on"], "by": "Ravi", "text": "Storage provider ticket closed."})
    lake.put(f"{servicenow.PREFIX}INC0010014.json", json.dumps(src))
    r = ingest.pull("servicenow", "2026-06-01")
    assert r["updated"] == ["INC0010014"] and len(r["new"]) == 12 and len(r["unchanged"]) == 5
    assert json.loads(lake.get(ingest.key("INC0010014")))["work_notes"][-1]["text"].startswith("Storage")
    assert ingest.batch()["numbers"] == r["new"] + r["updated"]


def test_a_missing_from_date_is_refused(local_lake):
    with pytest.raises(ValueError):
        ingest.find("servicenow", "")


def test_the_pull_follows_the_links_into_the_incident_folder(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    ticket = json.loads(lake.get(ingest.key("INC0010004")))
    ep = json.loads(lake.get(ingest.key("INC0010004", "itsi.json")))
    page = json.loads(lake.get(ingest.key("INC0010004", "pagerduty.json")))
    ch = json.loads(lake.get(ingest.key("INC0010004", "slack.json")))
    assert ep["episode_id"] == ticket["correlation_id"]
    assert page["id"] == ticket["pagerduty_incident"]["id"]
    assert ch["channel"]["id"] == page["conference_bridge"]["slack_channel"]["id"]
    man = json.loads(lake.get(ingest.key("INC0010004", "pull.json")))
    assert [x["record"] for x in man["links"] if x["found"]] == ["itsi", "pagerduty", "slack"]
    assert ingest.tickets()[0]["holds"] == ["ticket", "itsi", "pagerduty", "slack"]


def test_a_link_that_cannot_be_followed_is_recorded_not_fatal(local_lake, monkeypatch):
    _stub(monkeypatch)
    src = servicenow.get_incident("INC0010004")
    del src["pagerduty_incident"]
    lake.put(f"{servicenow.PREFIX}INC0010004.json", json.dumps(src))
    r = ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    assert r["new"] == ["INC0010004"] and r["unlinked"] == ["INC0010004: pagerduty, slack"]
    row = ingest.tickets()[0]
    assert row["holds"] == ["ticket", "itsi"] and row["missing"] == ["pagerduty", "slack"]


def test_each_record_is_stamped_with_its_data_date_by_its_writer(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-06-20", ["INC0010004"])
    ticket = json.loads(lake.get(ingest.key("INC0010004")))
    assert lake.data_date(ingest.key("INC0010004")) == ticket["opened_at"]
    ep = json.loads(lake.get(ingest.key("INC0010004", "itsi.json")))
    assert lake.data_date(ingest.key("INC0010004", "itsi.json")) == ep["first_event_time"]
    assert lake.data_date(ingest.key("INC0010004", "pull.json")) is None      # ingest's own record
    assert lake.list_dir("incidents/INC0010004/")["folders"] == ["incidents/INC0010004/inputs/",
                                                                "incidents/INC0010004/replay/"]
    listing = lake.list_dir("incidents/INC0010004/inputs/")
    assert [f["key"].rsplit("/", 1)[-1] for f in listing["files"]] == \
        ["itsi.json", "pagerduty.json", "pull.json", "slack.json", "ticket.json"]   # as pulled, and the pull's record
    made = lake.list_dir("incidents/INC0010004/replay/")
    assert [f["key"].rsplit("/", 1)[-1] for f in made["files"]] == ["replay.md"]
    assert not lake.keys("incidents/INC0010004/extracts/")                       # the steps are not kept
    assert {f["key"].rsplit("/", 1)[-1]: f["data_date"] for f in listing["files"]}["ticket.json"] == ticket["opened_at"]


def test_remove_deletes_chosen_incidents_whole_and_updates_the_batch(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-09-20")                      # INC0010016, 17, 18
    assert [r["number"] for r in ingest.ingested()] == ["INC0010016", "INC0010017", "INC0010018"]
    assert ingest.remove(["INC0010017"]) == {"removed": ["INC0010017"], "graph_errors": []}
    assert lake.keys("incidents/INC0010017/") == []
    assert [r["number"] for r in ingest.ingested()] == ["INC0010016", "INC0010018"]
    assert ingest.batch()["numbers"] == ["INC0010016", "INC0010018"]
    assert len(lake.keys(servicenow.PREFIX)) == 18                # the source is untouched
    assert {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-09-20")}["INC0010017"] == "new"
    with pytest.raises(ValueError):
        ingest.remove(["../sources"])


def test_removing_every_incident_of_the_batch_forgets_it(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")                      # INC0010017, 18
    ingest.remove(["INC0010017", "INC0010018"])
    assert ingest.batch() == {"pulled_at": None, "from": None, "numbers": []} and ingest.ingested() == []


def test_the_pull_makes_each_incident_s_replay_from_its_records_only(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["unsummarized"] == [] and r["unindexed"] == []
    assert calls == ["incident-replay"] * len(r["new"])                              # one call each, no graph
    for n in r["new"]:
        assert lake.get(ingest.key(n, "replay.md")) == f"# {n}\n\nIt happened.\n"
        assert lake.get(ingest.key(n, "graph.json")) is None and ingest.fingerprint(n) == {}
    assert all(t["summarized"] for t in ingest.tickets())


def test_a_failed_graph_never_stops_the_pull_and_is_retried(local_lake, monkeypatch):
    _stub(monkeypatch, summary_fail=("INC0010014",))
    r = ingest.pull("servicenow", "2026-09-01")
    assert "INC0010014" in r["new"] and r["unsummarized"][0].startswith("INC0010014")
    assert lake.get(ingest.key("INC0010014", "graph.json")) is None and ingest.fingerprint("INC0010014") == {}
    assert {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-09-01")}["INC0010014"] == "updated"
    _stub(monkeypatch)
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["updated"] == ["INC0010014"] and lake.get(ingest.key("INC0010014", "replay.md"))


def test_clearing_the_batch_forgets_it_and_keeps_the_incidents(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    held = lake.keys(ingest.INCIDENTS)
    assert ingest.tickets() and ingest.forget_batch() == {"forgotten": True}
    assert ingest.tickets() == [] and lake.get(ingest.BATCH) is None and lake.keys(ingest.INCIDENTS) == held
    assert ingest.forget_batch() == {"forgotten": False}
