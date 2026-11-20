"""The virtual runbook: plumbing only, with the models stubbed. A build is a folder of its own holding the brief it
used, the three parts and the consolidated runbook; a part taken from an earlier build must fit what it is built on."""
import json

import pytest

from lore import config
from lore.collection import ingest, itsi, pagerduty, servicenow, slack
from lore.engine import audit, gates, procedure, summarize, virtual_runbook
from lore.storage import graph, lake
from lore.storage import set_store
from lore.storage.local import LocalStore
from tests.conftest import stub_replay

GATES_YAML = "```yaml\ngroup: A group\nconstraints: []\n```"


@pytest.fixture()
def group(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("LORE_GRAPH_FAKE", "1")
    monkeypatch.setenv("LORE_EMBED_FAKE", "1")
    graph.set_graph(None)
    set_store(LocalStore(config.RECORDS_DIR))
    for src in (servicenow, itsi, pagerduty, slack):
        src.seed()
    monkeypatch.setattr(ingest, "_trigger", lambda opening: {
        "problem": "p", "fired": "f", "observed": "", "asset_kind": "a database", "signals": ["saturation"],
        "early_symptoms": ""})
    monkeypatch.setattr(summarize, "_call", lambda system, task, kind: f"{kind} text")
    stub_replay(monkeypatch)
    ingest.pull("servicenow", "2026-06-01", ["INC0010001", "INC0010002"])
    lake.put("groups/a-group-G1/group.json", json.dumps({"id": "G1", "name": "a-group-G1", "label": "A group",
                                                         "count": 2, "selected": ["INC0010001", "INC0010002"]}))
    calls = []
    monkeypatch.setattr(gates, "_call", lambda system, task: calls.append(("gates", task)) or GATES_YAML)

    def fake(kind, model_name, system, task):
        calls.append((kind, task))
        return "## Triage\n1. **Check it** · `check-it` · 2 of 2" if kind == "procedure" else "## Appendix A. Why\n- x"
    monkeypatch.setattr(procedure, "call", fake)
    yield calls
    set_store(None)


def test_a_group_without_a_brief_is_refused(group):
    with pytest.raises(ValueError):
        virtual_runbook.build("G1")
    with pytest.raises(ValueError):
        virtual_runbook.build("NOPE")


def test_a_build_is_one_folder_with_the_brief_the_parts_and_the_consolidated_runbook(group):
    calls = group
    summarize.run({"id": "G1", "label": "A group", "selected": ["INC0010001", "INC0010002"]})
    b = summarize.brief("G1")
    s = virtual_runbook.build("G1")
    assert [k for k, _ in calls] == ["gates", "procedure", "audit"]                 # in order, each reading the last
    assert "THE BRIEF:\nbrief text" in calls[0][1]
    assert "THE GATE LIST:\n" + GATES_YAML in calls[1][1] and f"brief version: {b['id']}" in calls[1][1]
    assert "THE RUNBOOK:\n## Triage" in calls[2][1] and "THE GATE LIST:\n" + GATES_YAML in calls[2][1]
    name = s["name"]
    stamp = name[len("virtual-runbook-"):]
    assert s["brief"] == b["id"] and s["gates"]["id"] == f"gates-{stamp}" and s["audit"]["procedure"] == f"procedure-{stamp}"
    folder = f"groups/a-group-G1/virtual-runbooks/{name}/"
    for f in ("brief.json", "gates.json", "procedure.json", "audit.json", "virtual-runbook.md"):
        assert lake.get(folder + f), f
    full = virtual_runbook.load("G1")
    assert full["name"] == name and full["gates"]["parsed"] == {"group": "A group", "constraints": []}
    md = full["virtual_runbook"]
    assert md.startswith("**Virtual runbook: A group**") and b["id"] in md and "INC0010001, INC0010002" in md
    heads = [line for line in md.splitlines() if line.startswith("# ")]
    assert heads == ["# Procedure", "# Gates", "# Audit"]                            # three labelled sections, in order
    assert md.index("# Procedure") < md.index("## Triage") < md.index("# Gates") < md.index("```yaml\ngroup: A group")
    assert md.index("# Audit") < md.index("## Appendix A. Why")
    assert full["procedure"]["check"] == {"cited": [], "outside_group": []}


def test_parts_can_be_taken_from_an_earlier_build_only_when_they_fit(group):
    calls = group
    summarize.run({"id": "G1", "label": "A group", "selected": ["INC0010001", "INC0010002"]})
    first = virtual_runbook.build("G1")
    n = len(calls)
    again = virtual_runbook.build("G1", take={"gates": first["name"], "procedure": first["name"]})
    assert [k for k, _ in calls[n:]] == ["audit"]                                   # only the audit written new
    assert again["name"] != first["name"] and again["gates"]["id"] == first["gates"]["id"]
    assert f"taken from `{first['name']}`" in virtual_runbook.load("G1", again["name"])["virtual_runbook"]
    assert virtual_runbook.names("G1") == [again["name"], first["name"]]           # newest first; the first unchanged
    with pytest.raises(ValueError):                                                 # an audit of another procedure
        virtual_runbook.build("G1", take={"gates": first["name"], "audit": first["name"]})
    summarize.run({"id": "G1", "label": "A group", "selected": ["INC0010001", "INC0010002"]})   # a newer brief
    with pytest.raises(ValueError):                                                 # gates from the older brief
        virtual_runbook.build("G1", take={"gates": first["name"]})
    older = summarize.brief_names("G1")[1]
    assert virtual_runbook.build("G1", older, take={"gates": first["name"]})["brief"] == older


def test_the_check_flags_incidents_named_and_those_outside_the_group():
    c = procedure.check("Done in: INC0010001; also INC0010009 (chat, 16:31).", ["INC0010001", "INC0010002"])
    assert c == {"cited": ["INC0010001"], "outside_group": ["INC0010009"]}


def test_gates_that_are_not_yaml_are_kept_with_the_error():
    data, err = gates.parse("constraints: [unclosed")
    assert data is None and err
    assert gates.parse("yaml\n\n```yaml\ngates_version: 1\n```")[0] == {"gates_version": 1}


def test_each_part_has_its_own_model(monkeypatch):
    for v in ("LORE_GATES_MODEL", "LORE_PROCEDURE_MODEL", "LORE_AUDIT_MODEL"):
        monkeypatch.delenv(v, raising=False)
    assert (gates.model(), procedure.model(), audit.model()) == ("claude-opus-5-5",) * 3
    monkeypatch.setenv("LORE_AUDIT_MODEL", "model-b")
    assert audit.model() == "model-b"


def test_the_flow_writes_everything_then_only_what_changed(group):
    calls = group
    r = virtual_runbook.update("G1")
    assert r["brief_new"] and not r["up_to_date"] and r["build"].startswith("virtual-runbook-")
    assert [k for k, _ in calls] == ["gates", "procedure", "audit"]
    assert virtual_runbook.freshness("G1")["up_to_date"] is True
    again = virtual_runbook.update("G1")                                          # nothing changed: nothing written
    assert again["up_to_date"] and not again["brief_new"] and again["build"] == r["build"] and again["brief"] == r["brief"]
    assert len(calls) == 3 and summarize.brief_names("G1") == [r["brief"]] and virtual_runbook.names("G1") == [r["build"]]
    forced = virtual_runbook.update("G1", rebuild=True)                            # a new build, from the same brief
    assert not forced["up_to_date"] and forced["build"] != r["build"] and forced["brief"] == r["brief"]
    assert len(calls) == 6 and len(virtual_runbook.names("G1")) == 2


def test_adding_an_incident_keeps_the_group_and_brings_the_runbook_up_to_date(group):
    from lore.engine import incident_types
    rec = json.loads(lake.get("groups/a-group-G1/group.json"))
    rec.update(members=["INC0010001", "INC0010002"], folder="groups/a-group-G1/", threshold=0.5, links=[])
    lake.put("groups/a-group-G1/group.json", json.dumps(rec))
    first = virtual_runbook.update("G1")
    ingest.pull("servicenow", "2026-06-01", ["INC0010003"])
    grown = incident_types.add_to("G1", ["INC0010001", "INC0010002", "INC0010003"])
    assert grown["id"] == "G1" and grown["folder"] == "groups/a-group-G1/" and grown["label"] == "A group"
    assert grown["members"][-1] == "INC0010003" and grown["selected"] == ["INC0010001", "INC0010002", "INC0010003"]
    f = virtual_runbook.freshness("G1")
    assert f["up_to_date"] is False and "changed" in f["why"]
    second = virtual_runbook.update("G1")
    assert second["brief_new"] and second["build"] != first["build"]
    assert summarize.brief("G1")["incidents"] == ["INC0010001", "INC0010002", "INC0010003"]
    assert virtual_runbook.names("G1") == [second["build"], first["build"]]        # the earlier build is kept
    with pytest.raises(ValueError):
        incident_types.add_to("G1", [])
