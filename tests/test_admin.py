"""The Administration tools: see what the workspace and graph hold, and reset them whole or in part."""
import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.shared.context import RequestContext
from app.shared.errors import OperationError
from app.wiring import build_registry
from tests.test_onboarding import CMDB, admin, cmdb_mapping, nested_lake

ITSI = {"source": "itsi", "dataset": "services"}


def loaded():
    """servicenow/cmdb onboarded and loaded for real; itsi seeded as bytes, since these tools read nothing inside."""
    lake, work, graph = nested_lake(), InMemoryObjectStore(), InMemoryGraphStore()
    d = Dispatcher(build_registry(lake, work, graph), InMemoryAuditSink())
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    d.run(admin(), "ingest_run_batch", {})
    for key in ["profiles/itsi/services/s1.json", "drafts/itsi/services/v1.json", "drafts/itsi/services/v2.json",
                "previews/itsi/services/v2.json", "approvals/itsi/services/v2.json", "active/itsi/services.json",
                "loads/itsi/services/r1/run.json", "loads/itsi/services/r1/entities.jsonl",
                "loads/itsi/services/r2/run.json", "drafts/itsi/episodes/v1.json", "active/itsi/episodes.json"]:
        work.put(key, b"{}")
    return d, work, graph


def test_the_workspace_is_read_per_dataset_for_a_scope():
    d, work, graph = loaded()
    out = d.run(admin(), "admin_get_workspace", {})
    assert [(r["source"], r["dataset"]) for r in out["datasets"]] == [("itsi", "episodes"), ("itsi", "services"),
                                                                       ("servicenow", "cmdb")]
    assert out["datasets"][1] == {"source": "itsi", "dataset": "services", "profiles": 1, "drafts": 2, "previews": 1,
                                  "approvals": 1, "active": True, "loads": 2}
    assert out["datasets"][0] == {"source": "itsi", "dataset": "episodes", "profiles": 0, "drafts": 1, "previews": 0,
                                  "approvals": 0, "active": True, "loads": 0}
    cmdb = out["datasets"][2]
    assert (cmdb["profiles"], cmdb["drafts"], cmdb["approvals"], cmdb["active"], cmdb["loads"]) == (1, 1, 1, True, 1)
    assert out["batches"] == 1 and out["matches"] == 0 and out["entities"] == {"Agreement": 2, "Contact": 3, "Service": 19}
    assert [r["dataset"] for r in d.run(admin(), "admin_get_workspace", {"source": "itsi"})["datasets"]] == ["episodes", "services"]
    assert [r["dataset"] for r in d.run(admin(), "admin_get_workspace", ITSI)["datasets"]] == ["services"]
    with pytest.raises(OperationError) as e:
        d.run(admin(), "admin_get_workspace", {"dataset": "services"})
    assert e.value.code == "scope_invalid"


def test_deleting_a_datasets_mappings_leaves_its_profiles_loads_and_neighbours():
    d, work, graph = loaded()
    out = d.run(admin(), "admin_delete_mappings", ITSI)
    assert out == {**ITSI, "deleted": 5, "profiles": 0, "drafts": 2, "previews": 1, "approvals": 1, "active": 1,
                   "loads": 0, "batches": 0, "matches": 0, "entities": 0, "confirmations": 0}
    keys = {o.key for o in work.list("")}
    assert not any(k.startswith(("drafts/itsi/services/", "previews/itsi/", "approvals/itsi/")) for k in keys)
    assert "active/itsi/services.json" not in keys and "active/itsi/episodes.json" in keys   # the one file, not the folder
    assert "profiles/itsi/services/s1.json" in keys and "loads/itsi/services/r1/run.json" in keys
    assert any(k.startswith("drafts/servicenow/cmdb/") for k in keys)
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_get_draft", ITSI)
    assert e.value.code == "no_such_draft"
    again = d.run(admin(), "admin_delete_mappings", {**ITSI, "profiles": True})
    assert (again["deleted"], again["profiles"]) == (1, 1)
    assert graph.count(Scope("c", "all")) == {"Agreement": 2, "Contact": 3, "Service": 19}      # the graph is never touched


def test_deleting_a_sources_mappings_covers_all_its_datasets_and_everything_covers_all_sources():
    d, work, graph = loaded()
    out = d.run(admin(), "admin_delete_mappings", {"source": "itsi"})
    assert (out["drafts"], out["active"]) == (3, 2)
    assert d.run(admin(), "admin_get_workspace", {"source": "itsi"})["datasets"] == [
        {"source": "itsi", "dataset": "services", "profiles": 1, "drafts": 0, "previews": 0, "approvals": 0,
         "active": False, "loads": 2}]
    rest = d.run(admin(), "admin_delete_mappings", {})
    assert rest["drafts"] == 1 and rest["active"] == 1
    assert all(r["drafts"] == 0 and not r["active"] for r in d.run(admin(), "admin_get_workspace", {})["datasets"])


def test_deleting_loads_keeps_batches_until_everything_goes():
    d, work, graph = loaded()
    out = d.run(admin(), "admin_delete_loads", CMDB)
    assert (out["loads"], out["batches"]) == (1, 0) and out["deleted"] == 4      # run.json and three jsonl files
    assert not any(o.key.startswith("loads/servicenow/") for o in work.list("")) and work.list("batches/")
    with pytest.raises(OperationError) as e:
        d.run(admin(), "ingest_get_load", CMDB)
    assert e.value.code == "no_such_run"
    assert d.run(admin(), "mapping_get_draft", CMDB)["status"] == "active"           # the mapping stays
    everything = d.run(admin(), "admin_delete_loads", {})
    assert (everything["loads"], everything["batches"]) == (2, 1)
    assert work.list("loads/") == [] and work.list("batches/") == []
    assert graph.count(Scope("c", "all"))["Service"] == 19


def test_deleting_the_graph_empties_it_with_its_match_proposals_and_leaves_the_rest_of_the_lake():
    d, work, graph = loaded()
    work.put("matches/20261209T000000Z.json", b"{}")
    assert d.run(admin(), "admin_get_workspace", {})["matches"] == 1
    before = {o.key for o in work.list("") if not o.key.startswith("matches/")}
    out = d.run(admin(), "admin_delete_graph", {})
    assert (out["entities"], out["matches"], out["deleted"]) == (24, 1, 25)
    assert graph.count(Scope("c", "all")) == {} and graph.all_links(Scope("c", "all")) == []
    assert {o.key for o in work.list("")} == before
    assert d.run(admin(), "admin_get_workspace", {})["entities"] == {}
    assert d.run(admin(), "ingest_run_batch", {"datasets": [CMDB]})["runs"][0]["created"] == 24   # rebuilt from the lake


def test_no_model_sees_the_delete_tools_without_the_administrator_role():
    d, _, _ = loaded()
    names = {op.name for op in d.registry.for_roles(("editor",))}
    assert not any(n.startswith("admin_") for n in names)
    names = {op.name for op in d.registry.for_roles(("administrator",))}
    assert {"admin_get_workspace", "admin_delete_mappings", "admin_delete_loads", "admin_delete_graph"} <= names
