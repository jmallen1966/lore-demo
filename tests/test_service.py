import json

from fastapi.testclient import TestClient

from app.assistant.service import app

client = TestClient(app)


def events(r) -> list[dict]:
    assert r.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[len("data: "):]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_health_names_the_provider():
    assert client.get("/health").json() == {"ok": True, "provider": "fake"}


def test_send_message_streams_the_steps_then_a_structured_reply():
    r = client.post("/conversations/c1/messages", json={"text": "who owns billing?"})
    assert r.status_code == 200
    got = events(r)
    assert [e["event"] for e in got] == ["reply"]          # the fake model calls no tools
    body = got[-1]
    assert body["text"] == "Fake model. You said: who owns billing?"
    assert body["views"] == [] and body["actions"] == [] and body["trace"] == []


def test_the_token_is_forwarded_not_interpreted():
    """The service runs one assistant per person; two people never share an MCP connection."""
    from app.assistant.service import assistants
    _, a = assistants.for_token("dev-viewer")
    _, b = assistants.for_token("dev-editor")
    assert a is not b and assistants.for_token("dev-viewer")[1] is a


def test_a_conversation_id_names_a_thread_of_the_callers_own_never_another_persons():
    """Two callers using the same conversation id: the second never sees the first's history."""
    from app.assistant.service import assistants
    client.post("/conversations/shared/messages", json={"text": "the admin's secret question"},
                headers={"X-Lore-Token": "dev-admin"})
    client.post("/conversations/shared/messages", json={"text": "hello from nobody"})      # no token at all
    messages = assistants.provider.calls[-1][0]
    assert [m.text for m in messages if m.role == "user"] == ["hello from nobody"]
    client.post("/conversations/shared/messages", json={"text": "again"}, headers={"X-Lore-Token": "dev-admin"})
    assert [m.text for m in assistants.provider.calls[-1][0] if m.role == "user"] == ["the admin's secret question", "again"]


def test_with_a_core_behind_it_the_person_is_who_the_core_names_and_nobody_is_refused(mcp_url, monkeypatch):
    from app.assistant import service
    monkeypatch.setattr(service.config, "mcp_url", lambda: mcp_url)
    monkeypatch.setattr(service, "AT_MOST", 1)
    held = service.Assistants()
    import pytest
    with pytest.raises(service.Unknown):
        held.for_token("nobody-the-core-knows")
    user, a = held.for_token("dev-viewer")
    assert user == "dev-viewer" and a.tools.who() == "dev-viewer"
    assert held.for_token("dev-viewer")[1] is a                     # same person, same token: the connection is kept
    user2, b = held.for_token("dev-editor")                         # a second person pushes the first out (AT_MOST=1)
    assert user2 == "dev-editor" and list(held._by_user) == ["dev-editor"]
    for _, (_, x) in held._by_user.items():
        x.tools.close()
    test_client = TestClient(service.app)
    monkeypatch.setattr(service, "assistants", held)
    assert test_client.post("/conversations/c/messages", json={"text": "hi"},
                            headers={"X-Lore-Token": "nobody-the-core-knows"}).status_code == 401


def test_the_system_prompt_file_is_sent_on_every_call():
    from app.assistant.service import SYSTEM_PROMPT, assistants
    client.post("/conversations/c2/messages", json={"text": "hi"}, headers={"X-Lore-Token": "dev-viewer"})
    sent = assistants.provider.calls[-1][2]
    assert sent == SYSTEM_PROMPT.read_text().strip() and "plainly" in sent


def test_a_jobs_progress_is_its_owners_and_needs_a_token():
    from app.assistant.service import assistants
    state = assistants.jobs._jobs
    state["j1"] = {"job": "j1", "owner": assistants.for_token("dev-reviewer")[0], "total": 1, "done": 1, "failed": [], "running": False}
    assert client.get("/replays/j1", headers={"X-Lore-Token": "dev-reviewer"}).json()["done"] == 1
    assert client.get("/replays/j1", headers={"X-Lore-Token": "dev-admin"}).status_code == 404   # someone else: nothing
    assert client.get("/replays/j1").status_code == 404                                           # no token: nothing


def test_a_mapping_jobs_progress_is_its_owners_and_needs_a_token():
    from app.assistant.service import assistants
    state = assistants.mappings._jobs
    state["m1"] = {"job": "m1", "owner": assistants.for_token("dev-admin")[0], "source": "servicenow", "dataset": "cmdb",
                   "stage": "done", "running": False, "failed": "", "result": None}
    assert client.get("/mappings/m1", headers={"X-Lore-Token": "dev-admin"}).json()["stage"] == "done"
    assert client.get("/mappings/m1", headers={"X-Lore-Token": "dev-reviewer"}).status_code == 404   # someone else: nothing
    assert client.get("/mappings/m1").status_code == 404                                             # no token: nothing


def test_the_chat_about_a_mapping_goes_to_the_mapping_model_with_the_mappings_state(monkeypatch):
    """While a mapping is on the canvas the panel posts the person's words here; the talk is theirs for that dataset."""
    import json
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.assistant import service
    from app.assistant.fake import FakeProvider
    from tests.test_mappings import DispatcherCore, person, reply
    from tests.test_onboarding import admin, cmdb_mapping, nested_lake, stack
    d = stack(nested_lake(), InMemoryObjectStore())
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    core = DispatcherCore(d, person())
    monkeypatch.setattr(service, "ApiCore", lambda url, token: core)
    owner = service.assistants.for_token("dev-admin")[0]
    service.assistants.mappings._talks.pop((owner, "servicenow", "cmdb"), None)
    service.assistants.mappings.provider = FakeProvider([reply("It maps the cmdb table onto services, people and teams.")])
    r = client.post("/mappings/servicenow/cmdb/messages", json={"text": "what does it map?"}, headers={"X-Lore-Token": "dev-admin"})
    events = [json.loads(line[6:]) for line in r.text.split("\n") if line.startswith("data: ")]
    assert [e["stage"] for e in events if e["event"] == "stage"][:3] == ["reading", "previewing", "thinking"]
    assert events[-1]["event"] == "reply" and events[-1]["text"] == "It maps the cmdb table onto services, people and teams." and not events[-1]["changed"]
    talk = service.assistants.mappings._talks[(owner, "servicenow", "cmdb")]
    assert talk.transcript == [("person", "what does it map?"), ("you", "It maps the cmdb table onto services, people and teams.")]
    assert "mapping_update_draft" not in core.calls
    other = service.assistants.for_token("dev-reviewer")[0]
    service.assistants.mappings.provider = FakeProvider([reply("Nothing yet from me.")])
    client.post("/mappings/servicenow/cmdb/messages", json={"text": "and for me?"}, headers={"X-Lore-Token": "dev-reviewer"})
    assert service.assistants.mappings._talks[(other, "servicenow", "cmdb")].transcript[0] == ("person", "and for me?")   # a talk of their own
    assert talk.transcript[-1] == ("you", "It maps the cmdb table onto services, people and teams.")                      # this one untouched


def test_the_load_route_talks_to_the_replay_load_assistant_as_the_person_about_one_incident():
    """The chat's turn while a load is on the canvas: the replay-load assistant's loop, its own prompt with the
    incident named at the end, one conversation per person and incident; a bad number is no route."""
    from app.assistant.service import assistants
    r = client.post("/loads/INC0010001/messages", json={"text": "go"}, headers={"X-Lore-Token": "dev-admin"})
    assert r.status_code == 200
    got = events(r)
    assert got[-1]["event"] == "reply" and got[-1]["text"] == "Fake model. You said: go"
    system = assistants.loads.provider.calls[-1][2]
    assert system.startswith("You load one incident's replay onto Lore's graph") and system.rstrip().endswith("of incident INC0010001.")
    client.post("/loads/INC0010001/messages", json={"text": "next"}, headers={"X-Lore-Token": "dev-admin"})
    assert [m.text for m in assistants.loads.provider.calls[-1][0] if m.role == "user"] == ["go", "next"]
    assert client.post("/loads/nope/messages", json={"text": "go"}, headers={"X-Lore-Token": "dev-admin"}).status_code == 404
