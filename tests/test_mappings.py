"""The mapping job: code copies the template and checks it, the model is called only for what code cannot decide,
its additions are merged and saved, the checker's problems go back to it, and the preview is made; the job's tools
are never a model's. Scripted model, fake stores, synthetic data only."""
from __future__ import annotations

import time

import pytest

from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant import mappings as job
from app.assistant.replays import CoreError
from app.assistant.fake import FakeProvider
from app.assistant.provider import ModelReply
from app.shared.context import RequestContext
from app.shared.errors import OperationError
from tests.test_onboarding import CMDB, admin, cmdb_mapping, nested_lake, stack


class DispatcherCore:
    """The core as the job sees it: every call runs through the dispatcher as the person, and a refusal is a
    CoreError carrying the code, as the API client raises it."""

    def __init__(self, d, ctx):
        self.d, self.ctx, self.calls = d, ctx, []

    def run(self, name, arguments):
        self.calls.append(name)
        try:
            return self.d.run(self.ctx, name, arguments)
        except OperationError as e:
            raise CoreError(name, 409, e.code, str(e)) from None


def person():
    return RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")


def reply(text, stop="end_turn"):
    return ModelReply(text=text, tool_calls=[], stop_reason=stop, blocks=[{"type": "text", "text": text}])


def answer(mapping_yaml: str, questions: str = "No open questions") -> ModelReply:
    return reply(f"<mapping>\n{mapping_yaml}\n</mapping>\n<open_questions>\n{questions}\n</open_questions>")


def test_the_template_is_copied_and_checked_by_code_and_the_model_is_asked_only_for_the_gaps():
    d = stack(nested_lake(), InMemoryObjectStore())
    core = DispatcherCore(d, person())
    gaps = d.run(admin(), "mapping_create_draft", CMDB)["gaps"]           # what the template lacks on this pull
    d = stack(nested_lake(), InMemoryObjectStore())                        # again, for the job to do itself
    core = DispatcherCore(d, person())
    assert {(g["field"], g["column"].split(".")[-1]) for g in gaps} == {("tier", "busines_criticality"), ("name", "name")}   # this pull lacks the tier and the names of the referenced groups and people
    assert len(gaps) == len({(g["field"], g["column"]) for g in gaps})                                   # once each, though three fields read the tier column
    additions = "\n".join(f"  - table: {g['table']}\n    field: {g['field']}\n    gap: missing_column\n    source: {'skip' if g['field'] == 'tier' else 'name'}" for g in gaps)
    provider = FakeProvider([answer(f"additions:\n{additions}", "- cmdb: is attributes.owned_by a person or a team? The template reads it as a person.")])
    out = job.write_mapping(core, provider, "servicenow", "cmdb")
    assert (out["template"], out["model_calls"], out["problems"], out["open_questions"], out["previewed"]) == (True, 1, 0, 1, True)
    assert core.calls == ["mapping_get_source_profile", "explore_get_schema", "mapping_get_draft", "mapping_create_draft",
                          "mapping_update_draft", "mapping_preview_draft"]
    task = provider.calls[0][0][0].text
    for tag in ("<dataset>", "<profile>", "<schema>", "<mode>\ngaps\n</mode>", "<gaps>", "<template_rules>"):
        assert tag in task
    assert task.index("</template_rules>") < task.index(job.prompt_text().strip()) < task.index(job.CLOSING["gaps"])   # input first, the ask last
    assert "table cmdb:" in task and "sys_class_name: text" in task and "entity type Service:" in task
    draft = d.run(admin(), "mapping_get_draft", CMDB)
    assert draft["status"] == "tested" and draft["gaps"] == [] and draft["open_questions"] == ["cmdb: is attributes.owned_by a person or a team? The template reads it as a person."]
    fields = [f for e in draft["mapping"]["entities"] for f in e["fields"]]
    assert [f["target"] for f in fields if f["source"] == "skip"] == ["tier", "tier", "tier"]           # the skip landed on every field reading the tier column
    assert not any(f["source"] == "attributes.owned_by.name" for f in fields)                           # the replacement column landed too
    assert d.run(admin(), "mapping_preview_draft", CMDB)["open_questions"] == draft["open_questions"]


def test_a_draft_with_problems_goes_back_to_the_model_to_fix_twice_at_most():
    import yaml
    d = stack(nested_lake(), InMemoryObjectStore())
    core = DispatcherCore(d, person())
    whole = cmdb_mapping()
    broken = yaml.safe_load(yaml.safe_dump(whole))
    broken["entities"][2]["fields"][1]["target"] = "label"                 # the Agreement has no such field
    d.run(admin(), "mapping_create_draft", broken)
    provider = FakeProvider([answer(yaml.safe_dump(broken, sort_keys=False)), answer(yaml.safe_dump(whole, sort_keys=False))])
    out = job.write_mapping(core, provider, "servicenow", "cmdb")
    assert (out["model_calls"], out["problems"], out["previewed"]) == (2, 0, True)   # the first fix left the problem, the second cleared it
    assert core.calls == ["mapping_get_source_profile", "explore_get_schema", "mapping_get_draft", "mapping_update_draft",
                          "mapping_update_draft", "mapping_preview_draft"]
    task = provider.calls[0][0][0].text
    assert "<mode>\nfix\n</mode>" in task and "<problems>\n- entities on cmdb.commitments, field label: Agreement (sla) has no field label" in task
    assert d.run(admin(), "mapping_get_draft", CMDB)["mapping"]["entities"][2]["fields"][1]["target"] == "measures"
    still = FakeProvider([answer(yaml.safe_dump(broken, sort_keys=False))] * 3)
    d.run(admin(), "mapping_update_draft", broken)
    out = job.write_mapping(core, still, "servicenow", "cmdb")
    assert (out["model_calls"], out["problems"], out["previewed"]) == (2, 1, False)   # two rounds, then the draft stays with its problem


def test_the_whole_mode_pins_the_dataset_and_schema_version_and_a_cut_off_reply_is_a_failure():
    class CoreStub:
        def __init__(self):
            self.calls = []

        def run(self, name, arguments):
            self.calls.append((name, arguments))
            if name == "mapping_get_source_profile":
                return {"source": "hrsystem", "dataset": "people", "snapshot": "", "skipped": [],
                        "tables": [{"name": "people", "file": "people.json", "rows": 3, "columns_with_values": 2, "empty_columns": ["x"],
                                    "columns": [{"name": "id", "kind": "text", "filled": 3, "distinct": 3},
                                                {"name": "team", "kind": "text", "filled": 3, "distinct": 2, "values": {"Payments": 2, "Cards": 1}}]}]}
            if name == "explore_get_schema":
                return {"version": 1, "system_fields": {"id": "x"}, "entity_types": {
                    "Contact": {"description": "A person or a team.", "fields": {"name": {"description": "", "required": True}, "kind": {"description": ""}},
                                "kinds": {"person": {"description": "", "fields": {}}, "team": {"description": "", "fields": {"email": {"description": ""}}}}}},
                    "relationship_types": {"BELONGS_TO": {"description": "Membership.", "connects": [{"from": "Contact", "to": "Contact"}], "properties": {}}}}
            if name == "mapping_get_draft":
                raise CoreError("mapping_get_draft", 409, "no_such_draft", "none")
            if name == "mapping_create_draft" and "entities" not in arguments:
                raise CoreError("mapping_create_draft", 409, "no_template", "none ships")
            return {"version": "v1", "problems": [], "gaps": [], "open_questions": arguments.get("open_questions", []), "template": False,
                    "status": "draft", "mapping": arguments}
    core = CoreStub()
    provider = FakeProvider([answer("source: wrong\ndataset: other\nschema_version: 9\nentities:\n  - table: people\n    key: id\n    target: Contact/person\n"
                                    "    fields:\n      - {target: name, source: id}\n", "- people: is team a Contact/team of its own?")])
    out = job.write_mapping(core, provider, "hrsystem", "people")
    created = next(a for n, a in core.calls if n == "mapping_create_draft" and "entities" in a)
    assert (created["source"], created["dataset"], created["schema_version"]) == ("hrsystem", "people", 1)   # pinned by code, whatever the model wrote
    assert created["open_questions"] == ["people: is team a Contact/team of its own?"] and created["entities"][0]["target"] == "Contact/person"
    assert out["previewed"] and out["model_calls"] == 1 and [n for n, _ in core.calls][-1] == "mapping_preview_draft"
    task = provider.calls[0][0][0].text
    assert "<mode>\nwhole\n</mode>" in task and "team: text, 3 filled, 2 distinct; values: Payments (2 rows), Cards (1 rows)" in task
    assert "fields of Contact/team only: email" in task and "relationship type BELONGS_TO: Membership. Connects Contact -> Contact." in task
    assert "kind" not in task.split("entity type Contact")[1].split("\n")[2]           # the kind field is left out: the route sets it
    with pytest.raises(RuntimeError):
        job.write_mapping(CoreStub(), FakeProvider([reply("<mapping>\nsource: x", "max_tokens")]), "hrsystem", "people")


def test_a_change_is_applied_to_the_existing_mapping_and_a_remap_rechecks_it_against_the_pull_named():
    import yaml
    lake = nested_lake()
    newest, older = "cmdb-20261208T000000Z", "cmdb-20261101T000000Z"
    for o in list(lake.list(f"servicenow/cmdb/{newest}/")):
        lake.seed(o.key.replace(newest, older), lake.get(o.key) or b"")
    d = stack(lake, InMemoryObjectStore())
    core = DispatcherCore(d, person())
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    changed = cmdb_mapping()
    changed["entities"][0]["route"]["values"]["cmdb_ci_appl"] = "skip"
    provider = FakeProvider([answer(yaml.safe_dump(changed, sort_keys=False))])
    out = job.write_mapping(core, provider, "servicenow", "cmdb", change="Drop the cmdb_ci_appl class; those are not services here.")
    task = provider.calls[0][0][0].text
    assert "<mode>\nchange\n</mode>" in task and "<change_request>\nDrop the cmdb_ci_appl class; those are not services here.\n</change_request>" in task
    assert "<current_mapping>" in task and "cmdb_ci_appl: Service/technical" in task
    assert out["previewed"] and d.run(admin(), "mapping_get_draft", CMDB)["mapping"]["entities"][0]["route"]["values"]["cmdb_ci_appl"] == "skip"
    before = core.calls[:]
    out = job.write_mapping(core, FakeProvider([]), "servicenow", "cmdb", snapshot=older)        # a remap: no model call
    assert out["model_calls"] == 0 and core.calls[len(before):] == ["mapping_get_source_profile", "explore_get_schema", "mapping_get_draft",
                                                                      "mapping_update_draft", "mapping_preview_draft"]
    assert d.run(admin(), "mapping_get_draft", CMDB)["checked_against"] == older


def test_the_reply_is_parsed_and_additions_merge_into_the_rules_they_name_or_are_returned():
    doc, questions = job.parse_reply("text before\n<mapping>\nadditions:\n  - {table: cmdb, column: c, gap: route_value, value: v, target: Service/business}\n"
                                     "</mapping>\n<open_questions>\n- one\n- two\nNo open questions\n</open_questions>")
    assert doc["additions"][0]["target"] == "Service/business" and questions == ["one", "two"]
    with pytest.raises(RuntimeError):
        job.parse_reply("no blocks here")
    mapping = {"entities": [{"table": "cmdb", "key": "k", "route": {"column": "c", "values": {"a": "Service/business"}},
                             "fields": [{"target": "tier", "source": "t", "lookup": {"1": "gold"}}, {"target": "description", "source": "d"}]}]}
    merged, unapplied = job.merge_additions(mapping, [
        {"table": "cmdb", "column": "c", "gap": "route_value", "value": "b", "target": "skip"},
        {"table": "cmdb", "field": "tier", "gap": "lookup_value", "value": "2", "stored": "silver"},
        {"table": "cmdb", "field": "description", "gap": "missing_column", "source": "u_desc"},
        {"table": "cmdb", "field": "nope", "gap": "missing_column", "source": "x"},
        {"table": "other", "column": "c", "gap": "route_value", "value": "z", "target": "Role"},
        "junk"])
    e = merged["entities"][0]
    assert e["route"]["values"] == {"a": "Service/business", "b": "skip"} and e["fields"][0]["lookup"] == {"1": "gold", "2": "silver"}
    assert e["fields"][1]["source"] == "u_desc" and len(unapplied) == 3


def test_a_job_runs_in_the_background_one_per_person_and_its_progress_is_its_owners():
    d = stack(nested_lake(), InMemoryObjectStore())
    d.run(admin(), "mapping_create_draft", cmdb_mapping())                     # consistent: the job needs no model call
    jobs = job.MappingJobs(FakeProvider([]))
    state = jobs.start(DispatcherCore(d, person()), {"source": "servicenow", "dataset": "cmdb"}, owner="dev-admin")
    assert "owner" not in state and state["running"]
    for _ in range(200):
        s = jobs.status(state["job"], owner="dev-admin")
        if not s["running"]:
            break
        time.sleep(0.02)
    assert s["stage"] == "done" and s["failed"] == "" and s["result"]["previewed"] and s["result"]["model_calls"] == 0
    assert jobs.status(state["job"], owner="dev-reviewer") is None and jobs.status("nope", owner="dev-admin") is None
    failing = jobs.start(DispatcherCore(d, person()), {"source": "servicenow", "dataset": "nope"}, owner="dev-admin")
    for _ in range(200):
        s = jobs.status(failing["job"], owner="dev-admin")
        if not s["running"]:
            break
        time.sleep(0.02)
    assert "no_such_dataset" in s["failed"] and s["result"] is None


def test_the_jobs_operations_are_never_a_models_and_the_template_tool_is_gone():
    from app.wiring import build_registry
    from tests.lakefile import LAKE
    r = build_registry(nested_lake(), InMemoryObjectStore(), lake=LAKE)
    names = {op.name for op in r.for_model(("administrator",))}
    assert "explore_list_inventory" in names and "ingest_list_rejects" in names
    assert not names & {"mapping_get_source_profile", "mapping_get_draft", "mapping_create_draft", "mapping_update_draft",
                        "mapping_preview_draft", "mapping_approve_draft"}
    assert r.get("mapping_get_source_template") is None
    assert all(r.get(n).exposure == "panel" for n in ("mapping_get_source_profile", "mapping_get_draft", "mapping_create_draft",
                                                        "mapping_update_draft", "mapping_preview_draft"))
