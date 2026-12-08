from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ToolCall
from app.core.dispatcher import Dispatcher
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


def test_only_administrators_see_the_onboarding_tool(mcp_url):
    for token, expected in [("dev-admin", ["explore_get_status", "onboarding_list_sources",
                                           "onboarding_get_source_profile"]),
                            ("dev-viewer", ["explore_get_status"]), ("dev-editor", ["explore_get_status"])]:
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
    assert out["tables"][0]["columns"] == [] and out["tables"][0]["columns_with_values"] == 4   # a summary
    detail = d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb",
                                                              "table": "cmdb_ci_appl"})
    assert [t["name"] for t in detail["tables"]] == ["cmdb_ci_appl"]
    appl = detail["tables"][0]
    assert appl["rows"] == 1 and appl["empty_columns"] == ["asset"] and len(appl["columns"]) == 4
    group = next(c for c in appl["columns"] if c["name"] == "assignment_group")
    assert group["kind"] == "object" and group["keys"] == ["link", "value"]
    assert "Billing" not in str(out)
    assert [i.key for i in work.list("profiles/")] == ["profiles/servicenow/cmdb/cmdb-20261203T174531Z.json"]
    again = d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert again == out


def test_profile_of_a_flat_dataset_and_a_named_snapshot():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    d = Dispatcher(build_registry(lake, work), InMemoryAuditSink())
    slack = d.run(admin(), "onboarding_get_source_profile", {"source": "slack", "dataset": "channels",
                                                             "table": "C1"})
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
    with pytest.raises(OperationError) as e:
        d.run(admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb", "table": "zz"})
    assert e.value.code == "no_such_table" and "cmdb_ci_appl" in str(e.value)


def test_a_stale_cached_profile_is_recomputed():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    work.put("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json", b'{"old": "shape"}')
    out = Dispatcher(build_registry(lake, work), InMemoryAuditSink()).run(
        admin(), "onboarding_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert out["tables"][0]["name"] == "cmdb_ci_appl"
    assert b"columns_with_values" in work.get("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json")
