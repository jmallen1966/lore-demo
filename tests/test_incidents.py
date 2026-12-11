"""Incidents: the tickets in the lake and one incident's records from every source, followed by the ids the records
carry. Synthetic records only; nothing is written, and a link that leads nowhere is a missing record, not an error."""
import json

import pytest

from app.adapters.fakes.objectstore import InMemoryObjectStore
from app.shared.context import RequestContext
from app.shared.errors import NotAuthorized, OperationError
from tests.test_onboarding import stack

EPISODE = "11111111-2222-3333-4444-555555555555"


def who(role):
    return RequestContext(user_id="r", roles=(role,), client_id="c", channel="t")


def ticket(number, opened, episode=EPISODE, page={"id": "QAAAAAA", "number": 4801}):
    t = {"number": number, "state": "Closed", "opened_at": opened, "resolved_at": "2026-07-02T09:59:00-04:00",
         "short_description": "thing-db connections above 90%", "priority": "2 - High", "category": "Software",
         "cmdb_ci": {"display_value": "thing-scoring", "value": "abc", "link": "https://x/abc"},
         "assignment_group": "thing-sre", "assigned_to": "Ravi", "resolved_by": "Ana", "close_code": "Resolved by change",
         "close_notes": "Rolled back.", "problem_id": "PRB0040005", "caused_by": "CHG0030005", "correlation_id": episode,
         "pagerduty_incident": page,
         "work_notes": [{"at": "2026-07-02T09:15:11-04:00", "by": "Splunk ITSI integration", "text": "Incident created."}],
         "comments": [{"at": "2026-07-02T09:20:00-04:00", "by": "Ravi", "text": "SEV2 declared."}],
         "activity": [{"at": "2026-07-02T09:15:10-04:00", "by": "Splunk ITSI integration", "field": "created", "from": "",
                       "to": "state New; priority 3 - Moderate"}]}
    if episode is None:
        del t["correlation_id"]
    return t


def lake():
    lake = InMemoryObjectStore(read_only=True)
    lake.seed("servicenow/incidents/INC0010001.json", json.dumps(ticket("INC0010001", "2026-06-03T10:42:10-04:00")).encode())
    lake.seed("servicenow/incidents/INC0010002.json",
              json.dumps(ticket("INC0010002", "2026-07-02T09:15:10-04:00", page={"id": "../workspace/secret", "number": 1})).encode())
    lake.seed("servicenow/incidents/INC0010003.json", json.dumps(ticket("INC0010003", "2026-06-11T14:05:01-04:00", episode=None)).encode())
    lake.seed(f"itsi/episodes/{EPISODE}.json", json.dumps({
        "episode_id": EPISODE, "title": "thing-db connections above 90%", "severity": "high", "status": "Closed",
        "service": "thing-scoring", "entities": ["thing-api", "thing-db"], "aggregation_policy": "thing health",
        "first_event_time": "2026-07-02T09:10:00-04:00", "last_event_time": "2026-07-02T09:38:00-04:00", "event_count": 2,
        "tickets": [{"system": "ServiceNow", "number": "INC0010001"}],
        "notable_events": [{"time": "2026-07-02T09:10:00-04:00", "source": "ITSI KPI threshold", "entity": "thing-db",
                            "kpi_title": "Database connections", "title": "thing-db Database connections 87%"},
                           {"time": "2026-07-02T09:15:00-04:00", "source": "ITSI KPI threshold", "entity": "thing-db",
                            "kpi_title": "Database connections", "title": "thing-db Database connections 94%"}],
        "activity": [{"time": "2026-07-02T09:10:00-04:00", "by": "ITSI", "action": "created", "detail": "by policy"}]}).encode())
    lake.seed("pagerduty/incidents/QAAAAAA.json", json.dumps({
        "id": "QAAAAAA", "incident_number": 4801, "title": "thing-db connections above 90%", "status": "resolved",
        "urgency": "high", "priority": {"summary": "P2"}, "service": {"summary": "Thing Scoring"},
        "escalation_policy": {"summary": "Thing SRE"}, "created_at": "2026-07-02T09:15:25-04:00",
        "resolved_at": "2026-07-02T09:59:00-04:00", "assignments": [{"assignee": {"summary": "Ravi Menon"}}],
        "external_references": [{"system": "ServiceNow", "number": "INC0010001"}],
        "conference_bridge": {"slack_channel": {"id": "C0000000AA", "name": "inc-4801-thing"}},
        "log_entries": [{"type": "trigger_log_entry", "created_at": "2026-07-02T09:15:25-04:00", "agent": "ServiceNow integration",
                         "summary": "Triggered from INC0010001"},
                        {"type": "acknowledge_log_entry", "created_at": "2026-07-02T09:15:30-04:00",
                         "agent": {"summary": "Ravi Menon"}, "summary": "Acknowledged by Ravi"}]}).encode())
    lake.seed("slack/channels/C0000000AA.json", json.dumps({
        "channel": {"id": "C0000000AA", "name": "inc-4801-thing", "created": 1782998128,
                    "topic": {"value": "Incident #4801 | thing | INC0010001"}, "purpose": {"value": "Response channel"},
                    "members": ["B0PAGERDTY", "U000000001", "U000000002"]},
        "users": [{"id": "U000000001", "name": "ravi", "real_name": "Ravi Menon"}, {"id": "U000000002", "name": "ana", "real_name": "Ana Souza"}],
        "bots": [{"id": "B0PAGERDTY", "name": "PagerDuty"}],
        "messages": [{"type": "message", "subtype": "bot_message", "bot_id": "B0PAGERDTY", "username": "PagerDuty",
                      "ts": "1782998128.000000", "text": "Incident #4801 triggered"},
                     {"type": "message", "subtype": "channel_join", "user": "U000000001", "ts": "1782998139.000000", "text": "joined"},
                     {"type": "message", "user": "U000000001", "ts": "1782998140.000000", "text": "ack, looking"},
                     {"type": "message", "user": "U000000002", "ts": "1782998200.000000", "text": "rolling back"}]}).encode())
    lake.seed("confluence/index.json", json.dumps([
        {"id": "100000001", "title": "Runbook: thing-db connections", "file": "100000001-runbook-thing-db-connections.json",
         "space": "SRE", "labels": ["runbook", "thing-db", "thing-api"], "version": 2, "updated": "2025-11-14T10:00:00-05:00"},
        {"id": "100000002", "title": "Post-mortem INC0010001", "file": "100000002-post-mortem-inc0010001.json",
         "space": "SRE", "labels": ["postmortem", "INC0010001", "final"], "version": 1, "updated": "2026-06-08T15:00:00-04:00"},
        {"id": "100000003", "title": "bad", "file": "../workspace/x.json", "space": "SRE", "labels": ["postmortem", "INC0010003"],
         "version": 1, "updated": ""}]).encode())
    lake.seed("confluence/pages/100000001-runbook-thing-db-connections.json", json.dumps({
        "id": "100000001", "title": "Runbook: thing-db connections", "space": {"key": "SRE"}, "labels": ["runbook", "thing-db", "thing-api"],
        "version": {"number": 2, "when": "2025-11-14T10:00:00-05:00", "by": {"displayName": "Marco"}, "message": "threshold to 90"},
        "history": {"versions": [
            {"number": 1, "when": "2025-03-02T09:00:00-05:00", "by": {"displayName": "Lena"}, "message": "first version", "body": "1. Restart the replica."},
            {"number": 2, "when": "2025-11-14T10:00:00-05:00", "by": {"displayName": "Marco"}, "message": "threshold to 90", "body": "1. Restart the replica.\n2. Raise the pool 25%."}]},
        "body": {"storage": {"value": "1. Restart the replica.\n2. Raise the pool 25%."}}}).encode())
    lake.seed("confluence/pages/100000002-post-mortem-inc0010001.json", json.dumps({
        "id": "100000002", "title": "Post-mortem INC0010001", "space": {"key": "SRE"}, "labels": ["postmortem", "INC0010001", "final"],
        "version": {"number": 1, "when": "2026-06-08T15:00:00-04:00", "by": {"displayName": "Ana"}, "message": "created"},
        "history": {"versions": [{"number": 1, "when": "2026-06-08T15:00:00-04:00", "by": {"displayName": "Ana"}, "message": "created",
                                  "body": "Summary: rolled back.\nAction items: update the runbook (open)."}]},
        "body": {"storage": {"value": "Summary: rolled back.\nAction items: update the runbook (open)."}}}).encode())
    return lake


def test_the_tickets_are_listed_newest_first_with_the_total():
    d = stack(lake(), InMemoryObjectStore())
    out = d.run(who("reviewer"), "incident_list_tickets", {"limit": 2})
    assert out["total"] == 3 and [t["number"] for t in out["tickets"]] == ["INC0010002", "INC0010003"]
    out = d.run(who("reviewer"), "incident_list_tickets", {})
    assert out["tickets"][2] == {"number": "INC0010001", "opened_at": "2026-06-03T10:42:10-04:00",
                                 "resolved_at": "2026-07-02T09:59:00-04:00", "state": "Closed", "priority": "2 - High",
                                 "short_description": "thing-db connections above 90%", "service": "thing-scoring",
                                 "assignment_group": "thing-sre", "replay": ""}
    with pytest.raises(NotAuthorized):
        d.run(who("editor"), "incident_list_tickets", {})
    by = {g["group"]: [t["name"] for t in g["tools"]] for g in d.run(who("reviewer"), "explore_get_status", {})["tools"]}
    assert by["Incidents"][:2] == ["incident_list_tickets", "incident_get_records"]      # the replay's tools follow


def test_the_runbook_is_the_version_in_force_when_the_ticket_was_opened():
    lake2 = lake()
    lake2.seed("servicenow/incidents/INC0010005.json",
               json.dumps(ticket("INC0010005", "2025-06-01T10:00:00-04:00", page={})).encode())
    out = stack(lake2, InMemoryObjectStore()).run(who("reviewer"), "incident_get_records", {"number": "INC0010005"})
    rb = out["records"][4]
    assert rb["found"] and rb["status"] == "v1, unchanged since 2025-03-02"
    assert {f["name"]: f["value"] for f in rb["facts"]}["body"] == "1. Restart the replica."
    assert rb["entries_total"] == 2                                                             # the whole history still shows


def test_a_whole_chain_is_followed_ticket_to_episode_to_page_to_channel():
    out = stack(lake(), InMemoryObjectStore()).run(who("reviewer"), "incident_get_records", {"number": "INC0010001"})
    assert out["missing"] == [] and [r["source"] for r in out["records"]] == ["servicenow", "itsi", "pagerduty", "slack", "runbook", "postmortem"]
    t, e, p, c, rb, pm = out["records"]
    assert t["found"] and t["id"] == "INC0010001" and t["people"] == ["Ravi", "Ana"] and t["key"] == "servicenow/incidents/INC0010001.json"
    assert [x["at"] for x in t["entries"]] == sorted(x["at"] for x in t["entries"]) and t["entries_total"] == 3
    assert t["entries"][0]["text"] == "created: state New; priority 3 - Moderate"            # activity, as field: to
    assert {f["name"]: f["value"] for f in t["facts"]}["problem"] == "PRB0040005"
    assert e["id"] == EPISODE and e["entries_total"] == 3 and e["started"] == "2026-07-02T09:10:00-04:00"
    assert {f["name"]: f["value"] for f in e["facts"]} == {"severity": "high", "service": "thing-scoring",
                                                             "entities": "thing-api, thing-db", "kpis": "Database connections",
                                                             "events": "2", "policy": "thing health"}
    assert p["id"] == "QAAAAAA" and p["people"] == ["Ravi Menon"] and p["entries"][1]["by"] == "Ravi Menon"
    assert {f["name"]: f["value"] for f in p["facts"]}["priority"] == "P2"
    assert c["id"] == "C0000000AA" and c["title"] == "#inc-4801-thing" and c["people"] == ["Ravi Menon", "Ana Souza"]
    assert [(x["by"], x["text"]) for x in c["entries"]] == [("PagerDuty", "Incident #4801 triggered"),
                                                             ("Ravi Menon", "ack, looking"), ("Ana Souza", "rolling back")]
    assert c["entries"][0]["at"] == "2026-07-02T13:15:28+00:00"                                 # Slack ts as a time
    assert rb["id"] == "100000001" and rb["status"] == "v2, unchanged since 2025-11-14" and rb["entries_total"] == 2
    assert rb["key"] == "confluence/pages/100000001-runbook-thing-db-connections.json"
    facts = {f["name"]: f["value"] for f in rb["facts"]}
    assert facts["version at the time"] == "v2" and facts["age at the incident"] == "6 months" and facts["body"].endswith("25%.")
    assert rb["entries"][0]["text"] == "v1: first version" and rb["people"] == ["Lena", "Marco"]
    assert pm["id"] == "100000002" and pm["status"] == "final" and pm["people"] == ["Ana"]
    assert {f["name"]: f["value"] for f in pm["facts"]}["body"].startswith("Summary")


def test_a_link_that_is_absent_or_malformed_is_a_missing_record_not_a_key():
    d = stack(lake(), InMemoryObjectStore())
    out = d.run(who("administrator"), "incident_get_records", {"number": "INC0010002"})
    assert out["missing"] == ["pagerduty", "slack", "postmortem"]                              # the runbook still names thing-db
    assert out["records"][5]["note"] == "nobody wrote a post-mortem for this ticket"
    p, c = out["records"][2], out["records"][3]
    assert not p["found"] and p["note"] == "the link's id is not in the shape this system uses" and p["key"] == ""
    assert not c["found"] and c["note"] == "the record before it carries no link"
    assert out["records"][1]["found"]                                                          # the episode still is
    out = d.run(who("administrator"), "incident_get_records", {"number": "INC0010003"})
    assert out["missing"] == ["itsi", "runbook", "postmortem"] and out["records"][1]["note"] == "the record before it carries no link"
    assert out["records"][4]["note"] == "no runbook page names this incident's service"          # the CI alone names no page
    assert out["records"][2]["found"] and out["records"][3]["found"]
    assert out["records"][5]["note"].startswith("the index names the page by a file")              # the index row with a bad file
    lake2 = lake()
    lake2.seed("servicenow/incidents/INC0010004.json",
               json.dumps(ticket("INC0010004", "2026-08-01T00:00:00-04:00", episode="99999999-2222-3333-4444-555555555555")).encode())
    out = stack(lake2, InMemoryObjectStore()).run(who("administrator"), "incident_get_records", {"number": "INC0010004"})
    assert out["records"][1]["note"] == "99999999-2222-3333-4444-555555555555 is not in the lake"


def test_the_timeline_is_paged_per_record_and_bad_numbers_are_refused():
    d = stack(lake(), InMemoryObjectStore())
    out = d.run(who("reviewer"), "incident_get_records", {"number": "INC0010001", "limit": 1, "offset": 1})
    t, e, p, c, rb, pm = out["records"]
    assert [len(r["entries"]) for r in out["records"]] == [1, 1, 1, 1, 1, 0] and [t["entries_total"], c["entries_total"]] == [3, 3]
    assert c["entries"][0]["text"] == "ack, looking" and e["entries"][0]["text"] == "created: by policy"
    with pytest.raises(OperationError) as err:
        d.run(who("reviewer"), "incident_get_records", {"number": "../workspace/x"})
    assert err.value.code == "bad_number"
    with pytest.raises(OperationError) as err:
        d.run(who("reviewer"), "incident_get_records", {"number": "INC0019999"})
    assert err.value.code == "no_such_ticket"
