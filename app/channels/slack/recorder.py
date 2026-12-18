"""The listener: every channel Lore is invited to is recorded into the lake as a Slack channel record, the shape the
incident reader already reads for the mock channels (app/core/services/incidents.py, _channel). The invite is the
switch: a channel Lore is in is recorded from its beginning, a channel it is not in is not, and a direct message
never is.

Three ways a channel's record moves. At start, and when Lore is invited to a channel, the whole channel is fetched
from Slack and written: its facts, members, messages and their thread replies, with the names of everyone seen in
it. While Lore is in the channel, each message that arrives is appended and the record written again. The record is
held in memory per channel and every write is the whole file, so a reader sees a complete record at any moment.

The record is a source system's export, kept as Slack gives it: ids, timestamps and text as data, no interpretation,
no mapping. Nothing here logs a message's text; channel ids, kinds and counts only."""
from __future__ import annotations

import logging
import threading
from typing import Protocol

log = logging.getLogger("lore.channels.slack")

RECORDED = {"channel", "group"}         # Slack's channel_type for public and private channels; "im" is never recorded
KEPT = ("type", "subtype", "ts", "thread_ts", "user", "bot_id", "username", "text")   # of a message, when present


class Records(Protocol):
    """Where channel records live: the lake's source area under the slack.channels path, one file per channel id."""

    def get(self, channel_id: str) -> dict | None: ...

    def put(self, channel_id: str, record: dict) -> None: ...


class SlackReader(Protocol):
    """What the recorder asks Slack for, in Slack's own shapes."""

    def my_channels(self) -> list[str]: ...

    def channel(self, channel_id: str) -> dict: ...          # conversations.info's channel

    def members(self, channel_id: str) -> list[str]: ...

    def history(self, channel_id: str) -> list[dict]: ...    # every message, thread replies included, any order

    def user(self, user_id: str) -> dict | None: ...         # users.info's user, or None when Slack names nobody


def _message(m: dict) -> dict:
    out = {k: m[k] for k in KEPT if m.get(k) not in (None, "")}
    profile = m.get("bot_profile")
    if isinstance(profile, dict) and profile.get("name") and "username" not in out:
        out["username"] = profile["name"]
    return out


def _by_time(messages: list[dict]) -> list[dict]:
    return sorted(messages, key=lambda m: float(m.get("ts") or 0))


class Recorder:
    def __init__(self, records: Records, slack: SlackReader, bot_user: str) -> None:
        self._records, self._slack, self._bot = records, slack, bot_user
        self._open: dict[str, dict] = {}
        self._lock = threading.Lock()

    # --- whole channels ---

    def sync(self, channel_id: str) -> int:
        """Fetch the channel whole from Slack and write it. Returns how many messages the record holds."""
        info = self._slack.channel(channel_id)
        members = self._slack.members(channel_id)
        messages = _by_time([_message(m) for m in self._slack.history(channel_id) if self._keep(m)])
        record = {"channel": {"id": channel_id, "name": info.get("name", ""), "created": info.get("created", 0),
                              "topic": {"value": (info.get("topic") or {}).get("value", "")},
                              "purpose": {"value": (info.get("purpose") or {}).get("value", "")},
                              "members": list(members)},
                  "users": [], "bots": [], "messages": messages}
        with self._lock:
            self._open[channel_id] = record
            self._name_everyone(record, set(members) | {m["user"] for m in messages if "user" in m})
            self._write(channel_id)
        log.info("slack channel %s: synced, %d messages, %d members", channel_id, len(messages), len(members))
        return len(messages)

    def sync_all(self) -> list[str]:
        """Every channel Lore is in, synced. What fails is logged and skipped, not raised: a Slack app still missing
        the listener's scopes answers questions and records nothing, and says so in the log."""
        done = []
        try:
            channels = self._slack.my_channels()
        except Exception as e:
            log.warning("slack: cannot list the channels Lore is in (%s); recording nothing until it can", type(e).__name__)
            return done
        for channel_id in channels:
            try:
                self.sync(channel_id)
                done.append(channel_id)
            except Exception as e:
                log.warning("slack channel %s: sync failed: %s", channel_id, type(e).__name__)
        return done

    # --- live events ---

    def record(self, event: dict) -> bool:
        """A message event in a channel Lore is in: appended and written. False when it is not one to record."""
        if event.get("type") != "message" or event.get("channel_type") not in RECORDED or not self._keep(event):
            return False
        channel_id = event.get("channel") or ""
        if not channel_id:
            return False
        message = _message(event)
        with self._lock:
            record = self._open.get(channel_id) or self._load(channel_id)
            if record is None:
                return False
            if any(m.get("ts") == message.get("ts") for m in record["messages"]):
                return True                             # delivered twice; already there
            record["messages"] = _by_time(record["messages"] + [message])
            if "user" in message:
                self._name_everyone(record, {message["user"]})
            if "bot_id" in message and not any(b["id"] == message["bot_id"] for b in record["bots"]):
                record["bots"].append({"id": message["bot_id"], "name": message.get("username", "")})
            self._write(channel_id)
        return True

    def joined(self, event: dict) -> bool:
        """member_joined_channel: Lore itself joining syncs the channel whole; anyone else is added to its members."""
        if event.get("type") != "member_joined_channel":
            return False
        channel_id, user = event.get("channel") or "", event.get("user") or ""
        if not channel_id or not user:
            return False
        if user == self._bot:
            self.sync(channel_id)
            return True
        with self._lock:
            record = self._open.get(channel_id) or self._load(channel_id)
            if record is None:
                return False
            if user not in record["channel"]["members"]:
                record["channel"]["members"].append(user)
                self._name_everyone(record, {user})
                self._write(channel_id)
        return True

    # --- the record in memory ---

    def _keep(self, m: dict) -> bool:
        """Messages as said, and bots' posts. Edits, deletions, joins and the rest are not entries."""
        return m.get("subtype") in (None, "", "bot_message", "thread_broadcast")

    def _load(self, channel_id: str) -> dict | None:
        """The channel's record from the lake, or None when Lore has never synced it (then it is not Lore's to record)."""
        record = self._records.get(channel_id)
        if record is not None:
            self._open[channel_id] = record
        return record

    def _name_everyone(self, record: dict, user_ids: set[str]) -> None:
        known = {u["id"] for u in record["users"]}
        for user_id in sorted(user_ids - known):
            u = self._slack.user(user_id)
            if u:
                record["users"].append({"id": user_id, "name": u.get("name", ""), "real_name": u.get("real_name", "")})

    def _write(self, channel_id: str) -> None:
        self._records.put(channel_id, self._open[channel_id])
