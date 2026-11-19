"""The expert interview: plumbing only, the interviewer scripted. Starting puts the newest build In review; a confirmed
change is a new build, In review; approving marks every guardrail entry and the labels Approved, in code."""
import json

import pytest
from langchain_core.messages import AIMessage

from lore import config
from lore.engine import gateway, interview, lifecycle, virtual_runbook
from lore.storage import lake, set_store
from lore.storage.local import LocalStore

GATES = "group: G\nconstraints:\n  - id: raise-a-limit\n    kind: never\n    approval_state: candidate\n"
PROC = "## Triage\n1. **Check it** · `check-it` · 2 of 2\n"


@pytest.fixture()
def built(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(tmp_path / "records"))
    lake.put("groups/a-type-T1/group.json", json.dumps({"id": "T1", "label": "A type", "folder": "groups/a-type-T1/",
                                                        "members": ["I1", "I2"], "selected": ["I1", "I2"]}))
    folder = "groups/a-type-T1/virtual-runbooks/virtual-runbook-20260101T000000Z/"
    brief = {"id": "brief-1", "incidents": ["I1", "I2"], "brief": "the brief"}
    lake.put(folder + "brief.json", json.dumps(brief))
    lake.put(folder + "gates.json", json.dumps({"id": "gates-20260101T000000Z", "brief": "brief-1", "gates": GATES,
                                                "model": "m"}))
    lake.put(folder + "procedure.json", json.dumps({"id": "procedure-20260101T000000Z", "brief": "brief-1",
                                                    "gates": "gates-20260101T000000Z", "procedure": PROC, "model": "m",
                                                    "check": {"cited": [], "outside_group": []}}))
    lake.put(folder + "audit.json", json.dumps({"id": "audit-20260101T000000Z", "audit": "## Appendix C. Open questions\n- why?",
                                                "model": "m"}))
    lake.put(folder + "virtual-runbook.md", "x")
    script: list = []

    def converse(messages, model, tools, max_tokens=8000, effort="medium"):
        return script.pop(0)
    monkeypatch.setattr(gateway, "converse", converse)
    yield script
    set_store(None)


def tool(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"t-{name}"}])


def test_an_interview_reviews_changes_and_approves(built):
    script = built
    script += [AIMessage("This is a type of incident. What made you check it?")]
    v = interview.start("T1", "Dana", "database on-call")
    assert v["state"] == "open" and v["conversation"][-1]["who"] == "interviewer"
    first = v["from"]
    assert lifecycle.label("T1", first, "procedure") == "in_review" and lifecycle.label("T1", first, "gates") == "in_review"

    change = dict(artefact="playbook", identifier="check-it", now="1. **Check it** · `check-it` · 2 of 2",
                  proposed="1. **Check it first** · `check-it` · 2 of 2 · from the expert", reason="the expert said so")
    script += [tool("propose_change", **change), AIMessage("Shall I change it so?")]
    v = interview.say("T1", v["id"], "We always check it first.")
    assert any("proposal" in e for e in v["shown"]) and v["build"] == first        # proposed, nothing saved
    assert v["pending"]["proposed"] == change["proposed"] and v["focus"]["part"] == "playbook"   # shown in place
    script += [tool("save_change", **change), AIMessage("Saved. Next question.")]
    v = interview.say("T1", v["id"], "Yes, change it.")
    saved = v["build"]
    assert v["pending"] is None and v["focus"] == {"build": saved, "part": "playbook", "identifier": "check-it",
                                                   "mark": change["proposed"]}
    assert saved != first and "Check it first" in virtual_runbook.load("T1", saved)["procedure"]["procedure"]
    assert lifecycle.label("T1", saved, "procedure") == "in_review" and len(v["changes"]) == 1

    script += [tool("save_change", **{**change, "now": "not in the text"}), AIMessage("Let me quote it properly.")]
    v = interview.say("T1", v["id"], "Also that.")
    assert v["build"] == saved and len(v["changes"]) == 1                          # a misquote is refused

    script += [tool("show_artefact", artefact="guardrails"), AIMessage("Here they are. Do you approve?")]
    v = interview.say("T1", v["id"], "Show me the guardrails.")
    assert {"show": "guardrails", "build": saved, "identifier": None} in v["shown"]
    assert v["focus"]["part"] == "guardrails"
    script += [tool("finish", approved=True, summary="one change"), AIMessage("Thank you.")]
    v = interview.say("T1", v["id"], "I approve both.")
    final = v["build"]
    assert v["state"] == "approved" and final != saved
    assert "approval_state: approved" in virtual_runbook.load("T1", final)["gates"]["gates"]
    assert lifecycle.label("T1", final, "gates") == "approved" and lifecycle.label("T1", final, "procedure") == "approved"
    assert lifecycle.current("T1", "procedure", virtual_runbook.names("T1")) == final
    with pytest.raises(ValueError):
        interview.say("T1", v["id"], "one more thing")


def test_a_paused_interview_resumes(built):
    script = built
    script += [AIMessage("First question?")]
    v = interview.start("T1", "Dana", "database on-call")
    assert interview.pause("T1", v["id"])["state"] == "paused"
    assert interview.current("T1")["id"] == v["id"]
    with pytest.raises(ValueError):
        interview.start("T1", "Sam", "lead")                                         # resume, don't start another
    script += [AIMessage("Welcome back. Where were we?")]
    v = interview.say("T1", v["id"], "I'm back.")
    assert v["state"] == "open" and [m["who"] for m in v["conversation"]] == ["interviewer", "expert", "interviewer"]
    assert lifecycle.label("T1", v["from"], "gates") == "in_review"                 # still In review
