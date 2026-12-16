"""Every shipped source template parses, is consistent with the standard schema on its own, and is clean against
its synthetic sample apart from notes: the nested CMDB sample for ServiceNow, the services pull for ITSI, the on-call
pull for PagerDuty (one file per API call, as the collector wrote it) and the workers pull for Workday."""
from collections import Counter
from pathlib import Path

import pytest

from app.core.ingest.profile import profile_files
from app.core.mapping import check
from app.core.mapping.apply import apply, tables_from_files
from app.core.mapping.templates import available, load_template
from app.core.schema import load

FIXTURES = Path(__file__).with_name("fixtures")


def pull(folder: str) -> list[tuple[str, bytes]]:
    """A sample pull as its files, the way the lake hands them to the profiler and the loader."""
    return [(p.name, p.read_bytes()) for p in sorted((FIXTURES / folder).iterdir())]


def produced(source: str, dataset: str, files: list[tuple[str, bytes]]):
    """The checker's report on the template against the sample, and the dry run's result."""
    profile = profile_files(source, dataset, "s", files)
    template = load_template(source, dataset)
    report = check(template, load(), profile)
    columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
    return report, apply(template, load(), tables_from_files(files), columns)


def test_templates_are_listed_and_loaded_by_name_only():
    assert available() == [("itsi", "services"), ("pagerduty", "oncall"), ("servicenow", "cmdb"), ("workday", "workers")]
    assert load_template("servicenow", "cmdb") is not None
    assert load_template("servicenow", "../cmdb") is None and load_template("nope", "cmdb") is None


@pytest.mark.parametrize("source,dataset", available())
def test_each_template_is_consistent_with_the_schema(source, dataset):
    assert check(load_template(source, dataset), load()).problems == []


def test_the_servicenow_cmdb_template_fits_the_sample_with_notes_only():
    body = (FIXTURES / "servicenow_cmdb_sample.json").read_bytes()
    profile = profile_files("servicenow", "cmdb", "s", [("cmdb.json", body)])
    report = check(load_template("servicenow", "cmdb"), load(), profile)
    assert report.problems == []
    assert any("cmdb_ci_win_server" in n for n in report.notes)      # standard classes the sample lacks


def test_the_itsi_services_template_fits_the_sample_and_produces_services_with_their_kpis():
    report, result = produced("itsi", "services", [("service.json", (FIXTURES / "itsi_services_sample.json").read_bytes())])
    assert report.problems == []
    assert any("services_depends_on" in n for n in report.notes)        # no dependencies in the sample: a note
    assert Counter(e.target for e in result.entities) == {"Service/technical": 9, "Signal/kpi": 27}
    assert Counter(r.type for r in result.relationships) == {"HAS": 27} and result.rejects == []


def test_the_pagerduty_oncall_template_fits_the_sample_and_produces_who_is_paged():
    report, result = produced("pagerduty", "oncall", pull("pagerduty_oncall_sample"))
    assert report.problems == []
    assert any("status = warning" in n for n in report.notes)           # service states the sample lacks: a note
    assert Counter(e.target for e in result.entities) == {"Service/technical": 8, "Rule/notify": 7, "Contact/rota": 7,
                                                          "Contact/person": 24, "Contact/team": 7}
    assert Counter(r.type for r in result.relationships) == {"NOTIFIES_VIA": 8, "NOTIFIES": 14, "ON_ROTA": 23,
                                                             "BELONGS_TO": 24, "OWNED_BY": 20}
    assert all(r.from_target and r.to_target for r in result.relationships) and result.rejects == []


def test_the_workday_workers_template_fits_the_sample_and_produces_people_in_their_teams():
    report, result = produced("workday", "workers", pull("workday_workers_sample"))
    assert report.problems == []
    assert any("workers.additionalJobs" in n for n in report.notes)     # no additional jobs in the sample: a note
    assert Counter(e.target for e in result.entities) == {"Contact/team": 9, "Contact/person": 28}
    assert Counter(r.type for r in result.relationships) == {"BELONGS_TO": 28, "OWNED_BY": 9}
    assert all(r.from_target and r.to_target for r in result.relationships) and result.rejects == []
