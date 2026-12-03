"""The estate feeds render in each API's shape, the same every time, with the archetype's mess in them."""
from lore.collection import estate


def test_the_feeds_render_in_their_api_shapes_and_the_same_every_time():
    f = estate.feeds()
    assert f == estate.feeds()
    assert all(set(body) == {"result"} for body in f["cmdb"].values())                 # Table API envelope
    assert isinstance(f["itsi"]["service"], list)                                      # ITSI: a bare array
    assert set(f["workday"]["workers"]) == {"total", "data"}
    assert {"services", "limit", "offset", "more", "total"} <= set(f["pagerduty"]["services"])
    assert all(s["services_depends_on"] == [] for s in f["itsi"]["service"])          # no dependencies from ITSI


def test_the_mess_is_there():
    f = estate.feeds()
    names = lambda t: [r["name"] for r in f["cmdb"][t]["result"]]                     # noqa: E731
    assert "reporting_job" in names("cmdb_ci_service_auto")                            # another name for reporting-job
    assert "payments@pgsql-prod-01:5432" in names("cmdb_ci_db_postgresql_instance")   # a duplicate of payments-db
    retired = [r for r in f["cmdb"]["cmdb_ci_linux_server"]["result"] if r["install_status"] == "7"]
    assert [r["name"] for r in retired] == ["pgsql-prod-00"]
    workers = [w["descriptor"] for w in f["workday"]["workers"]["data"]]
    assert workers.count("Priya Raman") == 2 and "Greg Hall" not in workers
    assert "Greg Hall" in [u["name"] for u in f["pagerduty"]["users"]["users"]]       # left, still paged
    pd_db = next(s for s in f["pagerduty"]["services"]["services"] if s["name"] == "payments-db")
    assert pd_db["escalation_policy"]["summary"] == "Payments SRE"                     # the CMDB says DBA
