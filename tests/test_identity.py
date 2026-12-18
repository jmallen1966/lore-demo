import time as _time

import jwt as _jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.adapters.identity.stub import DevIdentity
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ToolCall
from app.core.ports.identity import Principal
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
        assert [t.name for t in runner.tools()] == ["explore_get_status", "explore_get_schema", "explore_search_entities", "explore_get_entity", "explore_count_entities", "explore_get_graph", "explore_get_guide", "explore_get_about", "explore_list_runbooks", "explore_get_runbook", "review_list_work"]
        r = runner.run(ToolCall("c1", "explore_get_status", {}))
        assert not r.is_error
    finally:
        runner.close()
    rec = audit.records[-1]
    assert rec.user_id == "dev-viewer" and rec.outcome == "ok" and rec.channel == "mcp"


def test_no_token_means_no_tools_and_an_audited_refusal(mcp_url):
    runner = MCPTools(http_connect(mcp_url))
    try:
        assert runner.tools() == []
        r = runner.run(ToolCall("c1", "explore_get_status", {}))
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


def test_runner_reconnects_when_the_server_restarts():
    """A restarted MCP server knows no old sessions; the runner opens a new one and the call still succeeds."""
    import socket
    import threading
    import time

    import uvicorn

    from app.mcp_server.server import server

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    def start():
        http = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port,
                                             log_level="warning"))
        t = threading.Thread(target=http.run, daemon=True)
        t.start()
        for _ in range(50):
            if http.started:
                break
            time.sleep(0.1)
        return http, t

    http, t = start()
    runner = MCPTools(http_connect(f"http://127.0.0.1:{port}/mcp", token="dev-viewer"))
    try:
        assert runner.tools()
        http.should_exit = True
        t.join(timeout=10)
        http, t = start()
        assert [x.name for x in runner.tools()] == ["explore_get_status", "explore_get_schema", "explore_search_entities", "explore_get_entity", "explore_count_entities", "explore_get_graph", "explore_get_guide", "explore_get_about", "explore_list_runbooks", "explore_get_runbook", "review_list_work"]
    finally:
        runner.close()
        http.should_exit = True


# ---- Entra: a fake issuer with its own key pair; nothing touches the network

TENANT = "11111111-2222-3333-4444-555555555555"
APP = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"


class Issuer:
    def __init__(self, kid: str = "key-1"):
        self.kid = kid
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.fetches = 0

    def jwks(self) -> dict:
        self.fetches += 1
        k = _jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key(), as_dict=True)
        return {"keys": [{**k, "kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def token(self, **over) -> str:
        now = int(_time.time())
        claims = {"iss": ISSUER, "aud": APP, "sub": "sub-1", "oid": "person-1", "iat": now, "nbf": now,
                  "exp": now + 600, "roles": ["editor"], "name": "Test Person"}
        claims.update(over)
        claims = {k: v for k, v in claims.items() if v is not None}
        pem = self.private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption())
        return _jwt.encode(claims, pem, algorithm="RS256", headers={"kid": self.kid})


def entra(issuer: Issuer):
    from app.adapters.identity.entra import EntraIdentity
    return EntraIdentity(tenant=TENANT, client_id=APP, keys=issuer.jwks)


def test_entra_accepts_the_tenants_token_for_lore_and_reads_the_person_and_their_app_roles():
    iss = Issuer()
    who = entra(iss).verify(iss.token(roles=["viewer", "reviewer"]))
    assert who is not None
    assert who.user_id == "person-1"           # the oid, stable for life, never the display name
    assert who.roles == ("viewer", "reviewer")
    assert entra(iss).verify(iss.token(aud=f"api://{APP}")) is not None    # the scope form of the audience


def test_entra_refuses_everything_that_is_not_a_genuine_current_token_for_lore():
    iss = Issuer()
    e = entra(iss)
    assert e.verify("") is None
    assert e.verify("dev-admin") is None                                   # a stub token is not a JWT
    assert e.verify(iss.token(exp=int(_time.time()) - 5)) is None          # expired
    assert e.verify(iss.token(aud="some-other-app")) is None               # for another app
    assert e.verify(iss.token(iss="https://login.microsoftonline.com/other-tenant/v2.0")) is None
    assert e.verify(iss.token(oid=None, sub=None)) is None                 # nobody in it
    assert e.verify(Issuer(kid="key-1").token()) is None                   # same key id, another key: bad signature
    assert e.verify(Issuer(kid="key-9").token()) is None                   # a key the tenant never published
    assert e.verify(iss.token(roles=None)) == Principal("person-1", ())        # no roles: a person with none


def test_entra_fetches_the_keys_once_and_again_only_for_an_unknown_key_id_at_a_measured_pace():
    iss = Issuer()
    e = entra(iss)
    assert e.verify(iss.token()) and e.verify(iss.token())
    assert iss.fetches == 1
    e.verify(Issuer(kid="key-9").token())                                  # unknown key id, just fetched: no refetch
    assert iss.fetches == 1
    e._fetched_at -= 120                                                   # a minute later it looks again
    e.verify(Issuer(kid="key-9").token())
    assert iss.fetches == 2


def test_entra_needs_its_tenant_and_app_and_the_wiring_picks_the_adapter_by_setting(monkeypatch):
    from app.adapters.identity.entra import EntraIdentity
    with pytest.raises(RuntimeError):
        EntraIdentity(tenant="", client_id=APP)
    monkeypatch.setenv("LORE_IDENTITY", "entra")
    monkeypatch.setenv("LORE_ENTRA_TENANT", TENANT)
    monkeypatch.setenv("LORE_ENTRA_CLIENT_ID", APP)
    from app.wiring import build_identity
    assert isinstance(build_identity(), EntraIdentity)
    monkeypatch.setenv("LORE_IDENTITY", "nothing")
    with pytest.raises(RuntimeError):
        build_identity()
