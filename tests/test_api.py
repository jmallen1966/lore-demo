from fastapi.testclient import TestClient

from app.api.app import app

client = TestClient(app)


def run(name, token=None, arguments=None, header="X-Lore-Token"):
    h = {header: token} if token else {}
    if header == "Authorization" and token:
        h = {"Authorization": f"Bearer {token}"}
    return client.post(f"/operations/{name}", json={"arguments": arguments or {}}, headers=h)


def test_health_counts_the_registry():
    assert client.get("/health").json()["operations"] >= 2


def test_a_viewer_runs_a_read_through_the_dispatcher():
    r = run("explore_get_status", "dev-viewer")
    assert r.status_code == 200 and r.json()["graph"] == "empty" and r.json()["entities"] == {}
    assert [g["group"] for g in r.json()["tools"]] == ["Explore", "My work"]        # every role decides its own proposals


def test_the_bearer_header_works_for_api_clients():
    assert run("explore_get_status", "dev-viewer", header="Authorization").status_code == 200


def test_no_token_is_401_and_the_role_matters():
    assert run("explore_get_status").status_code == 401
    r = run("explore_list_inventory", "dev-viewer")
    assert r.status_code == 403 and r.json()["error"] == "not_authorized"
    assert run("explore_list_inventory", "dev-admin").status_code == 200


def test_unknown_operation_and_invalid_input():
    assert run("explore_get_nothing", "dev-viewer").status_code == 404
    r = run("explore_get_status", "dev-viewer", {"bogus": 1})
    assert r.status_code == 400 and r.json()["error"] == "invalid_input" and "bogus" in r.json()["message"]


def test_an_error_the_operation_declares_carries_its_code_and_is_not_a_server_fault():
    """A job on the API acts on the code (the mapping job creates the draft it was told is missing)."""
    r = run("mapping_get_draft", "dev-admin", {"source": "nosuch", "dataset": "x"})
    assert r.status_code == 409 and r.json()["error"] == "no_such_draft" and "nosuch/x" in r.json()["message"]
