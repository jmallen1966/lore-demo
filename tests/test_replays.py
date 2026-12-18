"""Replays: the records as text with their manifest for the job, the replay filed as a proposal and read back as
sections, decided in the panel; and the job itself with a scripted model. Synthetic records only."""
import hashlib

import pytest

from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant import replays as job
from app.assistant.fake import FakeProvider
from app.assistant.provider import ModelReply
from app.shared.errors import OperationError
from tests.test_incidents import lake, who
from tests.test_onboarding import stack

REPLAY = """# INC0010001: thing-db connections exhausted

Connections on thing-db climbed to 94%. Ravi rolled the change back. About 45 minutes from the first alert.

All times are US Eastern.

## Timeline

| Step | Time | Kind | What happened |
|---|---|---|---|
| 1 | 09:10:00 | Alert | thing-db Database connections at 87%. |
| 1.1 | 09:15:00 | Result | thing-db connections at 94%. |
| 2 | 09:20:00 | Action | Ravi declared SEV2. Done. |
| 3 | 09:45:00 | Action | Ravi rolled back CHG0030005. Done. |
| 3.1 | 09:59:00 | Result | Connections back to normal. |

## Still open

- Problem PRB0040005 is open.

## Referenced

| Type | Name | Id | Steps |
|---|---|---|---|
| Service | thing-db | — | 1 |
| Person | Ravi | — | 2, 3 |
"""


def admin():
    return who("administrator")


def test_the_records_come_as_text_with_a_manifest_row_each():
    d = stack(lake(), InMemoryObjectStore())
    out = d.run(admin(), "incident_get_texts", {"number": "INC0010001"})
    assert [s["source"] for s in out["sources"]] == ["servicenow", "itsi", "pagerduty", "slack", "runbook", "postmortem"]
    t = out["sources"][0]
    assert t["key"] == "servicenow/incidents/INC0010001.json" and t["version_id"] == "v1" and t["read_at"]
    assert t["sha256"] == hashlib.sha256(t["text"].encode()).hexdigest() and t["size"] == len(t["text"].encode())
    assert '"number": "INC0010001"' in t["text"]


def test_a_replay_is_filed_as_a_proposal_and_read_back_as_sections():
    d = stack(lake(), InMemoryObjectStore())
    manifest = [{"source": "servicenow", "key": "servicenow/incidents/INC0010001.json", "version_id": "v1",
                 "sha256": "ab" * 32, "size": 10, "read_at": "2026-12-11T10:00:00+00:00"}]
    r = d.run(admin(), "incident_create_replay", {"number": "INC0010001", "text": REPLAY, "manifest": manifest,
                                                  "model": "claude-opus-5-5", "prompt_sha256": "cd" * 32})
    assert r["status"] == "proposed" and r["created_by"] == "r" and r["model"] == "claude-opus-5-5"
    assert r["title"] == "INC0010001: thing-db connections exhausted" and r["summary"].startswith("Connections on thing-db")
    assert [s["step"] for s in r["timeline"]] == ["1", "1.1", "2", "3", "3.1"]
    assert r["timeline"][2] == {"step": "2", "time": "09:20:00", "kind": "Action", "what": "Ravi declared SEV2. Done."}
    assert r["still_open"] == ["Problem PRB0040005 is open."]
    assert r["referenced"][1] == {"type": "Person", "name": "Ravi", "id": "—", "steps": "2, 3"}
    assert r["manifest"] == manifest
    got = d.run(who("reviewer"), "incident_get_replay", {"number": "INC0010001"})
    assert got["replay_id"] == r["replay_id"] and got["timeline"] == r["timeline"] and "text" not in got
    assert [t["replay"] for t in d.run(who("reviewer"), "incident_list_tickets", {})["tickets"]] == ["", "", "proposed"]   # newest first
    listed = d.run(who("reviewer"), "incident_list_replays", {})
    assert listed == {"total": 1, "offset": 0, "replays": [{"number": "INC0010001", "status": "proposed", "created": r["created"], "steps": 5}]}
    again = d.run(admin(), "incident_create_replay", {"number": "INC0010001", "text": REPLAY.replace("45 minutes", "50 minutes"),
                                                      "manifest": manifest, "model": "m", "prompt_sha256": "x"})
    assert again["replay_id"] > r["replay_id"]
    assert d.run(who("reviewer"), "incident_get_replay", {"number": "INC0010001"})["summary"].startswith("Connections on thing-db climbed to 94%. Ravi rolled the change back. About 50")


def test_the_text_is_kept_as_a_readable_file_beside_the_record():
    workspace = InMemoryObjectStore()
    d = stack(lake(), workspace)
    r = d.run(admin(), "incident_create_replay", {"number": "INC0010001", "text": REPLAY, "manifest": [], "model": "m", "prompt_sha256": "x"})
    keys = [i.key for i in workspace.list("replays/INC0010001/")]
    assert keys == [f"replays/INC0010001/{r['replay_id']}.json", f"replays/INC0010001/{r['replay_id']}.md"]
    assert workspace.get(keys[1]).decode() == REPLAY and b'"text"' not in workspace.get(keys[0])


def test_a_replay_is_decided_once_in_the_panel():
    d = stack(lake(), InMemoryObjectStore())
    args = {"number": "INC0010001", "text": REPLAY, "manifest": [], "model": "m", "prompt_sha256": "x"}
    d.run(admin(), "incident_create_replay", args)
    r = d.run(who("reviewer"), "incident_approve_replay", {"number": "INC0010001"})
    assert r["status"] == "approved" and r["decided_by"] == "r" and r["decided_at"]
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_reject_replay", {"number": "INC0010001"})
    assert e.value.code == "already_decided"
    d.run(admin(), "incident_create_replay", {**args, "number": "INC0010003"})
    assert d.run(who("reviewer"), "incident_reject_replay", {"number": "INC0010003"})["status"] == "rejected"
    assert [x["status"] for x in d.run(admin(), "incident_list_replays", {})["replays"]] == ["rejected", "approved"]


def test_what_is_not_a_replay_or_not_a_ticket_is_refused():
    d = stack(lake(), InMemoryObjectStore())
    base = {"manifest": [], "model": "m", "prompt_sha256": "x"}
    with pytest.raises(OperationError) as e:
        d.run(admin(), "incident_create_replay", {**base, "number": "INC0010001", "text": "# INC0010001: nothing\n\nno sections"})
    assert e.value.code == "bad_replay"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "incident_create_replay", {**base, "number": "INC0019999", "text": REPLAY})
    assert e.value.code == "no_such_ticket"
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_get_replay", {"number": "INC0010001"})
    assert e.value.code == "no_replay"


def test_the_job_s_operations_are_never_a_model_s():
    from app.wiring import build_registry
    from tests.lakefile import LAKE
    r = build_registry(lake(), InMemoryObjectStore(), lake=LAKE)
    names = {op.name for op in r.for_model(("administrator",))}
    assert {"incident_get_replay", "incident_list_replays"} <= names
    assert not names & {"incident_get_texts", "incident_create_replay", "incident_approve_replay", "incident_reject_replay"}


class CoreStub:
    def __init__(self):
        self.calls = []

    def run(self, name, arguments):
        self.calls.append((name, arguments))
        if name == "incident_get_texts":
            return {"number": arguments["number"], "sources": [
                {"source": "servicenow", "key": "servicenow/incidents/INC0010001.json", "version_id": "v1", "sha256": "a" * 64,
                 "size": 12, "read_at": "2026-12-11T10:00:00+00:00", "text": '{"number": 1}'},
                {"source": "slack", "key": "slack/channels/C1.json", "version_id": "", "sha256": "b" * 64,
                 "size": 7, "read_at": "2026-12-11T10:00:00+00:00", "text": '{"m": 1}'}]}
        return {"filed": arguments}


def reply(text, stop="end_turn"):
    return ModelReply(text=text, tool_calls=[], stop_reason=stop, blocks=[{"type": "text", "text": text}])


def test_the_job_sends_the_records_then_the_prompt_then_the_ask_and_files_the_reply_with_the_manifest():
    core, provider = CoreStub(), FakeProvider([reply(REPLAY)])
    filed = job.write_replay(core, provider, "INC0010001")["filed"]
    messages, tools, system = provider.calls[0]
    task = messages[0].text
    assert tools == [] and system is None and len(messages) == 1
    assert task.startswith("<records>\n<record ") and task.endswith(job.CLOSING)      # the long input first, the ask last
    assert "<record kind=\"ticket\" file=\"INC0010001.json\">\n{\"number\": 1}\n</record>" in task
    assert "<record kind=\"chat\" file=\"C1.json\">" in task
    assert task.index("</records>") < task.index(job.prompt_text().strip()) < task.index(job.CLOSING)
    assert filed["number"] == "INC0010001" and filed["text"] == REPLAY and filed["model"] == "fake"
    assert filed["prompt_sha256"] == hashlib.sha256(job.prompt_text().encode()).hexdigest()
    assert filed["manifest"] == [{"source": "servicenow", "key": "servicenow/incidents/INC0010001.json", "version_id": "v1",
                                  "sha256": "a" * 64, "size": 12, "read_at": "2026-12-11T10:00:00+00:00"},
                                 {"source": "slack", "key": "slack/channels/C1.json", "version_id": "", "sha256": "b" * 64,
                                  "size": 7, "read_at": "2026-12-11T10:00:00+00:00"}]
    assert [c[0] for c in core.calls] == ["incident_get_texts", "incident_create_replay"]


def test_a_cut_off_reply_is_a_failure_not_a_replay():
    core = CoreStub()
    with pytest.raises(RuntimeError):
        job.write_replay(core, FakeProvider([reply("# half", "max_tokens")]), "INC0010001")
    assert [c[0] for c in core.calls] == ["incident_get_texts"]


def test_a_job_runs_several_and_counts_them():
    import time
    core = CoreStub()
    jobs = job.Jobs(FakeProvider([reply(REPLAY), reply("not a replay"), reply(REPLAY)]), at_a_time=1)
    state = jobs.start(core, ["INC0010001", "INC0010002", "INC0010003"], owner="dev-reviewer")
    assert "owner" not in state
    for _ in range(100):
        s = jobs.status(state["job"], owner="dev-reviewer")
        if not s["running"]:
            break
        time.sleep(0.02)
    assert s["total"] == 3 and s["done"] == 3 and s["failed"] == []     # the stub core files anything; the core checks shape
    assert jobs.status("nope", owner="dev-reviewer") is None
    assert jobs.status(state["job"], owner="dev-admin") is None           # someone else's job: nothing, not even that it exists


def test_one_job_per_person_at_a_time():
    import threading
    gate = threading.Event()

    class Slow(FakeProvider):
        def complete(self, messages, tools, *, system=None, on_text=None):
            gate.wait(timeout=5)
            return super().complete(messages, tools, system=system, on_text=on_text)
    jobs = job.Jobs(Slow([reply(REPLAY), reply(REPLAY)]), at_a_time=1)
    first = jobs.start(CoreStub(), ["INC0010001"], owner="dev-reviewer")
    with pytest.raises(job.Busy):
        jobs.start(CoreStub(), ["INC0010002"], owner="dev-reviewer")        # theirs is still running
    other = jobs.start(CoreStub(), ["INC0010002"], owner="dev-admin")       # another person's is not counted against them
    gate.set()
    import time
    for _ in range(100):
        if not jobs.status(first["job"], owner="dev-reviewer")["running"] and not jobs.status(other["job"], owner="dev-admin")["running"]:
            break
        time.sleep(0.02)
    jobs.start(CoreStub(), ["INC0010003"], owner="dev-reviewer")            # done, so they may start another



def test_a_run_request_names_one_incident_a_rerun_or_all_without_a_replay():
    d = stack(lake(), InMemoryObjectStore())
    one = d.run(who("reviewer"), "incident_run_replay", {"number": "INC0010002"})
    assert one["numbers"] == ["INC0010002"] and one["count"] == 1 and one["skipped"] == 0 and one["request_id"]
    d.run(admin(), "incident_create_replay", {"number": "INC0010002", "text": REPLAY.replace("INC0010001", "INC0010002"),
                                              "manifest": [], "model": "m", "prompt_sha256": "x"})
    with pytest.raises(OperationError) as e:
        d.run(who("reviewer"), "incident_run_replay", {"number": "INC0010002"})
    assert e.value.code == "already_replayed"
    assert d.run(who("reviewer"), "incident_run_replay", {"number": "INC0010002", "rerun": True})["numbers"] == ["INC0010002"]
    rest = d.run(who("reviewer"), "incident_run_replay", {"all": True})
    assert rest["numbers"] == ["INC0010003", "INC0010001"] and rest["skipped"] == 1          # newest first, the replayed one left out
    every = d.run(who("reviewer"), "incident_run_replay", {"all": True, "rerun": True})
    assert every["numbers"] == ["INC0010002", "INC0010003", "INC0010001"] and every["skipped"] == 0
    for args, code in [({}, "invalid_input"), ({"number": "INC0010001", "all": True}, "invalid_input"),
                       ({"number": "INC0019999"}, "no_such_ticket"), ({"number": "nope"}, "bad_number")]:
        with pytest.raises(OperationError) as e:
            d.run(who("reviewer"), "incident_run_replay", args)
        assert e.value.code == code
    assert every["request_id"] > rest["request_id"] > one["request_id"]                       # each request is recorded


def test_a_run_request_names_several_incidents_together():
    d = stack(lake(), InMemoryObjectStore())
    some = d.run(who("reviewer"), "incident_run_replay", {"numbers": ["INC0010003", "INC0010001", "INC0010003"]})
    assert some["numbers"] == ["INC0010003", "INC0010001"] and some["count"] == 2 and some["skipped"] == 0   # as named, once each
    d.run(admin(), "incident_create_replay", {"number": "INC0010001", "text": REPLAY, "manifest": [], "model": "m", "prompt_sha256": "x"})
    part = d.run(who("reviewer"), "incident_run_replay", {"numbers": ["INC0010003", "INC0010001"]})
    assert part["numbers"] == ["INC0010003"] and part["skipped"] == 1                     # the replayed one is skipped, not refused
    again = d.run(who("reviewer"), "incident_run_replay", {"numbers": ["INC0010003", "INC0010001"], "rerun": True})
    assert again["numbers"] == ["INC0010003", "INC0010001"] and again["skipped"] == 0
    for args, code in [({"numbers": ["INC0010001"]}, "already_replayed"), ({"numbers": ["INC0010001"], "all": True}, "invalid_input"),
                       ({"number": "INC0010001", "numbers": ["INC0010003"]}, "invalid_input"),
                       ({"numbers": ["INC0010003", "INC0019999"]}, "no_such_ticket"), ({"numbers": ["nope"]}, "bad_number")]:
        with pytest.raises(OperationError) as e:
            d.run(who("reviewer"), "incident_run_replay", args)
        assert e.value.code == code


def test_the_starter_runs_the_job_for_the_incidents_the_core_named():
    import json
    from app.assistant.provider import ToolCall, ToolResult

    class Inner:
        def tools(self): return []
        def run(self, call):
            if call.name == "incident_run_replay":
                return ToolResult(call.id, json.dumps({"numbers": ["INC0010001", "INC0010003"], "count": 2}))
            return ToolResult(call.id, "{}")

    class Recording(job.Jobs):
        started = []
        def start(self, core, numbers, *, owner):
            if self.started:
                raise job.Busy("a replay job of yours is still running; ask again when it has finished")
            self.started.append((owner, numbers))
            return {"job": "j"}

    jobs = Recording(FakeProvider())
    starter = job.ReplayStarter(Inner(), jobs, CoreStub(), owner="dev-reviewer")
    starter.run(ToolCall("c1", "incident_get_records", {"number": "INC0010001"}))
    assert jobs.started == []
    starter.run(ToolCall("c2", "incident_run_replay", {"all": True}))
    assert jobs.started == [("dev-reviewer", ["INC0010001", "INC0010003"])]
    again = starter.run(ToolCall("c3", "incident_run_replay", {"all": True}))
    assert again.is_error and "still running" in again.content         # the model hears that nothing was started


def test_the_api_client_carries_the_code_the_core_named():
    """A job matches on the code (no_such_draft, no_template), never on the message's words."""
    from app.assistant.replays import CoreError, core_error
    e = core_error("mapping_get_draft", 409, '{"error": "no_such_draft", "message": "No mapping draft for a/b; create one."}')
    assert isinstance(e, CoreError) and (e.code, e.status, e.name) == ("no_such_draft", 409, "mapping_get_draft")
    assert str(e) == "mapping_get_draft: 409 no_such_draft: No mapping draft for a/b; create one."
    plain = core_error("x", 502, "Bad Gateway")
    assert plain.code == "" and str(plain) == "x: 502 Bad Gateway"
