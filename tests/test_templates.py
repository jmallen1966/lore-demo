"""Every shipped source template parses, is consistent with the standard schema on its own, and is clean against
the synthetic nested CMDB sample apart from notes."""
from pathlib import Path

import pytest

from app.core.ingest.profile import profile_files
from app.core.mapping import check
from app.core.mapping.templates import available, load_template
from app.core.schema import load


def test_templates_are_listed_and_loaded_by_name_only():
    assert available() == [("servicenow", "cmdb")]
    assert load_template("servicenow", "cmdb") is not None
    assert load_template("servicenow", "../cmdb") is None and load_template("nope", "cmdb") is None


@pytest.mark.parametrize("source,dataset", available())
def test_each_template_is_consistent_with_the_schema(source, dataset):
    assert check(load_template(source, dataset), load()).problems == []


def test_the_servicenow_cmdb_template_fits_the_sample_with_notes_only():
    body = (Path(__file__).with_name("fixtures") / "servicenow_cmdb_sample.json").read_bytes()
    profile = profile_files("servicenow", "cmdb", "s", [("cmdb.json", body)])
    report = check(load_template("servicenow", "cmdb"), load(), profile)
    assert report.problems == []
    assert any("cmdb_ci_win_server" in n for n in report.notes)      # standard classes the sample lacks
