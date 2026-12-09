from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ToolCall
from app.core.dispatcher import Dispatcher
from app.core.services.onboarding import Draft, _with_status
from app.shared.context import RequestContext
from app.wiring import build_registry


def admin():
    return RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="t")


def test_list_sources_mirrors_the_lake_layout():
    lake = InMemoryObjectStore(read_only=True)
    for key in ["servicenow/cmdb/cmdb-20261203T174531Z/cmdb_ci_appl.json",
                "servicenow/cmdb/cmdb-20261203T174531Z/business_unit.json",
                "servicenow/cmdb/cmdb-20261101T000000Z/cmdb_ci_appl.json",
                "workday/workers/workers-20261203T180643Z/workers.json",
                "slack/channels/C1.json", "slack/channels/C2.json",
                "stray.txt", "itsi/notes.md"]:
        lake.seed(key, b"12345")
    out = Dispatcher(build_registry(lake, InMemoryObjectStore()), InMemoryAuditSink()).run(admin(), "onboarding_list_sources", {})
    assert [s["name"] for s in out["sources"]] == ["servicenow", "slack", "workday"]   # stray keys never reported
    cmdb = out["sources"][0]["datasets"][0]
    assert cmdb["name"] == "cmdb" and cmdb["layout"] == "snapshots"
    assert [s["name"] for s in cmdb["snapshots"]] == ["cmdb-20261203T174531Z", "cmdb-20261101T000000Z"]
    assert cmdb["snapshots"][0] == {"name": "cmdb-20261203T174531Z", "files": 2, "bytes": 10,
                                    "taken": cmdb["snapshots"][0]["taken"]}
    assert cmdb["latest_files"] == ["business_unit.json", "cmdb_ci_appl.json"]
    slack = out["sources"][1]["datasets"][0]
    assert slack == {"name": "channels", "layout": "flat", "snapshots": [], "latest_files": ["C1.json", "C2.json"]}


def test_only_administrators_see_the_onboarding_tools_and_no_model_sees_approve(mcp_url):
    explore = ["explore_get_status", "explore_get_schema"]
    for token, expected in [("dev-admin", explore + ["onboarding_list_sources", "onboarding_get_source_profile",
                                                     "onboarding_get_source_template",
                                                     "onboarding_create_mapping_draft",
                                                     "onboarding_update_mapping_draft",
                                                     "onboarding_preview_mapping",
                                                     "onboarding_get_mapping_draft"]),
                            ("dev-viewer", explore), ("dev-editor", explore)]:
        runner = MCPTools(http_connect(mcp_url, token=token))
        try:
            assert [t.name for t in runner.tools()] == expected, token
        finally:
            runner.close()


def test_the_tool_runs_over_mcp_as_admin(mcp_url):
    runner = MCPTools(http_connect(mcp_url, token="dev-admin"))
    try:
        r = runner.run(ToolCall("c1", "onboarding_list_sources", {}), idempotency_key="k")
        assert not r.is_error and '"sources"' in r.content
    finally:
        runner.close()


def lake_with_servicenow():
    lake = InMemoryObjectStore(read_only=True)
    snap = "servicenow/cmdb/cmdb-20261203T174531Z/"
    lake.seed(snap + "cmdb_ci_appl.json", b'{"result": [{"sys_id": "1", "name": "Billing", "category": "Middleware", '
              b'"assignment_group": {"link": "https://x/api/now/table/sys_user_group/9", "value": "9"}, "asset": ""}]}')
    lake.seed(snap + "sys_user_group.json", b'[{"sys_id": "9", "name": "Payments"}]')
    lake.seed("servicenow/cmdb/cmdb-20261101T000000Z/cmdb_ci_appl.json", b"[]")
    lake.seed("slack/channels/C1.json", b'{"id": "C1", "name": "ops", "members": ["u1", "u2"]}')
    return lake


def test_profile_reads_the_newest_snapshot_and_caches_it():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    d = Dispatcher(build_registry(lake, work), InMemoryAuditSink())
    out = d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert out["snapshot"] == "cmdb-20261203T174531Z" and [t["name"] for t in out["tables"]] == ["cmdb_ci_appl",
                                                                                                 "sys_user_group"]
    appl = out["tables"][0]                                     # every table's columns come in the one call
    assert appl["rows"] == 1 and appl["empty_columns"] == ["asset"] and len(appl["columns"]) == 5
    assert [c["name"] for c in appl["columns"]][-2:] == ["assignment_group.link", "assignment_group.value"]   # flattened
    assert "Billing" not in str(out)
    assert [i.key for i in work.list("profiles/")] == ["profiles/servicenow/cmdb/cmdb-20261203T174531Z.json"]
    again = d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert again == out


def test_profile_of_a_flat_dataset_and_a_named_snapshot():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    d = Dispatcher(build_registry(lake, work), InMemoryAuditSink())
    slack = d.run(admin(), "onboarding_get_source_profile", {"source": "slack", "dataset": "channels"})
    assert slack["snapshot"] == "" and slack["tables"][0]["rows"] == 1
    members = next(c for c in slack["tables"][0]["columns"] if c["name"] == "members")
    assert members["kind"] == "list" and members["item_kind"] == "text"
    old = d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb",
                                                           "snapshot": "cmdb-20261101T000000Z"})
    assert old["tables"][0]["rows"] == 0


def test_profile_errors_name_what_exists():
    import pytest

    from app.shared.errors import OperationError
    d = Dispatcher(build_registry(lake_with_servicenow(), InMemoryObjectStore()), InMemoryAuditSink())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "nope"})
    assert e.value.code == "no_such_dataset"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb", "snapshot": "x"})
    assert e.value.code == "no_such_snapshot" and "cmdb-20261203T174531Z" in str(e.value)


def test_a_stale_cached_profile_is_recomputed():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    work.put("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json", b'{"old": "shape"}')
    out = Dispatcher(build_registry(lake, work), InMemoryAuditSink()).run(
        admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert out["tables"][0]["name"] == "cmdb_ci_appl"
    assert b"columns_with_values" in work.get("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json")


def nested_lake():
    from pathlib import Path
    lake = InMemoryObjectStore(read_only=True)
    lake.seed("servicenow/cmdb/cmdb-20261208T000000Z/cmdb.json",
              (Path(__file__).with_name("fixtures") / "servicenow_cmdb_sample.json").read_bytes())
    return lake


def cmdb_mapping() -> dict:
    from pathlib import Path

    import yaml
    return yaml.safe_load((Path(__file__).with_name("fixtures") / "servicenow_cmdb_mapping.yaml").read_text())


CMDB = {"source": "servicenow", "dataset": "cmdb"}


def test_a_mapping_draft_is_checked_saved_and_read_back():
    work = InMemoryObjectStore()
    d = Dispatcher(build_registry(nested_lake(), work), InMemoryAuditSink())
    draft = d.run(admin(), "onboarding_create_mapping_draft", cmdb_mapping())
    assert (draft["source"], draft["dataset"], draft["status"]) == ("servicenow", "cmdb", "draft")
    assert draft["problems"] == [] and draft["checked_against"] == "cmdb-20261208T000000Z"
    assert draft["created_by"] == admin().user_id and draft["mapping"]["relationships"][0]["from"] == "sys_id"
    keys = [i.key for i in work.list("drafts/")]
    assert keys == [f"drafts/servicenow/cmdb/{draft['version']}.json"]
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB) == draft


def test_the_source_template_is_read_checked_against_the_snapshot_and_shown_as_a_mapping():
    import pytest

    from app.shared.errors import OperationError
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    out = d.run(admin(), "onboarding_get_source_template", CMDB)
    assert (out["status"], out["version"], out["checked_against"]) == ("template", "", "cmdb-20261208T000000Z")
    assert out["problems"] == [] and out["mapping"]["entities"][0]["route"]["values"]["cmdb_ci_appl"] == "Service/technical"
    assert any("no row in this snapshot has sys_class_name = cmdb_ci_service_auto" in n for n in out["notes"])
    assert any("has no column attributes.owned_by.sys_id in this snapshot" in n for n in out["notes"])
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_get_source_template", {"source": "slack", "dataset": "channels"})
    assert e.value.code == "no_such_template"


def test_a_draft_carries_the_checkers_notes():
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    m = cmdb_mapping()
    m["entities"][0]["where"]["in"] = ["1", "3"]                    # 3, in maintenance: none in the sample
    draft = d.run(admin(), "onboarding_create_mapping_draft", m)
    assert draft["problems"] == [] and len(draft["notes"]) == 1
    assert "no row in this snapshot has attributes.install_status = 3" in draft["notes"][0]


def test_a_dataset_has_one_mapping_so_a_second_create_is_refused():
    import pytest

    from app.shared.errors import OperationError
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    d.run(admin(), "onboarding_create_mapping_draft", cmdb_mapping())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_create_mapping_draft", cmdb_mapping())
    assert e.value.code == "draft_exists" and "update" in str(e.value)


def test_a_draft_with_problems_is_still_saved_and_names_them():
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    broken = cmdb_mapping()
    broken["relationships"][0]["properties"] = {"role": "boss"}
    broken["entities"][2]["fields"][1]["target"] = "label"          # the Agreement's measures
    draft = d.run(admin(), "onboarding_create_mapping_draft", broken)
    assert len(draft["problems"]) == 2
    assert any("Agreement (sla) has no field label" in p for p in draft["problems"])
    assert any("OWNED_BY.role is one of accountable, support, manager" in p for p in draft["problems"])
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB)["problems"] == draft["problems"]


def test_an_update_saves_the_next_version_and_checks_it_again_keeping_the_old_one():
    work = InMemoryObjectStore()
    d = Dispatcher(build_registry(nested_lake(), work), InMemoryAuditSink())
    broken = cmdb_mapping()
    broken["entities"][2]["fields"][1]["target"] = "label"
    first = d.run(admin(), "onboarding_create_mapping_draft", broken)
    assert len(first["problems"]) == 1
    fixed = d.run(admin(), "onboarding_update_mapping_draft", cmdb_mapping())
    assert fixed["version"] > first["version"] and fixed["problems"] == [] and fixed["status"] == "draft"
    assert fixed["mapping"]["entities"][2]["fields"][1]["target"] == "measures"
    keys = sorted(i.key for i in work.list("drafts/"))
    assert keys == [f"drafts/servicenow/cmdb/{v}.json" for v in (first["version"], fixed["version"])]
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB) == fixed
    assert Draft.model_validate_json(work.get(keys[0])).problems == first["problems"]   # the old version is intact


def test_an_update_or_read_of_a_dataset_without_a_draft_says_so():
    import pytest

    from app.shared.errors import OperationError
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_update_mapping_draft", cmdb_mapping())
    assert e.value.code == "no_such_draft"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_get_mapping_draft", {"source": "servicenow", "dataset": "other"})
    assert e.value.code == "no_such_draft"


def test_a_preview_dry_runs_the_draft_and_marks_the_version_tested_until_the_next_update():
    work = InMemoryObjectStore()
    d = Dispatcher(build_registry(nested_lake(), work), InMemoryAuditSink())
    draft = d.run(admin(), "onboarding_create_mapping_draft", cmdb_mapping())
    out = d.run(admin(), "onboarding_preview_mapping", CMDB)
    assert (out["source"], out["dataset"], out["version"], out["status"], out["snapshot"]) == (
        "servicenow", "cmdb", draft["version"], "tested", "cmdb-20261208T000000Z")
    assert (out["entities"], out["relationships"], out["rejected"]) == (24, 30, 3)
    assert out["rows_in"]["cmdb"] == 20
    business = next(t for t in out["by_target"] if t["target"] == "Service/business")
    assert business["count"] == 2 and business["sample"][0] == {"key": "ci00", "kind": "business", "name": "thing-00",
                                                                "lifecycle_state": "operational"}
    owned = next(t for t in out["by_type"] if t["type"] == "OWNED_BY")
    assert (owned["count"], owned["unresolved_ends"], len(owned["sample"])) == (15, 1, 3)
    assert owned["sample"][0] == {"from_key": "ci01", "to_key": "g1", "from_name": "thing-01", "to_name": "Team 1",
                                  "properties": {"role": "support"}}
    assert out["rejects"][0]["count"] == 2 and out["rejects"][0]["examples"] == ["cmdb.outbound_relations ci03",
                                                                                 "cmdb.outbound_relations ci15"]
    assert "cmdb.commitments" in out["unmapped"]
    assert [i.key for i in work.list("previews/")] == [f"previews/servicenow/cmdb/{draft['version']}.json"]
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB)["status"] == "tested"
    again = d.run(admin(), "onboarding_update_mapping_draft", cmdb_mapping())
    assert again["status"] == "draft"
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB)["status"] == "draft"


def test_a_person_approves_a_tested_version_which_is_active_until_another_is_approved():
    import pytest

    from app.shared.errors import NotAuthorized, OperationError
    work = InMemoryObjectStore()
    d = Dispatcher(build_registry(nested_lake(), work), InMemoryAuditSink())
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c1", channel="web")
    first = d.run(admin(), "onboarding_create_mapping_draft", cmdb_mapping())
    with pytest.raises(OperationError) as e:
        d.run(person, "onboarding_approve_mapping", CMDB)
    assert e.value.code == "not_tested"
    d.run(admin(), "onboarding_preview_mapping", CMDB)
    agent = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c1", channel="mcp",
                           calling_agent="assistant")
    with pytest.raises(NotAuthorized):                 # an agent acting for the administrator cannot approve
        d.run(agent, "onboarding_approve_mapping", CMDB)
    approved = d.run(person, "onboarding_approve_mapping", CMDB)
    assert (approved["status"], approved["approved_by"], approved["version"]) == ("active", "dev-admin", first["version"])
    assert d.run(admin(), "onboarding_get_mapping_draft", CMDB)["status"] == "active"
    assert d.run(admin(), "onboarding_preview_mapping", CMDB)["status"] == "active"
    assert sorted(i.key for i in work.list("active/")) == ["active/servicenow/cmdb.json"]
    # an edit starts the next version at draft; the approved version stays the dataset's active mapping meanwhile
    edited = d.run(admin(), "onboarding_update_mapping_draft", cmdb_mapping())
    assert edited["status"] == "draft"
    old = Draft.model_validate_json(work.get(f"drafts/servicenow/cmdb/{first['version']}.json"))
    assert _with_status(work, old).status == "active"
    # once the next version is previewed and approved, it takes over and the first is superseded
    d.run(admin(), "onboarding_preview_mapping", CMDB)
    assert d.run(person, "onboarding_approve_mapping", CMDB)["status"] == "active"
    assert _with_status(work, old).status == "superseded"


def test_a_preview_refuses_a_draft_that_still_has_problems():
    import pytest

    from app.shared.errors import OperationError
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    broken = cmdb_mapping()
    broken["entities"][2]["fields"][1]["target"] = "label"
    d.run(admin(), "onboarding_create_mapping_draft", broken)
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_preview_mapping", CMDB)
    assert e.value.code == "draft_has_problems"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_preview_mapping", {"source": "servicenow", "dataset": "other"})
    assert e.value.code == "no_such_draft"


def test_draft_errors_name_what_is_wrong():
    import pytest

    from app.shared.errors import InvalidInput, OperationError
    d = Dispatcher(build_registry(nested_lake(), InMemoryObjectStore()), InMemoryAuditSink())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_create_mapping_draft", {**cmdb_mapping(), "dataset": "nope"})
    assert e.value.code == "no_such_dataset"
    malformed = cmdb_mapping()
    del malformed["entities"][0]["route"]                     # neither route nor target
    with pytest.raises(InvalidInput):
        d.run(admin(), "onboarding_create_mapping_draft", malformed)
