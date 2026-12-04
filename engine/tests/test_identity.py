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
