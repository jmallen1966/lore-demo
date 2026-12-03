"""Ingest's pull: a date range from the source into the landing zone, as-is, never duplicated; then each incident's
graph, replay, and statement with its vector, indexed for the similarity search."""
import json
import re

import pytest

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import incident_graph, incident_types
from lore.storage import embed, graph, lake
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


def test_pull_copies_as_is_and_fingerprints_in_one_pass(local_lake, monkeypatch):
    _stub(monkeypatch)
    working = [t["number"] for t in ingest.find("servicenow", "2026-06-01") if t["opened_at"] < "2026-09"]
    r = ingest.pull("servicenow", "2026-06-01", working)
    assert len(r["new"]) == 12 and len(r["not_selected"]) == 6 and not r["failed"]
    rec = json.loads(lake.get(ingest.key("INC0010004")))
    src = servicenow.get_incident("INC0010004")
    assert rec == src                                                       # the ticket, exactly as pulled
    fp = ingest.fingerprint("INC0010004")                                   # Lore's fingerprint, beside it
    assert set(fp) == {"statement", "vector"} and fp["vector"]["dimension"] == 384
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
    assert [f["key"].rsplit("/", 1)[-1] for f in made["files"]] == ["graph.json", "replay.md", "similarity.json"]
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


def test_pull_indexes_each_incident_and_remove_takes_it_out(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-09-20")                      # INC0010016, 17, 18
    g = graph.get()
    assert g.numbers() == ["INC0010016", "INC0010017", "INC0010018"]
    node = g.inc["INC0010017"]
    assert node["folder"] == "incidents/INC0010017/" and node["statement"].startswith("a trigger of INC0010017")
    assert all(ingest._indexed(r["number"])[0] for r in ingest.tickets())
    ingest.remove(["INC0010017"])
    assert g.numbers() == ["INC0010016", "INC0010018"]


def test_an_unreachable_graph_never_stops_the_pull_and_is_caught_up(local_lake, monkeypatch):
    _stub(monkeypatch)

    class Down(graph.MemoryGraph):
        def upsert(self, n):
            raise ConnectionError("graph down")
    graph.set_graph(Down())
    r = ingest.pull("servicenow", "2026-10-01")
    assert len(r["new"]) == 2 and len(r["unindexed"]) == 2
    assert not any(ingest._indexed(t["number"])[0] for t in ingest.tickets())
    graph.set_graph(graph.MemoryGraph())
    assert {t["status"] for t in ingest.find("servicenow", "2026-10-01")} == {"updated"}   # caught up next pull
    assert ingest.rebuild_index()["indexed"] == ["INC0010017", "INC0010018"]
    assert all(ingest._indexed(t["number"])[0] for t in ingest.tickets())


def test_groups_follow_the_likeness_and_only_chosen_groups_are_saved_each_in_its_folder(local_lake, monkeypatch):
    _stub(monkeypatch)
    monkeypatch.setattr(incident_types, "summarize", lambda statements: {"label": f"label of {len(statements)}",
                                                                         "sentence": f"sentence of {len(statements)}"})
    incident_types._links_cache.clear()
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002", "INC0010003"])
    g = graph.get()
    for n, v in (("INC0010001", [1.0, 0.0]), ("INC0010002", [0.9, 0.1]), ("INC0010003", [0.0, 1.0])):
        g.inc[n]["vector"] = v + [0.0] * 382
        g.inc[n]["signature"] = f"sig {n}"                      # a new index state
    tight = incident_types.groups(0.8)
    assert [x["members"] for x in tight] == [["INC0010001", "INC0010002"], ["INC0010003"]]
    assert tight[0]["summarized"] is False                                           # provisional, until summarized
    assert tight[1]["sentence"] == g.inc["INC0010003"]["statement"] and tight[1]["label"] == "Sig INC0010003"   # no call
    assert tight[0]["scores"]["INC0010001"] == tight[0]["scores"]["INC0010002"] > 0.9 and tight[1]["scores"] == {"INC0010003": None}
    assert [x["count"] for x in incident_types.groups(0.0)] == [3]                                        # broader
    assert incident_types.groups(0.8, with_summaries=True)[0]["label"] == "label of 2"
    assert lake.keys(incident_types.GROUPS) == []                                   # exploring saves nothing
    rec = incident_types.choose(0.8, ["INC0010002", "INC0010001"])
    gid = incident_types.group_id(["INC0010001", "INC0010002"])
    assert len(gid) == 8 and rec["id"] == gid and rec["name"] == f"label-of-2-{gid}"   # English plus its id
    assert lake.get(f"groups/label-of-2-{gid}/group.json") and incident_types.folder(gid) == rec["folder"]
    assert rec["members"] == ["INC0010001", "INC0010002"] and (rec["label"], rec["sentence"]) == ("label of 2", "sentence of 2")
    assert g.types[gid]["members"] == ["INC0010001", "INC0010002"] and rec["selected"] == ["INC0010001", "INC0010002"]
    part = incident_types.choose(0.8, ["INC0010001", "INC0010002"], ["INC0010002"])
    assert part["selected"] == ["INC0010002"] and part["folder"] == rec["folder"]       # the same group, updated
    kept = json.loads(lake.get(f"{rec['folder']}group.json"))
    assert set(kept) == {"id", "label", "sentence", "members", "selected", "threshold", "model", "vector"}   # nothing derivable
    assert "members" not in kept["vector"] and part["count"] == 2                    # filled in on reading
    monkeypatch.setattr(incident_types, "summarize", lambda statements: {"label": "a new label", "sentence": "s"})
    again = incident_types.choose(0.8, ["INC0010001", "INC0010002"])
    assert again["folder"] == rec["folder"] and again["label"] == "a new label"         # never renamed
    one = incident_types.choose(0.8, ["INC0010003"])                                  # a second group: both kept
    assert {x["id"] for x in incident_types.saved_groups()} == {gid, one["id"]} and set(g.types) == {gid, one["id"]}
    with pytest.raises(ValueError):
        incident_types.choose(0.8, ["INC0010001", "INC0010002"], [])                 # nothing ticked
    with pytest.raises(ValueError):
        incident_types.choose(0.8, ["INC0010001", "INC0010003"])                    # not a group at 0.8


def test_the_vector_is_built_from_the_similarity_statement(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    fp = ingest.fingerprint("INC0010017")
    assert fp["vector"]["values"] == [round(x, 6) for x in embed.fake(fp["statement"]["text"])]
    assert {t["status"] for t in ingest.find("servicenow", "2026-10-01")} == {"unchanged"}


def test_the_pull_makes_each_incident_s_graph_replay_and_statement(local_lake, monkeypatch):
    calls = _stub(monkeypatch)
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["unsummarized"] == [] and r["unindexed"] == []
    assert calls.count("incident-graph") == calls.count("incident-replay") == len(r["new"])   # one call each
    for n in r["new"]:
        assert json.loads(lake.get(ingest.key(n, "graph.json"))) == fake_graph(n)          # as the model wrote it
        assert lake.get(ingest.key(n, "replay.md")) == f"# {n}\n\nIt happened.\n"
        fp = ingest.fingerprint(n)
        assert fp["statement"]["fields"] == {"trigger": f"a trigger of {n}", "services": ["the api", "the db"],
                                             "conditions": ["Latency critical"]}         # the job, only checked, is left out
        assert fp["statement"]["text"] == f"a trigger of {n} · affected: the api, the db · conditions: Latency critical"
        assert fp["vector"]["values"] == [round(x, 6) for x in embed.fake(fp["statement"]["text"])]
        assert "vector" not in json.loads(lake.get(ingest.key(n)))                  # the ticket stays as pulled
    assert all(t["summarized"] and t["trigger"].startswith("a trigger of") for t in ingest.tickets())


def test_the_statement_is_embedded_again_only_when_its_text_changes(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01", ["INC0010017"])
    made = ingest.fingerprint("INC0010017")["statement"]["made_at"]
    g = fake_graph("INC0010017")
    incident_graph.index_statement("INC0010017", g)
    assert ingest.fingerprint("INC0010017")["statement"]["made_at"] == made               # same text: kept
    g["nodes"][0]["short_description"] = "another trigger"
    incident_graph.index_statement("INC0010017", g)
    assert ingest.fingerprint("INC0010017")["statement"]["text"].startswith("another trigger")
    assert graph.get().inc["INC0010017"]["statement"].startswith("another trigger")      # and the index with it


def test_a_failed_graph_never_stops_the_pull_and_is_retried(local_lake, monkeypatch):
    _stub(monkeypatch, summary_fail=("INC0010014",))
    r = ingest.pull("servicenow", "2026-09-01")
    assert "INC0010014" in r["new"] and r["unsummarized"][0].startswith("INC0010014")
    assert lake.get(ingest.key("INC0010014", "graph.json")) is None and ingest.fingerprint("INC0010014") == {}
    assert {t["number"]: t["status"] for t in ingest.find("servicenow", "2026-09-01")}["INC0010014"] == "updated"
    _stub(monkeypatch)
    r = ingest.pull("servicenow", "2026-09-01")
    assert r["updated"] == ["INC0010014"] and lake.get(ingest.key("INC0010014", "replay.md"))


def test_a_saved_group_is_vectorized_as_the_centroid_of_its_members(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002"])
    members = ["INC0010001", "INC0010002"]
    vecs = [ingest.fingerprint(m)["vector"]["values"] for m in members]
    v = incident_types.centroid(members)
    mean = [(a + b) / 2 for a, b in zip(*vecs)]
    mean = [x / sum(y * y for y in mean) ** 0.5 for x in mean]                    # to unit length, as the centroid is
    assert v["dimension"] == 384 and "without" not in v                             # every member has a vector
    assert incident_types.centroid(members + ["INC0099999"])["without"] == ["INC0099999"]   # one without is named
    assert embed.cosine(v["values"], mean) > 0.9999 and abs(sum(x * x for x in v["values"]) - 1) < 1e-4   # unit length
    assert incident_types.centroid(["INC0099999"]) is None                          # no vectors, no centroid


def test_a_group_folder_name_is_its_label_in_plain_words():
    assert incident_types.slug("Database connection-pool exhaustion (P2)!") == "database-connection-pool-exhaustion-p2"
    assert len(incident_types.slug("word " * 40)) <= 60 and incident_types.slug("") == "group"


def test_clearing_the_batch_forgets_it_and_keeps_the_incidents(local_lake, monkeypatch):
    _stub(monkeypatch)
    ingest.pull("servicenow", "2026-10-01")
    held = lake.keys(ingest.INCIDENTS)
    assert ingest.tickets() and ingest.forget_batch() == {"forgotten": True}
    assert ingest.tickets() == [] and lake.get(ingest.BATCH) is None and lake.keys(ingest.INCIDENTS) == held
    assert ingest.forget_batch() == {"forgotten": False}
