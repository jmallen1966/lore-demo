"""The settings file: Lore's own non-secret settings, two tables, every value with a default, nothing unread."""
import pytest

from app.shared.settings import Settings, SettingsError, load_settings, parse_settings


def test_the_example_is_the_defaults_so_a_deployment_without_the_file_runs_as_before():
    assert load_settings("lore.toml.example") == Settings()
    assert parse_settings("") == Settings() and Settings().in_workspace("loads/a/b/r/rejects.jsonl") == "workspace/loads/a/b/r/rejects.jsonl"


def test_the_box_file_moves_only_the_audit_log_onto_its_volume():
    assert load_settings("deploy/box/lore.toml") == Settings(audit_path="/var/lib/lore/audit/audit.jsonl")


def test_the_slack_people_table_maps_a_slack_user_id_to_a_lore_user():
    s = parse_settings('[slack]\npeople = { U0123ABCDEF = "dev-editor", W0ZZZZZZZZZ = "dev-viewer" }\n')
    assert s.slack_people == {"U0123ABCDEF": "dev-editor", "W0ZZZZZZZZZ": "dev-viewer"} and s.sources == "sources"


def test_a_value_set_is_read_and_the_rest_keep_their_defaults():
    s = parse_settings('[lake]\nsources = "client/in"\nworkspace = "lore"\n')
    assert (s.sources, s.workspace, s.audit_path) == ("client/in", "lore", "data/state/audit/audit.jsonl")


@pytest.mark.parametrize("text, says", [
    ('[lake]\nsources = "/in/"\n', "[lake] sources must be a folder"),
    ('[lake]\nworkspace = "a/../b"\n', "[lake] workspace must be a folder"),
    ('[lake]\nsources = "x"\nworkspace = "x"\n', "sources and workspace are the same area"),
    ('[lake]\nloads = "loads"\n', "[lake] has a key Lore does not read: loads"),
    ('[graph]\nname = "x"\n', "[graph] is not a table Lore reads"),
    ('[audit]\npath = ""\n', "[audit] path must be a file path"),
    ('[slack]\npeople = "U0123ABCDEF"\n', "[slack] people must be a table"),
    ('[slack]\npeople = { bob = "dev-editor" }\n', "[slack] people has a key that is not a Slack user id: 'bob'"),
    ('[slack]\npeople = { U0123ABCDEF = "" }\n', "[slack] people U0123ABCDEF must name a Lore user"),
    ("path = [", "not valid TOML"),
])
def test_a_wrong_file_is_refused_naming_the_table_and_the_key(text, says):
    with pytest.raises(SettingsError) as e:
        parse_settings(text, "lore.toml")
    assert str(e.value).startswith("lore.toml: ") and says in str(e.value)


def test_a_named_file_that_is_missing_is_refused_at_start():
    with pytest.raises(SettingsError) as e:
        load_settings("/nowhere/lore.toml")
    assert "copy lore.toml.example" in str(e.value)


def test_the_rejects_read_names_the_file_under_the_bucket():
    from app.adapters.fakes.objectstore import InMemoryObjectStore
    from app.core.dispatcher import Dispatcher
    from app.adapters.fakes.audit import InMemoryAuditSink
    from app.core.dispatcher.pending import PendingActions
    from app.wiring import build_registry
    from tests.lakefile import LAKE
    from tests.test_onboarding import CMDB, admin, cmdb_mapping, nested_lake
    from app.shared.context import RequestContext
    work = InMemoryObjectStore()
    from app.adapters.fakes.graph import InMemoryGraphStore
    graph = InMemoryGraphStore()
    d = Dispatcher(build_registry(nested_lake(), work, graph, LAKE, Settings(workspace="lore/own")), InMemoryAuditSink(), PendingActions(work, graph))
    d.run(admin(), "mapping_create_draft", cmdb_mapping())
    d.run(admin(), "mapping_preview_draft", CMDB)
    person = RequestContext(user_id="dev-admin", roles=("administrator",), client_id="c", channel="web")
    d.run(person, "mapping_approve_draft", CMDB)
    run = d.run(person, "ingest_run_loads", {"datasets": [CMDB]})["runs"][0]
    out = d.run(admin(), "ingest_list_rejects", CMDB)
    assert out["file"] == f"lore/own/loads/servicenow/cmdb/{run['run_id']}/rejects.jsonl"
