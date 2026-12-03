"""The incident-type catalogue: finding types (code, no model), accepting, placing, merging, splitting, and the
representative set a large type's brief reads. Vectors are written by hand so the clusters are known."""
import json
import math

import pytest

from lore import config
from lore.engine import catalogue, incident_types
from lore.storage import graph, lake, set_store
from lore.storage.local import LocalStore


def unit(*xs):
    xs = list(xs) + [0.0] * (8 - len(xs))
    n = math.sqrt(sum(x * x for x in xs))
    return [x / n for x in xs]


@pytest.fixture()
def lake_of(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("LORE_GRAPH_FAKE", "1")
    graph.set_graph(None)
    set_store(LocalStore(tmp_path / "records"))
    monkeypatch.setattr(incident_types, "summarize", lambda st: {"label": f"type of {len(st)}", "sentence": "s"})

    def put(n, vec, day="01"):
        lake.put(f"incidents/{n}/inputs/ticket.json", json.dumps({"number": n, "opened_at": f"2026-07-{day}T00:00:00Z",
                 "short_description": n}))
        lake.put(f"incidents/{n}/replay/similarity.json", json.dumps({"trigger": {"statement": f"statement {n}"},
                                                               "vector": {"values": vec}}))
        graph.get().upsert({"number": n, "vector": vec})                  # the search reads the index
    yield put
    set_store(None)


def test_find_proposes_types_and_leaves_the_lonely_alone(lake_of):
    for n in ("A1", "A2", "A3"):
        lake_of(n, unit(1, 0.05 * int(n[1])))
    lake_of("B1", unit(0, 1, 0.1))
    lake_of("B2", unit(0, 1, 0.05))
    lake_of("C1", unit(0, 0, 1))
    f = catalogue.find(0.9)
    assert [p["members"] for p in f["proposals"]] == [sorted(p["members"], key=lambda n: -p["scores"][n]) for p in f["proposals"]]
    assert [sorted(p["members"]) for p in f["proposals"]] == [["A1", "A2", "A3"], ["B1", "B2"]]
    assert f["alone"] == ["C1"]


def test_accept_place_and_rows(lake_of):
    for n in ("A1", "A2"):
        lake_of(n, unit(1, 0.05 * int(n[1])))
    t = catalogue.accept(["A1", "A2"], 0.9)
    assert t["label"] == "type of 2" and t["members"] == ["A1", "A2"] and catalogue.unplaced() == []
    assert catalogue.find(0.9)["proposals"] == []                     # held incidents are not proposed again
    lake_of("A3", unit(1, 0.12), "09")
    lake_of("Z9", unit(0, 0, 1), "09")
    placed = catalogue.place(["A3", "Z9"])
    assert placed["added"] == {t["id"]: ["A3"]} and placed["none"] == ["Z9"]
    row = catalogue.rows()["types"][0]
    assert row["count"] == 3 and row["new"] == 3 and row["builds"] == 0 and catalogue.rows()["unplaced"] == ["Z9"]


def test_merge_and_split_keep_their_history(lake_of):
    for n, v in (("A1", unit(1, 0)), ("A2", unit(1, 0.05)), ("B1", unit(0.8, 0.6)), ("B2", unit(0.8, 0.62))):
        lake_of(n, v)
    a = catalogue.accept(["A1", "A2"], 0.95)
    b = catalogue.accept(["B1", "B2"], 0.95)
    merged = catalogue.merge(a["id"], b["id"])
    assert merged["members"] == ["A1", "A2", "B1", "B2"] and [t["id"] for t in catalogue.types()] == [a["id"]]
    assert incident_types.saved(b["id"])["merged_into"] == a["id"]
    assert (b["id"], "MERGED_INTO", a["id"]) in graph.get().type_links
    s = catalogue.split(a["id"], 0.95)
    assert sorted(sorted(p["members"]) for p in s["proposals"]) == [["A1", "A2"], ["B1", "B2"]]
    part = catalogue.accept(["B1", "B2"], 0.95, split_from=a["id"])
    assert part["split_from"] == a["id"] and incident_types.saved(a["id"])["members"] == ["A1", "A2"]
    assert (part["id"], "SPLIT_FROM", a["id"]) in graph.get().type_links
    catalogue.rename(a["id"], "  The A   kind ")
    assert incident_types.saved(a["id"])["label"] == "The A kind"


def test_a_large_type_is_read_through_a_representative_set(lake_of, monkeypatch):
    monkeypatch.setenv("LORE_BRIEF_SAMPLE", "4")
    names = [f"A{i:02d}" for i in range(10)]
    for i, n in enumerate(names):
        lake_of(n, unit(1, 0.02 * i), f"{i + 1:02d}")
    t = catalogue.accept(names, 0.5)
    opened = {n: f"2026-07-{i + 1:02d}" for i, n in enumerate(names)}
    got = catalogue.representative(t["id"], names, opened)
    assert len(got) == 4 and got == [n for n in names if n in got]          # in the order given
    assert "A09" in got                                                        # the most recent (also the most unusual)
    assert catalogue.representative(t["id"], names[:3], opened) == names[:3]  # a small type is read whole


def test_regrouping_everything_names_the_types_it_matches(lake_of):
    for n in ("A1", "A2"):
        lake_of(n, unit(1, 0.05 * int(n[1])))
    lake_of("B1", unit(0, 1, 0.1))
    lake_of("B2", unit(0, 1, 0.05))
    a = catalogue.accept(["A1", "A2"], 0.9)
    assert [sorted(p["members"]) for p in catalogue.find(0.9)["proposals"]] == [["B1", "B2"]]   # only the free ones
    every = catalogue.find(0.9, everything=True)["proposals"]
    assert sorted(sorted(p["members"]) for p in every) == [["A1", "A2"], ["B1", "B2"]]
    match = next(p for p in every if "A1" in p["members"])
    assert match["is"] == {"id": a["id"], "label": a["label"]} and match["overlaps"] == []
    broad = catalogue.find(0.0, everything=True)["proposals"]
    assert broad[0]["count"] == 4 and broad[0]["is"] is None and broad[0]["overlaps"][0]["shared"] == 2


def test_closeness_of_a_group_not_yet_saved(lake_of):
    lake_of("A1", unit(1, 0))
    lake_of("A2", unit(1, 0.2))
    sc = catalogue.closeness(["A1", "A2"])
    assert set(sc) == {"A1", "A2"} and all(0.9 < v <= 1.0 for v in sc.values())
    assert catalogue.types() == []                                         # nothing was saved


def test_the_base_is_recommended_by_code_and_saved_with_who_chose_it(lake_of):
    lake_of("A1", unit(1, 0.30), "01")
    lake_of("A2", unit(1, 0.01), "02")
    lake_of("A3", unit(1, 0.02), "03")
    for n in ("A1", "A2", "A3"):                          # A1 is the only one with every source and close notes
        if n == "A1":
            t = json.loads(lake.get("incidents/A1/inputs/ticket.json"))
            lake.put("incidents/A1/inputs/ticket.json", json.dumps({**t, "close_notes": "ended the sessions"}))
            for f in ("itsi.json", "pagerduty.json", "slack.json"):
                lake.put(f"incidents/A1/inputs/{f}", "{}")
    s = catalogue.shortlist(["A2", "A3", "A1"])
    assert s["recommended"] == "A1" and s["shortlist"][0] == "A1" and len(s["shortlist"]) == 3
    a1 = s["ranked"][0]
    assert a1["sources"] == 4 and a1["close_notes"] and a1["replayed"] is False
    assert s["ranked"][1]["closeness"] >= s["ranked"][2]["closeness"]                 # then the more typical start
    with pytest.raises(ValueError):
        catalogue.accept(["A1", "A2", "A3"], 0.9, base="A1")                       # who chose it is required
    with pytest.raises(ValueError):
        catalogue.accept(["A1", "A2", "A3"], 0.9, base="A3", chosen_by="Priya", selected=["A1", "A2"])
    t = catalogue.accept(["A1", "A2", "A3"], 0.9, base="A1", chosen_by="Priya Raman", selected=["A1", "A2"])
    assert t["base"]["incident"] == "A1" and t["base"]["chosen_by"] == "Priya Raman" and t["selected"] == ["A1", "A2"]
    assert json.loads(lake.get(t["folder"] + "group.json"))["base"]["incident"] == "A1"


def test_the_tightest_likeness_leaves_every_incident_alone_and_does_not_fail(lake_of):
    for n in ("A1", "A2"):
        lake_of(n, unit(1, 0.05 * int(n[1])))
    f = catalogue.find(1.0)
    assert f["proposals"] == [] and sorted(f["alone"]) == ["A1", "A2"]
