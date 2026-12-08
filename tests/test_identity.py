import pytest

from app.adapters.identity.stub import DevIdentity
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ToolCall
from app.wiring import audit


def test_stub_knows_the_fixed_users_and_nobody_else():
    i = DevIdentity()
    assert i.verify("dev-editor").roles == ("editor",)
    assert i.verify("dev-admin").roles == ("administrator",)
    assert i.verify("") is None and i.verify("someone") is None


def test_stub_refuses_to_load_outside_development(monkeypatch):
    monkeypatch.setenv("LORE_ENV", "production")
    with pytest.raises(RuntimeError):
        DevIdentity()


def test_a_signed_in_viewer_sees_tools_and_is_audited_by_name(mcp_url):
    runner = MCPTools(http_connect(mcp_url, token="dev-viewer"))
    try:
        assert [t.name for t in runner.tools()] == ["explore_get_status"]
        r = runner.run(ToolCall("c1", "explore_get_status", {}), idempotency_key="k")
        assert not r.is_error
    finally:
        runner.close()
    rec = audit.records[-1]
    assert rec.user_id == "dev-viewer" and rec.outcome == "ok" and rec.channel == "mcp"


def test_no_token_means_no_tools_and_an_audited_refusal(mcp_url):
    runner = MCPTools(http_connect(mcp_url))
    try:
        assert runner.tools() == []
        r = runner.run(ToolCall("c1", "explore_get_status", {}), idempotency_key="k")
        assert r.is_error and "invalid_context" in r.content
    finally:
        runner.close()
    rec = audit.records[-1]
    assert rec.user_id == "" and rec.outcome == "invalid_context"


def test_an_unknown_token_is_the_same_as_none(mcp_url):
    runner = MCPTools(http_connect(mcp_url, token="not-a-user"))
    try:
        assert runner.tools() == []
    finally:
        runner.close()
