"""The incidents' own records name people and paging the way the estate does: single sign-on email, PagerDuty ids."""
from lore.collection import estate, pagerduty, slack


def test_slack_users_carry_the_enterprise_email_the_estate_has():
    users = slack.channel("INC-004")["users"]
    ravi = next(u for u in users if u["profile"]["display_name"] == "Ravi")
    assert ravi["profile"]["email"] == estate.person("Ravi")["email"] == "ravi.menon@kestrelpay.com"
    workday = estate.feeds()["workday"]
    assert "ravi.menon@kestrelpay.com" in str(workday)                        # the same email in Workday


def test_paging_entries_point_at_users_policies_and_schedules_by_the_estate_feed_s_ids():
    p = pagerduty.incident("INC-004")
    feed = str(estate.feeds()["pagerduty"])
    notify = next(e for e in p["log_entries"] if e["type"] == "notify_log_entry")
    asked = next(e for e in p["log_entries"] if e["type"] == "responder_request_log_entry")
    for ref in (notify["user"], notify["escalation_policy"], notify["schedule"], p["service"],
                asked["responder_request_targets"][0]):
        assert ref["id"] in feed                                              # the same id as the estate's feed
    assert asked["responder_request_targets"][0]["summary"] == "Database Engineering"


def test_the_pull_gets_each_paged_person_s_enterprise_email_from_paging():
    p = pagerduty.with_users(pagerduty.incident("INC-004"))
    assert {u["id"]: u["email"] for u in p["users"]}["P4RXUNI"] == estate.person("Ravi")["email"]


def test_the_ticket_and_the_monitoring_events_name_the_ci_by_the_cmdb_s_sys_id():
    from lore.collection import itsi, servicenow
    ci = servicenow.record("INC-004")["cmdb_ci"]
    rows = estate.feeds()["cmdb"]["cmdb_ci_db_postgresql_instance"]["result"]
    assert ci["display_value"] == "payments-db" and ci["value"] in {r["sys_id"] for r in rows if r["name"] == "payments-db"}
    ev = next(e for e in itsi.episode("INC-004")["notable_events"] if e["entity"] == "payments-db")
    assert ev["cmdb_ci"] == ci["value"]
