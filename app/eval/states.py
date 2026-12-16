"""The estates the Mapping and Ingest tasks start from, built through the real operations so each is a state the
product itself can reach: no mapping yet; a draft with a problem the checker reports; a consistent draft not yet
previewed; a tested draft waiting for a person; an approved mapping; and a load done, with rows rejected."""
from __future__ import annotations

import json

from ..core.dispatcher import Dispatcher
from ..shared.context import RequestContext
from .seed import cmdb_mapping

CMDB = {"source": "servicenow", "dataset": "cmdb"}
STATES = ("", "none", "draft_problems", "draft_ok", "tested", "active", "loaded")


def prepare(dispatcher: Dispatcher, state: str, user: str = "eval-administrator") -> None:
    if state not in STATES:
        raise ValueError(f"no such state {state!r}; one of {STATES[1:]}")
    if state in ("", "none"):
        return
    agent = RequestContext(user_id=user, roles=("administrator",), client_id="eval", channel="eval", calling_agent="assistant")
    person = RequestContext(user_id=user, roles=("administrator",), client_id="eval", channel="panel")
    if state == "draft_problems":
        bad = json.loads(json.dumps(cmdb_mapping()))
        bad["entities"][0]["route"]["values"]["cmdb_ci_appl"] = "Gadget/technical"      # no such type
        dispatcher.run(agent, "mapping_create_draft", bad)
        return
    dispatcher.run(agent, "mapping_create_draft", cmdb_mapping())
    if state == "draft_ok":
        return
    dispatcher.run(agent, "mapping_preview_draft", CMDB)
    if state == "tested":
        return
    dispatcher.run(person, "mapping_approve_draft", {**CMDB, "first_for": []})
    if state == "active":
        return
    dispatcher.run(person, "ingest_run_loads", {"datasets": [CMDB]})
