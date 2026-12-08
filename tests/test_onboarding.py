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
    out = Dispatcher(build_registry(lake), InMemoryAuditSink()).run(admin(), "onboarding_list_sources", {})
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
    for token, expected in [("dev-admin", ["explore_get_status", "onboarding_list_sources"]),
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
