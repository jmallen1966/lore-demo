"""Every shipped source template parses, is consistent with the standard schema on its own, and is clean against
its synthetic sample apart from notes: the nested CMDB sample for ServiceNow, the services pull for ITSI, the on-call
pull for PagerDuty (one file per API call, as the collector wrote it), the workers pull for Workday, the state of the
production workspace for Terraform, and the catalog pull for Backstage, where the sample registers types of its own that
the template, written for the standard product, leaves as the route gaps the mapping job closes."""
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
    assert available() == [("backstage", "catalog"), ("itsi", "services"), ("pagerduty", "oncall"), ("servicenow", "cmdb"),
                           ("terraform", "state"), ("workday", "workers")]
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


def test_the_terraform_state_template_fits_the_sample_and_produces_the_cloud_resources_that_run():
    report, result = produced("terraform", "state", pull("terraform_state_sample"))
    assert report.problems == []
    assert any("type = aws_db_instance" in n for n in report.notes)       # resource types the sample lacks: notes
    assert Counter(e.target for e in result.entities) == {"Service/infrastructure": 11, "Service/platform": 4, "Service/network": 15}
    assert Counter(r.type for r in result.relationships) == {"DEPENDS_ON": 43} and result.rejects == []
    # with the network loaded (2026-12-17) every dependency resolves: the machines and platforms on their subnets and
    # security groups, those on their VPC, and the node group on its cluster
    resolved = [r for r in result.relationships if r.from_target and r.to_target]
    assert Counter((r.from_target, r.to_target) for r in resolved) == {
        ("Service/infrastructure", "Service/network"): 20, ("Service/network", "Service/network"): 14,
        ("Service/platform", "Service/network"): 8, ("Service/infrastructure", "Service/platform"): 1}
    assert ("aws_eks_node_group.general", "aws_eks_cluster.pay_prod_eks") in [(r.from_key, r.to_key) for r in resolved]
    network = {e.key: e.fields for e in result.entities if e.target == "Service/network"}
    assert network["aws_vpc.pay_prod"]["name"] == "pay-prod" and network["aws_vpc.pay_prod"]["cidr"] == "10.20.0.0/16"
    assert network["aws_security_group.pgsql"]["name"] == "pay-prod-pgsql" and "cidr" not in network["aws_security_group.pgsql"]


def test_the_backstage_catalog_template_keys_by_entity_reference_and_leaves_the_instances_own_types_as_gaps():
    """The catalog registers resource and component types the product's documentation does not name (cache,
    message-queue, queue, cronjob): the template reports them as route gaps, the rows they route are rejected until the
    mapping job closes the gaps, and everything else loads with its links resolved by entity reference."""
    report, result = produced("backstage", "catalog", pull("backstage_catalog_sample"))
    assert sorted((g.table, g.value) for g in report.gaps if g.gap == "route_value") == [
        ("components", "cronjob"), ("resources", "cache"), ("resources", "message-queue"), ("resources", "queue")]
    assert len(report.problems) == 2 and all("route leaves" in p for p in report.problems)
    assert Counter(e.target for e in result.entities) == {"Service/technical": 10, "Service/api": 7, "Service/business": 3,
                                                          "LineOfBusiness": 2, "Service/platform": 5, "Contact/team": 10,
                                                          "Contact/person": 28}
    assert all(e.key == e.key.lower() and ":default/" in e.key for e in result.entities)
    assert Counter(r.type for r in result.relationships) == {"OWNED_BY": 31, "DEPENDS_ON": 36, "BELONGS_TO": 46, "EXPOSES": 7}
    teams = [r for r in result.relationships if r.type == "BELONGS_TO" and r.from_key.startswith("group:") and r.to_key.startswith("group:")]
    assert len(teams) == 9 and all(r.from_target and r.to_target for r in teams)      # every group's childOf lands on its parent group
    assert sorted(r.key for r in result.rejects) == ["component:default/reporting-job", "resource:default/kafka-payments",
                                                     "resource:default/notification-webhooks", "resource:default/redis-sessions"]
    dangling = [r for r in result.relationships if not (r.from_target and r.to_target)]
    assert len(dangling) == 15 and all(r.from_key in {x.key for x in result.rejects} or r.to_key in {x.key for x in result.rejects}
                                       for r in dangling)                                   # every loose end is a rejected row

