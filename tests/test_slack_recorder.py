"""The Slack listener: every channel Lore is in, recorded into the lake as a Slack channel record. On a fake Slack
and a dict for the lake; the record it writes is then read by the incident reader, which is the point of its shape."""
from app.channels.slack.recorder import Recorder
from app.core.services.incidents import RecordsIn, _channel

BOT = "U0BOTBOTBOT"
JASON, RAVI = "U0123ABCDEF", "U0RAVI00001"


class FakeSlack:
    def __init__(self):
        self.channels = {"C0INCIDENT1": {"id": "C0INCIDENT1", "name": "inc-4801-payments", "created": 1700000000,
                                         "topic": {"value": "payments-db down"}, "purpose": {"value": "incident 4801"}}}
        self._members = {"C0INCIDENT1": [JASON, RAVI, BOT]}
        self.history_ = {"C0INCIDENT1": [
            {"type": "message", "user": RAVI, "text": "pages firing for payments-db", "ts": "1700000010.000100", "reply_count": 1},
            {"type": "message", "user": JASON, "text": "looking", "ts": "1700000020.000100", "thread_ts": "1700000010.000100"},
            {"type": "message", "subtype": "channel_join", "user": BOT, "text": "<@U0BOTBOTBOT> has joined", "ts": "1700000005.000100"},
            {"type": "message", "subtype": "bot_message", "bot_id": "B0PAGERDTY", "username": "PagerDuty", "text": "Incident #4801 triggered", "ts": "1700000001.000100"},
        ]}
        self.users = {JASON: {"id": JASON, "name": "jason", "real_name": "Jason Allen"},
                      RAVI: {"id": RAVI, "name": "ravi", "real_name": "Ravi Menon"},
                      BOT: {"id": BOT, "name": "lore", "real_name": "Lore"}}
        self.user_calls = 0

    def my_channels(self):
        return list(self.channels)

    def channel(self, channel_id):
        return self.channels[channel_id]

    def members(self, channel_id):
        return self._members[channel_id]

    def history(self, channel_id):
        return list(self.history_[channel_id])

    def user(self, user_id):
        self.user_calls += 1
        return self.users.get(user_id)


class Lake(dict):
    def get(self, channel_id):
        return dict.get(self, channel_id)

    def put(self, channel_id, record):
        self[channel_id] = record


def _setup():
    slack, lake = FakeSlack(), Lake()
    return slack, lake, Recorder(lake, slack, BOT)


def test_a_sync_writes_the_channel_whole_in_time_order_without_joins_and_the_incident_reader_reads_it():
    slack, lake, recorder = _setup()
    assert recorder.sync_all() == ["C0INCIDENT1"]
    record = lake["C0INCIDENT1"]
    assert record["channel"] == {"id": "C0INCIDENT1", "name": "inc-4801-payments", "created": 1700000000,
                                 "topic": {"value": "payments-db down"}, "purpose": {"value": "incident 4801"},
                                 "members": [JASON, RAVI, BOT]}
    assert [m["ts"] for m in record["messages"]] == ["1700000001.000100", "1700000010.000100", "1700000020.000100"]
    assert record["messages"][2] == {"type": "message", "ts": "1700000020.000100", "thread_ts": "1700000010.000100",
                                     "user": JASON, "text": "looking"}
    assert {u["id"] for u in record["users"]} == {JASON, RAVI, BOT}
    # the point of the shape: the incident reader turns it into the record the panel and the replays see
    got = _channel("slack/channels/C0INCIDENT1.json", record, RecordsIn(number="INC0000001"))
    assert got.found and got.title == "#inc-4801-payments" and got.people == ["Jason Allen", "Ravi Menon", "Lore"]
    assert [e.by for e in got.entries] == ["PagerDuty", "Ravi Menon", "Jason Allen"] and got.entries_total == 3
    assert {(f.name, f.value) for f in got.facts} == {("topic", "payments-db down"), ("purpose", "incident 4801"), ("messages", "3")}


def test_a_live_message_is_appended_in_order_once_and_a_new_persons_name_is_looked_up_once():
    slack, lake, recorder = _setup()
    recorder.sync("C0INCIDENT1")
    calls = slack.user_calls
    newcomer = "U0NEWPERSON"
    slack.users[newcomer] = {"id": newcomer, "name": "mei", "real_name": "Mei Tanaka"}
    event = {"type": "message", "channel_type": "channel", "channel": "C0INCIDENT1", "user": newcomer,
             "text": "rolling back the connection pool change", "ts": "1700000030.000100"}
    assert recorder.record(event) and recorder.record(event)          # delivered twice
    messages = lake["C0INCIDENT1"]["messages"]
    assert len(messages) == 4 and messages[-1]["user"] == newcomer
    assert slack.user_calls == calls + 1 and {"id": newcomer, "name": "mei", "real_name": "Mei Tanaka"} in lake["C0INCIDENT1"]["users"]


def test_lores_own_reply_is_recorded_as_a_bot_post_with_its_name():
    slack, lake, recorder = _setup()
    recorder.sync("C0INCIDENT1")
    event = {"type": "message", "channel_type": "channel", "channel": "C0INCIDENT1", "bot_id": "B0LORE00001",
             "bot_profile": {"name": "Lore"}, "user": BOT, "text": "Payments API is owned by Payments SRE.",
             "ts": "1700000040.000100", "thread_ts": "1700000010.000100"}
    assert recorder.record(event)
    record = lake["C0INCIDENT1"]
    assert record["messages"][-1]["username"] == "Lore" and {"id": "B0LORE00001", "name": "Lore"} in record["bots"]


def test_what_is_never_recorded():
    slack, lake, recorder = _setup()
    recorder.sync("C0INCIDENT1")
    before = len(lake["C0INCIDENT1"]["messages"])
    dm = {"type": "message", "channel_type": "im", "channel": "D0AAAAAAAAA", "user": JASON, "text": "private", "ts": "1.1"}
    edit = {"type": "message", "subtype": "message_changed", "channel_type": "channel", "channel": "C0INCIDENT1", "ts": "1.2"}
    join = {"type": "message", "subtype": "channel_join", "channel_type": "channel", "channel": "C0INCIDENT1", "user": RAVI, "ts": "1.3"}
    elsewhere = {"type": "message", "channel_type": "channel", "channel": "C0NOTMINE01", "user": JASON, "text": "x", "ts": "1.4"}
    assert [recorder.record(e) for e in (dm, edit, join, elsewhere)] == [False, False, False, False]
    assert set(lake) == {"C0INCIDENT1"} and len(lake["C0INCIDENT1"]["messages"]) == before


def test_lore_being_invited_syncs_the_channel_whole_and_another_persons_join_adds_them():
    slack, lake, recorder = _setup()
    assert "C0INCIDENT1" not in lake
    assert recorder.joined({"type": "member_joined_channel", "channel": "C0INCIDENT1", "user": BOT})
    assert len(lake["C0INCIDENT1"]["messages"]) == 3
    newcomer = "U0NEWPERSON"
    slack.users[newcomer] = {"id": newcomer, "name": "mei", "real_name": "Mei Tanaka"}
    assert recorder.joined({"type": "member_joined_channel", "channel": "C0INCIDENT1", "user": newcomer})
    assert newcomer in lake["C0INCIDENT1"]["channel"]["members"] and any(u["id"] == newcomer for u in lake["C0INCIDENT1"]["users"])
    assert not recorder.joined({"type": "member_joined_channel", "channel": "C0NOTMINE01", "user": newcomer})


def test_a_record_already_in_the_lake_is_continued_after_a_restart():
    slack, lake, recorder = _setup()
    recorder.sync("C0INCIDENT1")
    again = Recorder(lake, slack, BOT)          # a new process, nothing in memory, the lake has the record
    event = {"type": "message", "channel_type": "channel", "channel": "C0INCIDENT1", "user": RAVI, "text": "fixed", "ts": "1700000050.000100"}
    assert again.record(event) and lake["C0INCIDENT1"]["messages"][-1]["text"] == "fixed"


def test_a_slack_app_without_the_listeners_scopes_records_nothing_and_does_not_fall_over():
    slack, lake, recorder = _setup()

    def missing_scope():
        raise RuntimeError("missing_scope")

    slack.my_channels = missing_scope
    assert recorder.sync_all() == [] and lake == {}
    slack.my_channels = lambda: ["C0INCIDENT1", "C0GONE00001"]        # one channel Slack no longer answers for
    assert recorder.sync_all() == ["C0INCIDENT1"]
