"""Every shipped source template parses, is consistent with the standard schema on its own, and is clean against
its synthetic sample apart from notes: the nested CMDB sample for ServiceNow, the services pull for ITSI."""
from pathlib import Path

import pytest

from app.core.ingest.profile import profile_files
from app.core.mapping import check
from app.core.mapping.templates import available, load_template
from app.core.schema import load


def test_templates_are_listed_and_loaded_by_name_only():
    assert available() == [("itsi", "services"), ("servicenow", "cmdb")]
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


def test_the_itsi_services_template_fits_the_sample_and_produces_services_with_their_kpis():
    from collections import Counter

    from app.core.mapping.apply import apply, tables_from_files
    body = (Path(__file__).with_name("fixtures") / "itsi_services_sample.json").read_bytes()
    profile = profile_files("itsi", "services", "s", [("service.json", body)])
    template = load_template("itsi", "services")
    report = check(template, load(), profile)
    assert report.problems == []
    assert any("services_depends_on" in n for n in report.notes)        # no dependencies in the sample: a note
    columns = {t.name: [c.name for c in t.columns] for t in profile.tables}
    result = apply(template, load(), tables_from_files([("service.json", body)]), columns)
    assert Counter(e.target for e in result.entities) == {"Service/technical": 9, "Signal/kpi": 27}
    assert Counter(r.type for r in result.relationships) == {"HAS": 27} and result.rejects == []
    service = next(e for e in result.entities if e.fields["name"] == "Payments API")
    assert service.key == "e6edd927-ef37-533a-adf9-672b33ba6cf7" and service.fields["lifecycle_state"] == "operational"
    kpis = [e for e in result.entities if e.target == "Signal/kpi" and any(
        r.from_key == service.key and r.to_key == e.key for r in result.relationships)]
    assert sorted(k.fields["name"] for k in kpis) == ["Connection pool in use", "Connections held to a database",
                                                       "Error rate", "Latency p99", "Request rate"]
    assert all(k.fields["monitor_id"] == k.key for k in kpis)
    error_rate = next(k for k in kpis if k.fields["name"] == "Error rate")
    assert error_rate.fields["thresholds"] == [{"level": "medium", "from": 1}, {"level": "high", "from": 2}, {"level": "critical", "from": 5}]
    assert error_rate.fields["measures"] == "avg of error_rate_pct every 1 min" and error_rate.fields["importance"] == "8"
    assert error_rate.fields["query"].startswith("| mstats avg(error_rate_pct)")
    assert not any(e.key.startswith("SHKPI-") for e in result.entities)   # the health score is not a signal
