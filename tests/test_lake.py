"""The lake file: two kinds, every field written, nothing inferred."""
import pytest

from app.shared.lake import LakeConfigError, load_lake, parse_lake

ENTRY = '[servicenow.cmdb]\nkind = "inventory"\npath = "servicenow/cmdb"\npulls = true\n'


def test_the_example_names_the_demo_lake_with_every_field():
    lake = load_lake("lake.toml.example")
    assert [e.name for e in lake.inventory()] == ["servicenow cmdb", "itsi services", "pagerduty oncall", "workday workers",
                                                  "backstage catalog", "terraform state"]
    assert [e.name for e in lake.incidents()] == ["servicenow incidents", "itsi episodes", "pagerduty incidents",
                                               "slack channels", "confluence pages"]
    assert all(e.pulls for e in lake.inventory()) and not any(e.pulls for e in lake.incidents())
    assert lake.find("servicenow", "cmdb").prefix == "servicenow/cmdb/" and lake.find("nobody", "x") is None


@pytest.mark.parametrize("text, says", [
    ('[servicenow.cmdb]\nkind = "inventory"\npath = "servicenow/cmdb"\n', "[servicenow.cmdb] has no pulls"),
    (ENTRY + 'index = "x"\n', "[servicenow.cmdb] has a field Lore does not read: index"),
    (ENTRY.replace("inventory", "records"), "kind must be one of inventory, incidents"),
    (ENTRY.replace('"servicenow/cmdb"', '"/servicenow/cmdb/"'), "path must be a folder"),
    (ENTRY.replace('"servicenow/cmdb"', '"servicenow/../workspace"'), "path must be a folder"),
    (ENTRY.replace("true", '"yes"'), "pulls must be true or false"),
    ('[servicenow]\nkind = "inventory"\n', "[servicenow] is not a source with datasets"),
    (ENTRY + ENTRY.replace("cmdb]", "copy]"), "two entries share the path 'servicenow/cmdb'"),
    ("kind = [", "not valid TOML"),
])
def test_a_wrong_file_is_refused_naming_the_entry_and_the_field(text, says):
    with pytest.raises(LakeConfigError) as e:
        parse_lake(text, "lake.toml")
    assert str(e.value).startswith("lake.toml: ") and says in str(e.value)


def test_a_missing_file_says_where_to_start():
    with pytest.raises(LakeConfigError) as e:
        load_lake("/nowhere/lake.toml")
    assert "copy lake.toml.example" in str(e.value)
