"""The faux PagerDuty and Slack (DESIGN.md, "Ingest", "The faux sources"): linked to ServiceNow and to each
other by id, and agreeing on times."""
from datetime import datetime

import pytest

from lore import config
from lore.collection import pagerduty, servicenow, slack
from lore.storage import set_store
from lore.storage.local import LocalStore


@pytest.fixture()
def local_lake(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    set_store(LocalStore(config.RECORDS_DIR))
    pagerduty.seed()
    slack.seed()
    yield
    set_store(None)


def test_the_page_follows_the_ticket_and_names_the_channel(local_lake):
    sn = servicenow.record("INC-004")
    pd = pagerduty.get_incident(pagerduty.incident("INC-004")["id"])
    assert pd["external_references"] == [{"system": "ServiceNow", "number": sn["number"]}]
    assert sn["opened_at"] <= pd["created_at"] <= pd["acknowledged_at"] <= pd["resolved_at"] == sn["resolved_at"]
    ch = slack.get_channel(pd["conference_bridge"]["slack_channel"]["id"])
    assert ch["channel"]["name"].startswith(f"inc-{pd['incident_number']}-")


def test_the_channel_opens_before_any_message_and_bots_post_open_and_resolve(local_lake):
    ch = slack.get_channel(slack.channel_ref("INC-004")["id"])
    ts = [float(m["ts"]) for m in ch["messages"]]
    assert ts == sorted(ts) and min(ts) >= ch["channel"]["created"]
    bot = [m["text"] for m in ch["messages"] if m.get("subtype") == "bot_message"]
    assert "triggered" in bot[0] and "resolved" in bot[-1]
    assert {m["user"] for m in ch["messages"] if m.get("user")} <= {u["id"] for u in ch["users"]}
    assert slack.get_channel("CNOPE") is None and pagerduty.get_incident("QNOPE") is None
