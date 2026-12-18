import pytest

from app.adapters.fakes.audit import InMemoryAuditSink
from app.adapters.fakes.graph import InMemoryGraphStore
from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.assistant.mcp_tools import MCPTools, http_connect
from app.assistant.provider import ToolCall
from app.core.dispatcher import Dispatcher
from app.core.ports.graph import Scope
from app.core.services.onboarding.mapping import Draft, with_status
from app.core.dispatcher.pending import PendingActions
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from app.wiring import build_registry


def admin():
    return RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="t")


def stack(lake, work, graph=None, audit=None, config=None):
    """The registry and dispatcher with pending actions wired, as app/wiring.py has them, on the tests' lake file."""
    from tests.lakefile import LAKE
    graph = graph if graph is not None else InMemoryGraphStore()
    actions = PendingActions(work, graph)
    return Dispatcher(build_registry(lake, work, graph, config or LAKE), audit or InMemoryAuditSink(), actions)


def commit(d, c, name, args):
    """A confirm-tier call as the person makes it: proposed, then committed by the same person in the panel."""
    out = d.run(c, name, args)
    return d.run(c, "review_approve_action", {"action_id": out["pending_action"]})["result"]


def test_list_sources_shows_the_lake_files_inventory_datasets_and_names_the_incidents_ones_apart():
    lake = InMemoryObjectStore(read_only=True)
    for key in ["servicenow/cmdb/cmdb-20261203T174531Z/cmdb_ci_appl.json",
                "servicenow/cmdb/cmdb-20261203T174531Z/business_unit.json",
                "servicenow/cmdb/cmdb-20261101T000000Z/cmdb_ci_appl.json",
                "workday/workers/workers-20261203T180643Z/workers.json",
                "hrsystem/people/people.json", "hrsystem/people/teams.json",
                "slack/channels/C1.json", "servicenow/incidents/INC0010001.json",
                "stray.txt", "itsi/notes.md", "unlisted/thing/t-1/a.json"]:
        lake.seed(key, b"12345")
    out = stack(lake, InMemoryObjectStore()).run(admin(), "explore_list_inventory", {})
    # every inventory entry of the file, listed or not yet landed; incidents datasets, strays and unlisted folders never
    assert [(s["name"], [d["name"] for d in s["datasets"]]) for s in out["sources"]] == [
        ("backstage", ["catalog"]), ("hrsystem", ["people"]), ("itsi", ["services"]), ("pagerduty", ["oncall"]),
        ("servicenow", ["cmdb"]), ("terraform", ["state"]), ("workday", ["workers"])]
    assert out["incidents"] == [{"source": "confluence", "dataset": "pages"}, {"source": "itsi", "dataset": "episodes"},
                             {"source": "pagerduty", "dataset": "incidents"}, {"source": "servicenow", "dataset": "incidents"},
                             {"source": "slack", "dataset": "channels"}]
    by = {s["name"]: s["datasets"][0] for s in out["sources"]}
    assert by["servicenow"].pop("template_targets")[:3] == ["Service/business", "Service/offering", "Service/technical"]   # what the template produces
    assert by["hrsystem"].pop("template_targets") == []
    assert by["servicenow"] == {"name": "cmdb", "template": True, "mapping": "none", "mapping_version": "", "problems": 0, "open_questions": 0,
                                "loads": 0, "last_load": None,
                                "pulls": [{"name": "cmdb-20261203T174531Z", "load": None}, {"name": "cmdb-20261101T000000Z", "load": None}]}
    assert by["hrsystem"]["pulls"] == [{"name": "", "load": None}] and by["hrsystem"]["template"] is False   # flat: one set of files
    assert by["itsi"]["pulls"] == [] and by["pagerduty"]["pulls"] == []                                      # nothing landed yet


def test_an_incidents_dataset_is_never_profiled_mapped_or_loaded():
    lake = InMemoryObjectStore(read_only=True)
    lake.seed("servicenow/incidents/INC0010001.json", b"{}")
    d = stack(lake, InMemoryObjectStore())
    for name, args in [("mapping_get_source_profile", {"source": "servicenow", "dataset": "incidents"}),
                       ("mapping_create_draft", {**cmdb_mapping(), "dataset": "incidents"}),
                       ("mapping_get_source_profile", {"source": "unlisted", "dataset": "thing"})]:
        with pytest.raises(OperationError) as e:
            d.run(admin(), name, args)
        assert e.value.code == "no_such_dataset"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "incidents"})
    assert "is an incidents dataset" in str(e.value) and "today" in str(e.value)


def test_list_sources_says_what_lore_has_done_with_each_dataset():
    from app.adapters.fakes.graph import InMemoryGraphStore
    lake = nested_lake()
    newest, older = "cmdb-20261208T000000Z", "cmdb-20261101T000000Z"
    for o in list(lake.list(f"servicenow/cmdb/{newest}/")):                    # the same files again as an older pull
        lake.seed(o.key.replace(newest, older), lake.get(o.key) or b"")
    d = stack(lake, InMemoryObjectStore(), InMemoryGraphStore())
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    row = lambda: next(s for s in d.run(admin(), "explore_list_inventory", {})["sources"] if s["name"] == "servicenow")["datasets"][0]   # noqa: E731
    draft = d.run(admin(), "mapping_create_draft", cmdb_mapping())
    assert (row()["mapping"], row()["mapping_version"], row()["problems"], row()["loads"]) == ("draft", draft["version"], 0, 0)
    d.run(admin(), "mapping_preview_draft", CMDB)
    assert row()["mapping"] == "tested"
    d.run(person, "mapping_approve_draft", CMDB)
    assert row()["mapping"] == "active" and row()["last_load"] is None
    run = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]
    d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})
    r = row()
    assert r["loads"] == 2 and r["last_load"]["run_id"] > run["run_id"] and r["last_load"]["status"] == "applied"
    assert r["last_load"]["by_target"]["Service/technical"] == 10 and r["pulls"][0]["load"] == r["last_load"]   # the whole run record, per pull
    assert r["last_load"]["snapshot"] == r["pulls"][0]["name"] == newest and r["pulls"][1] == {"name": older, "load": None}
    assert r["pulls"][0]["load"]["run_id"] == r["last_load"]["run_id"]
    d.run(admin(), "ingest_run_loads", {"datasets": [{**CMDB, "snapshot": older}]})
    r = row()
    assert r["loads"] == 3 and r["last_load"]["snapshot"] == older and r["pulls"][1]["load"]["snapshot"] == older   # an older pull loaded again
    assert (r["last_load"]["entities"], r["last_load"]["relationships"], r["last_load"]["rejected"]) == (24, 33, 0)


def test_only_administrators_see_the_onboarding_tools_and_no_model_sees_approve(mcp_url):
    explore = ["explore_get_status", "explore_get_schema", "explore_search_entities", "explore_get_entity",
               "explore_count_entities", "explore_get_graph", "explore_get_guide", "explore_get_about", "explore_list_runbooks", "explore_get_runbook"]
    for token, expected in [("dev-admin", explore + ["maintain_update_entity", "maintain_delete_relationship", "maintain_create_entity",
                                                     "explore_list_inventory",
                                                     "ingest_list_rejects",
                                                     "review_list_candidates",
                                                     "review_propose_match",
                                                     "review_get_matches",
                                                     "review_list_work",
                                                     "review_delete_confirmation",
                                                     "admin_get_workspace",
                                                     "admin_list_decisions",
                                                     "admin_delete_mappings",
                                                     "admin_delete_loads",
                                                     "admin_delete_graph",
                                                     "admin_get_trust",
                                                     "admin_update_trust",
                                                     "quality_get_coverage",
                                                     "quality_list_stale",
                                                     "quality_list_findings",
                                                     "quality_propose_fix",
                                                     "incident_list_tickets",
                                                     "incident_get_records",
                                                     "incident_get_replay",
                                                     "incident_list_replays",
                                                     "incident_run_replay",
                                                     "incident_get_load",
                                                     "incident_propose_load_part",
                                                     "incident_propose_trigger", "incident_propose_signal", "incident_propose_action", "incident_propose_result", "incident_propose_lesson", "incident_propose_reference"]),
                            ("dev-viewer", explore + ["review_list_work"]),
                            ("dev-editor", explore + ["maintain_update_entity", "maintain_delete_relationship", "maintain_create_entity",
                                                      "review_list_candidates", "review_get_matches",
                                                      "review_list_work", "quality_get_coverage", "quality_list_stale",
                                                      "quality_list_findings"])]:
        runner = MCPTools(http_connect(mcp_url, token=token))
        try:
            assert [t.name for t in runner.tools()] == expected, token
        finally:
            runner.close()


def test_the_tool_runs_over_mcp_as_admin(mcp_url):
    runner = MCPTools(http_connect(mcp_url, token="dev-admin"))
    try:
        r = runner.run(ToolCall("c1", "explore_list_inventory", {}))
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
    lake.seed("hrsystem/people/people.json", b'{"id": "P1", "name": "Ana", "members": ["u1", "u2"]}')   # flat: no pulls
    return lake


def test_profile_reads_the_newest_snapshot_and_caches_it():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    d = stack(lake, work)
    out = d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert out["snapshot"] == "cmdb-20261203T174531Z" and [t["name"] for t in out["tables"]] == ["cmdb_ci_appl",
                                                                                                 "sys_user_group"]
    appl = out["tables"][0]                                     # every table's columns come in the one call
    assert appl["rows"] == 1 and appl["empty_columns"] == ["asset"] and len(appl["columns"]) == 5
    assert [c["name"] for c in appl["columns"]][-2:] == ["assignment_group.link", "assignment_group.value"]   # flattened
    assert "Billing" not in str(out)
    assert [i.key for i in work.list("profiles/")] == ["profiles/servicenow/cmdb/cmdb-20261203T174531Z.json"]
    again = d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert again == out


def test_profile_of_a_flat_dataset_and_a_named_snapshot():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    d = stack(lake, work)
    flat = d.run(admin(), "mapping_get_source_profile", {"source": "hrsystem", "dataset": "people"})
    assert flat["snapshot"] == "" and flat["tables"][0]["rows"] == 1
    members = next(c for c in flat["tables"][0]["columns"] if c["name"] == "members")
    assert members["kind"] == "list" and members["item_kind"] == "text"
    old = d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "cmdb",
                                                           "snapshot": "cmdb-20261101T000000Z"})
    assert old["tables"][0]["rows"] == 0


def test_profile_errors_name_what_exists():
    import pytest

    from app.shared.errors import OperationError
    d = stack(lake_with_servicenow(), InMemoryObjectStore())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "nope"})
    assert e.value.code == "no_such_dataset"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "cmdb", "snapshot": "x"})
    assert e.value.code == "no_such_snapshot" and "cmdb-20261203T174531Z" in str(e.value)


def test_a_stale_cached_profile_is_recomputed():
    lake, work = lake_with_servicenow(), InMemoryObjectStore()
    work.put("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json", b'{"old": "shape"}')
    out = stack(lake, work).run(
        admin(), "mapping_get_source_profile", {"source": "servicenow", "dataset": "cmdb"})
    assert out["tables"][0]["name"] == "cmdb_ci_appl"
    assert b"columns_with_values" in work.get("profiles/servicenow/cmdb/cmdb-20261203T174531Z.json")


def nested_lake():
    from pathlib import Path
    lake = InMemoryObjectStore(read_only=True)
    lake.seed("servicenow/cmdb/cmdb-20261208T000000Z/cmdb.json",
              (Path(__file__).with_name("fixtures") / "servicenow_cmdb_sample.json").read_bytes())
    return lake


def cmdb_mapping() -> dict:
    from pathlib import Path

    import yaml
    return yaml.safe_load((Path(__file__).with_name("fixtures") / "servicenow_cmdb_mapping.yaml").read_text())


CMDB = {"source": "servicenow", "dataset": "cmdb"}


def test_a_mapping_draft_is_checked_saved_and_read_back():
    work = InMemoryObjectStore()
    d = stack(nested_lake(), work)
    draft = d.run(admin(), "mapping_create_draft", cmdb_mapping())
    assert (draft["source"], draft["dataset"], draft["status"]) == ("servicenow", "cmdb", "draft")
    assert draft["problems"] == [] and draft["checked_against"] == "cmdb-20261208T000000Z"
    assert draft["created_by"] == admin().user_id and draft["mapping"]["relationships"][0]["from"] == "sys_id"
    keys = [i.key for i in work.list("drafts/")]
    assert keys == [f"drafts/servicenow/cmdb/{draft['version']}.json"]
    assert d.run(admin(), "mapping_get_draft", CMDB) == draft


def test_the_first_draft_with_no_mapping_given_is_the_shipped_template_copied_checked_and_its_gaps_listed():
    work = InMemoryObjectStore()
    d = stack(nested_lake(), work)
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_create_draft", {**CMDB, "entities": []})
    assert e.value.code == "invalid_input"                               # a mapping given in full names its schema version
    out = d.run(admin(), "mapping_create_draft", CMDB)                   # no entities: the template, by code
    assert (out["status"], out["template"], out["checked_against"]) == ("draft", True, "cmdb-20261208T000000Z")
    assert out["problems"] == [] and out["mapping"]["entities"][0]["route"]["values"]["cmdb_ci_appl"] == "Service/technical"
    assert any("no row in this snapshot has sys_class_name = cmdb_ci_service_auto" in n for n in out["notes"])
    assert any("has no column attributes.owned_by.sys_id in this snapshot" in n for n in out["notes"])
    assert out["gaps"] and all(g["gap"] == "missing_column" and g["field"] for g in out["gaps"])   # what a job can close, structured
    assert out["open_questions"] == [] and d.run(admin(), "mapping_get_draft", CMDB) == out
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_create_draft", {"source": "hrsystem", "dataset": "people"})
    assert e.value.code == "no_template"                                 # the job writes the whole mapping


def test_a_skip_drops_a_route_value_on_purpose_and_leaves_out_a_field_this_instance_lacks():
    d = stack(nested_lake(), InMemoryObjectStore())
    m = cmdb_mapping()
    m["entities"][0]["route"]["values"]["cmdb_ci_appl"] = "skip"         # not things the graph holds, says the mapping
    m["entities"][0]["fields"][1]["source"] = "skip"                     # no column for this field here
    skipped_field = m["entities"][0]["fields"][1]["target"]
    draft = d.run(admin(), "mapping_create_draft", {**m, "open_questions": ["cmdb: is sys_class_name = cmdb_ci_appl a service or an application?"]})
    assert draft["problems"] == [] and draft["open_questions"] == ["cmdb: is sys_class_name = cmdb_ci_appl a service or an application?"]
    preview = d.run(admin(), "mapping_preview_draft", CMDB)
    assert preview["rejected"] == 0 and preview["open_questions"] == draft["open_questions"]   # dropped rows are no rejects
    assert all(skipped_field not in s for c in preview["by_target"] for s in c["sample"])
    plain = stack(nested_lake(), InMemoryObjectStore())
    plain.run(admin(), "mapping_create_draft", cmdb_mapping())
    technical = lambda p: next(c["count"] for c in p["by_target"] if c["target"] == "Service/technical")   # noqa: E731
    assert technical(preview) < technical(plain.run(admin(), "mapping_preview_draft", CMDB))              # the skipped class's rows are gone
    row = next(s for s in d.run(admin(), "explore_list_inventory", {})["sources"] if s["name"] == "servicenow")["datasets"][0]
    assert (row["mapping"], row["problems"], row["open_questions"]) == ("tested", 0, 1)


def test_a_draft_carries_the_checkers_notes():
    d = stack(nested_lake(), InMemoryObjectStore())
    m = cmdb_mapping()
    m["entities"][0]["where"]["in"] = ["1", "3"]                    # 3, in maintenance: none in the sample
    draft = d.run(admin(), "mapping_create_draft", m)
    assert draft["problems"] == [] and len(draft["notes"]) == 1
    assert "no row in this snapshot has attributes.install_status = 3" in draft["notes"][0]


def test_a_dataset_has_one_mapping_so_a_second_create_is_refused():
    import pytest

    from app.shared.errors import OperationError
    d = stack(nested_lake(), InMemoryObjectStore())
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_create_draft", cmdb_mapping())
    assert e.value.code == "draft_exists" and "update" in str(e.value)


def test_a_draft_with_problems_is_still_saved_and_names_them():
    d = stack(nested_lake(), InMemoryObjectStore())
    broken = cmdb_mapping()
    broken["relationships"][0]["properties"] = {"role": "boss"}
    broken["entities"][2]["fields"][1]["target"] = "label"          # the Agreement's measures
    draft = d.run(admin(), "mapping_create_draft", broken)
    assert len(draft["problems"]) == 2
    assert any("Agreement (sla) has no field label" in p for p in draft["problems"])
    assert any("OWNED_BY.role is one of accountable, support, manager" in p for p in draft["problems"])
    assert d.run(admin(), "mapping_get_draft", CMDB)["problems"] == draft["problems"]


def test_an_update_saves_the_next_version_and_checks_it_again_keeping_the_old_one():
    work = InMemoryObjectStore()
    d = stack(nested_lake(), work)
    broken = cmdb_mapping()
    broken["entities"][2]["fields"][1]["target"] = "label"
    first = d.run(admin(), "mapping_create_draft", broken)
    assert len(first["problems"]) == 1
    fixed = d.run(admin(), "mapping_update_draft", cmdb_mapping())
    assert fixed["version"] > first["version"] and fixed["problems"] == [] and fixed["status"] == "draft"
    assert fixed["mapping"]["entities"][2]["fields"][1]["target"] == "measures"
    keys = sorted(i.key for i in work.list("drafts/"))
    assert keys == [f"drafts/servicenow/cmdb/{v}.json" for v in (first["version"], fixed["version"])]
    assert d.run(admin(), "mapping_get_draft", CMDB) == fixed
    assert Draft.model_validate_json(work.get(keys[0])).problems == first["problems"]   # the old version is intact


def test_a_mapping_can_be_checked_against_an_older_pull_by_name():
    import pytest

    from app.shared.errors import OperationError
    lake = nested_lake()
    newest, older = "cmdb-20261208T000000Z", "cmdb-20261101T000000Z"
    for o in list(lake.list(f"servicenow/cmdb/{newest}/")):
        lake.seed(o.key.replace(newest, older), lake.get(o.key) or b"")
    d = stack(lake, InMemoryObjectStore())
    assert d.run(admin(), "mapping_create_draft", {**cmdb_mapping(), "snapshot": older})["checked_against"] == older
    assert d.run(admin(), "mapping_update_draft", cmdb_mapping())["checked_against"] == newest       # blank: the newest
    assert d.run(admin(), "mapping_update_draft", {**cmdb_mapping(), "snapshot": older})["checked_against"] == older
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_update_draft", {**cmdb_mapping(), "snapshot": "cmdb-19990101T000000Z"})
    assert e.value.code == "no_such_snapshot"


def test_an_update_or_read_of_a_dataset_without_a_draft_says_so():
    import pytest

    from app.shared.errors import OperationError
    d = stack(nested_lake(), InMemoryObjectStore())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_update_draft", cmdb_mapping())
    assert e.value.code == "no_such_draft"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_get_draft", {"source": "servicenow", "dataset": "other"})
    assert e.value.code == "no_such_draft"


def test_a_preview_dry_runs_the_draft_and_marks_the_version_tested_until_the_next_update():
    work = InMemoryObjectStore()
    d = stack(nested_lake(), work)
    draft = d.run(admin(), "mapping_create_draft", cmdb_mapping())
    out = d.run(admin(), "mapping_preview_draft", CMDB)
    assert (out["source"], out["dataset"], out["version"], out["status"], out["snapshot"]) == (
        "servicenow", "cmdb", draft["version"], "tested", "cmdb-20261208T000000Z")
    assert (out["entities"], out["relationships"], out["rejected"]) == (24, 33, 0)
    assert out["rows_in"]["cmdb"] == 20
    business = next(t for t in out["by_target"] if t["target"] == "Service/business")
    assert business["count"] == 2 and business["sample"][0] == {"key": "ci00", "kind": "business", "name": "thing-00",
                                                                "lifecycle_state": "operational"}
    owned = next(t for t in out["by_type"] if t["type"] == "OWNED_BY")
    assert (owned["count"], owned["unresolved_ends"], len(owned["sample"])) == (15, 1, 3)
    assert owned["sample"][0] == {"from_key": "ci01", "to_key": "g1", "from_name": "thing-01", "to_name": "Team 1",
                                  "properties": {"role": "support"}}
    assert out["rejects"] == []
    assert "cmdb.commitments" in out["unmapped"]
    assert [i.key for i in work.list("previews/")] == [f"previews/servicenow/cmdb/{draft['version']}.json"]
    assert d.run(admin(), "mapping_get_draft", CMDB)["status"] == "tested"
    again = d.run(admin(), "mapping_update_draft", cmdb_mapping())
    assert again["status"] == "draft"
    assert d.run(admin(), "mapping_get_draft", CMDB)["status"] == "draft"


def test_a_person_approves_a_tested_version_which_is_active_until_another_is_approved():
    import pytest

    from app.shared.errors import NotAuthorized, OperationError
    work = InMemoryObjectStore()
    d = stack(nested_lake(), work)
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c1", channel="web")
    first = d.run(admin(), "mapping_create_draft", cmdb_mapping())
    with pytest.raises(OperationError) as e:
        d.run(person, "mapping_approve_draft", CMDB)
    assert e.value.code == "not_tested"
    d.run(admin(), "mapping_preview_draft", CMDB)
    agent = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c1", channel="mcp",
                           calling_agent="assistant")
    with pytest.raises(NotAuthorized):                 # an agent acting for the administrator cannot approve
        d.run(agent, "mapping_approve_draft", CMDB)
    preview = d.run(admin(), "mapping_preview_draft", CMDB)
    assert [(r["type"], r["sources"]) for r in preview["trust"]] == [("Service", ["servicenow"]), ("Contact", ["servicenow"]), ("Agreement", ["servicenow"])]
    assert all(r["sources"] == [] for r in d.run(admin(), "admin_get_trust", {})["rows"])     # nothing until approved
    with pytest.raises(OperationError) as e:                      # the choice names only types the mapping produces
        d.run(person, "mapping_approve_draft", {**CMDB, "first_for": ["Signal"]})
    assert e.value.code == "bad_types"
    approved = d.run(person, "mapping_approve_draft", CMDB)
    assert (approved["status"], approved["approved_by"], approved["version"]) == ("active", "dev-admin", first["version"])
    trust = {r["type"]: r["sources"] for r in d.run(admin(), "admin_get_trust", {})["rows"]}
    assert trust["Service"] == ["servicenow"] and trust["Contact"] == ["servicenow"] and trust["Signal"] == []
    assert d.run(admin(), "mapping_get_draft", CMDB)["status"] == "active"
    assert d.run(admin(), "mapping_preview_draft", CMDB)["status"] == "active"
    assert sorted(i.key for i in work.list("active/")) == ["active/servicenow/cmdb.json"]
    # an edit starts the next version at draft; the approved version stays the dataset's active mapping meanwhile
    edited = d.run(admin(), "mapping_update_draft", cmdb_mapping())
    assert edited["status"] == "draft"
    old = Draft.model_validate_json(work.get(f"drafts/servicenow/cmdb/{first['version']}.json"))
    assert with_status(work, old).status == "active"
    # once the next version is previewed and approved, it takes over and the first is superseded
    d.run(admin(), "mapping_preview_draft", CMDB)
    # the person may put the source first for a type on the approval, which reorders the row
    commit(d, admin(), "admin_update_trust", {"type": "Service", "sources": ["itsi", "servicenow"]})
    approved = d.run(person, "mapping_approve_draft", {**CMDB, "first_for": ["Service"]})
    assert approved["status"] == "active"
    trust = {r["type"]: r["sources"] for r in d.run(admin(), "admin_get_trust", {})["rows"]}
    assert trust["Service"] == ["servicenow", "itsi"] and trust["Contact"] == ["servicenow"]
    assert with_status(work, old).status == "superseded"


def test_a_run_needs_an_active_mapping_and_writes_a_load_that_never_changes():
    import pytest

    from app.shared.errors import OperationError
    from app.adapters.fakes.graph import InMemoryGraphStore
    work, graph = InMemoryObjectStore(), InMemoryGraphStore()
    d = stack(nested_lake(), work, graph)
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    draft = d.run(admin(), "mapping_create_draft", cmdb_mapping())
    row = lambda: next(s for s in d.run(admin(), "explore_list_inventory", {})["sources"] if s["name"] == "servicenow")["datasets"][0]   # noqa: E731
    out = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})          # Load selected before approval: skipped, not run
    assert out["runs"] == [] and out["skipped"][0]["reason"] == "no_active_mapping" and "draft" in out["skipped"][0]["detail"]
    with pytest.raises(OperationError) as e:
        d.run(admin(), "ingest_list_rejects", CMDB)
    assert e.value.code == "no_such_run"
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    run = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]
    assert (run["status"], run["snapshot"], run["mapping_version"], run["started_by"]) == (
        "applied", "cmdb-20261208T000000Z", draft["version"], admin().user_id)
    assert (run["created"], run["updated"], run["linked"], run["unresolved_ends"], run["retired"]) == (24, 0, 30, 3, 0)
    scope = Scope(admin().client_id, admin().scope)
    assert graph.count(scope) == {"Agreement": 2, "Contact": 3, "Service": 19}
    ci07 = graph.get_entity(scope, graph.find_by_source_key(scope, "servicenow", "ci07"))
    assert ci07.type == "Service" and ci07.fields["kind"] == "platform" and ci07.fields["name"] == "thing-07"
    assert ci07.fields["source_keys"] == ["servicenow:ci07"] and ci07.fields["last_seen_run"] == run["run_id"]
    assert len(ci07.id) == 32 and ci07.id != "ci07"                 # the core's id, never the source's
    owned = [l for l in graph.all_links(scope) if l[0] == "OWNED_BY"]
    assert len(owned) == 14 and owned[0][3]["role"] == "support"    # ci19's link had no entity at its from end
    again = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]   # a second run finds everything by source key
    assert (again["created"], again["updated"], again["retired"]) == (0, 24, 0) and again["run_id"] > run["run_id"]
    assert graph.find_by_source_key(scope, "servicenow", "ci07") == ci07.id
    assert sorted(i.key for i in work.list("loads/servicenow/cmdb/")) == sorted(
        f"loads/servicenow/cmdb/{r}/{f}" for r in (run["run_id"], again["run_id"])
        for f in ("entities.jsonl", "rejects.jsonl", "relationships.jsonl", "run.json"))
    assert row()["pulls"][0]["load"]["run_id"] == again["run_id"] and row()["pulls"][0]["load"]["status"] == "applied"
    status = d.run(admin(), "explore_get_status", {})
    assert status["graph"] == "24 entities: 2 Agreement, 3 Contact, 19 Service"
    run = again
    assert (run["entities"], run["relationships"], run["rejected"]) == (24, 33, 0)
    assert run["by_target"]["Service/technical"] == 10 and run["by_type"]["OWNED_BY"] == 15
    folder = f"loads/servicenow/cmdb/{run['run_id']}/"
    entities = (work.get(folder + "entities.jsonl") or b"").decode().splitlines()
    assert len(entities) == 24 and '"key":"ci00"' in entities[0] and '"target":"Service/business"' in entities[0]
    assert len((work.get(folder + "relationships.jsonl") or b"").decode().splitlines()) == 33
    assert (work.get(folder + "rejects.jsonl") or b"").decode() == ""
    assert row()["last_load"] == run                                 # the listing carries the run record itself
    rejects = d.run(admin(), "ingest_list_rejects", CMDB)
    assert rejects["total"] == 0 and rejects["reasons"] == []
    with pytest.raises(OperationError) as e:
        d.run(admin(), "ingest_list_rejects", {**CMDB, "run_id": "nope"})
    assert e.value.code == "no_such_run"


def test_load_selected_runs_each_ticked_dataset_and_skips_what_cannot_run():
    from app.adapters.fakes.graph import InMemoryGraphStore
    lake = nested_lake()
    lake.seed("servicenow/cmdb/cmdb-20261201T000000Z/cmdb.json", lake.get("servicenow/cmdb/cmdb-20261208T000000Z/cmdb.json"))
    lake.seed("jira/projects/projects.json", b"[]")
    work, graph = InMemoryObjectStore(), InMemoryGraphStore()
    d = stack(lake, work, graph)
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    picks = {"datasets": [CMDB, {"source": "jira", "dataset": "projects"}]}
    named = d.run(person, "ingest_run_loads", picks)
    assert named["runs"] == []
    assert [(k["dataset"], k["reason"]) for k in named["skipped"]] == [("cmdb", "no_active_mapping"),
                                                                       ("projects", "no_such_draft")]
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    out = d.run(person, "ingest_run_loads", {"datasets": [CMDB]})
    assert out["skipped"] == [] and len(out["runs"]) == 1
    run = out["runs"][0]
    assert (run["source"], run["dataset"], run["snapshot"], run["status"]) == ("servicenow", "cmdb",
                                                                               "cmdb-20261208T000000Z", "applied")
    assert graph.count(Scope(admin().client_id, admin().scope)) == {"Agreement": 2, "Contact": 3, "Service": 19}
    older = d.run(person, "ingest_run_loads", {"datasets": [{**CMDB, "snapshot": "cmdb-20261201T000000Z"},
                                                            {**CMDB, "snapshot": "nope"}]})
    assert [r["snapshot"] for r in older["runs"]] == ["cmdb-20261201T000000Z"]      # the pull ticked, not the newest
    assert [(k["snapshot"], k["reason"]) for k in older["skipped"]] == [("nope", "no_such_snapshot")]
    assert older["runs"][0]["updated"] == 24 and older["runs"][0]["run_id"] > run["run_id"]
    assert work.list("batches/") == []                                               # no batch record: the runs are the record
    model = RequestContext(user_id="a", roles=("administrator",), client_id="c", channel="mcp", calling_agent="assistant")
    with pytest.raises(NotAuthorized):
        d.run(model, "ingest_run_loads", {"datasets": [CMDB]})                       # never a model's call: panel only


def test_a_run_whose_apply_fails_keeps_its_load_and_says_so():

    from app.adapters.fakes.graph import InMemoryGraphStore

    class Refusing(InMemoryGraphStore):
        def upsert_entity(self, *a, **k):
            raise RuntimeError("down")

    work = InMemoryObjectStore()
    d = stack(nested_lake(), work, Refusing())
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(person, "mapping_approve_draft", CMDB)
    out = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})
    skipped = out["skipped"][0]
    assert skipped["reason"] == "apply_failed" and "RuntimeError" in skipped["detail"] and "down" not in skipped["detail"]
    run = next(s for s in d.run(admin(), "explore_list_inventory", {})["sources"] if s["name"] == "servicenow")["datasets"][0]["last_load"]
    assert (run["status"], run["error"], run["entities"]) == ("loaded", "RuntimeError", 24)


def test_a_preview_refuses_a_draft_that_still_has_problems():
    import pytest

    from app.shared.errors import OperationError
    d = stack(nested_lake(), InMemoryObjectStore())
    broken = cmdb_mapping()
    broken["entities"][2]["fields"][1]["target"] = "label"
    d.run(admin(), "mapping_create_draft", broken)
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_preview_draft", CMDB)
    assert e.value.code == "draft_has_problems"
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_preview_draft", {"source": "servicenow", "dataset": "other"})
    assert e.value.code == "no_such_draft"


def test_draft_errors_name_what_is_wrong():
    import pytest

    from app.shared.errors import InvalidInput, OperationError
    d = stack(nested_lake(), InMemoryObjectStore())
    with pytest.raises(OperationError) as e:
        d.run(admin(), "mapping_create_draft", {**cmdb_mapping(), "dataset": "nope"})
    assert e.value.code == "no_such_dataset"
    malformed = cmdb_mapping()
    del malformed["entities"][0]["route"]                     # neither route nor target
    with pytest.raises(InvalidInput):
        d.run(admin(), "mapping_create_draft", malformed)


def test_a_load_never_joins_two_sources_records():
    from app.adapters.fakes.graph import InMemoryGraphStore
    from app.core.mapping.apply import Entity, Relationship, Result
    from app.core.schema import load
    from app.core.services.onboarding.ingest import Run, apply_load
    graph, scope = InMemoryGraphStore(load()), Scope("c", "all")
    graph.upsert_entity(scope, "p", "Service", {"kind": "technical", "name": "payments-api"}, "servicenow", "1", "r1")
    result = Result(rows_in={}, rejects=[], unmapped={}, entities=[
        Entity(target="Service/technical", key="x", fields={"kind": "technical", "name": "Payments API"}),
        Entity(target="Service/technical", key="z", fields={"kind": "technical", "name": "fraud-scoring"})],
        relationships=[Relationship(type="DEPENDS_ON", from_key="x", to_key="z")])
    summary = Run(run_id="r2", source="itsi", dataset="services", snapshot="", mapping_version="v", started_by="a",
                  status="loaded", rows_in={}, entities=2, relationships=1, rejected=0, by_target={}, by_type={}, rejects=[])
    out = apply_load(graph, scope, "itsi", "r2", result, summary)
    assert (out.created, out.updated, out.linked) == (2, 0, 1)
    assert graph.count(scope) == {"Service": 3}                        # Payments API is its own entity until reviewed
    x = graph.find_by_source_key(scope, "itsi", "x")
    assert graph.duplicates(scope, "Service", ["kind", "name"]) == [sorted(["p", x])]   # found, for review to decide
    assert graph.neighbours(scope, x)[0].properties["sources"] == ["itsi"]      # a link remembers who gave it


def test_the_rows_a_run_rejected_are_listed_by_reason_with_the_values_the_reason_names():
    import json
    from pathlib import Path
    items = json.loads((Path(__file__).with_name("fixtures") / "servicenow_cmdb_sample.json").read_bytes())
    items["result"][1]["name"] = ""                                          # ci01: a required field left empty
    items["result"][11]["commitments"][0]["sla_percent"] = "high"            # c11: not a number
    lake = InMemoryObjectStore(read_only=True)
    lake.seed("servicenow/cmdb/cmdb-20261208T000000Z/cmdb.json", json.dumps(items).encode())
    work = InMemoryObjectStore()
    d = stack(lake, work)
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    d.run(admin(), "mapping_approve_draft", CMDB)
    run = d.run(admin(), "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]
    assert run["rejected"] == 2 and {r["reason"] for r in run["rejects"]} == {
        "Service/offering: name required and empty", "Agreement/sla: sla_percent = high is not a number"}
    rejects = d.run(admin(), "ingest_list_rejects", CMDB)                    # the rows behind the counts
    assert (rejects["run_id"], rejects["total"], len(rejects["rows"])) == (run["run_id"], 2, 2)
    assert {r["cause"] for r in rejects["rows"]} == {"either"}              # the loader tagged each: the values decide
    assert sorted((c["reason"], c["cause"], c["count"]) for c in rejects["reasons"]) == [
        ("Agreement/sla: sla_percent = high is not a number", "either", 1), ("Service/offering: name required and empty", "either", 1)]
    assert {(r["table"], r["key"], tuple(r["values"].items())) for r in rejects["rows"]} == {
        ("cmdb", "ci01", (("name", ""),)), ("cmdb.commitments", "c11", (("sla_percent", "high"),))}
    some = d.run(admin(), "ingest_list_rejects", {**CMDB, "reason": "Service/offering: name required and empty", "limit": 1})
    assert some["total"] == 1 and some["rows"][0]["key"] == "ci01"
    assert len((work.get(f"loads/servicenow/cmdb/{run['run_id']}/rejects.jsonl") or b"").decode().splitlines()) == 2

