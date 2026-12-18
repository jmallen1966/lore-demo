"""Slack as the recorder reads it, over the Web API with the bot token: the channels Lore is in, a channel's facts,
members and whole history with thread replies, and who a user is. Names are cached for the process's life."""
from __future__ import annotations

from slack_sdk.errors import SlackApiError
from slack_sdk.web import WebClient


class WebReader:
    def __init__(self, web: WebClient) -> None:
        self._web = web
        self._users: dict[str, dict | None] = {}

    def my_channels(self) -> list[str]:
        out, cursor = [], None
        while True:
            r = self._web.users_conversations(types="public_channel,private_channel", exclude_archived=True,
                                              limit=200, cursor=cursor)
            out += [c["id"] for c in r.get("channels", [])]
            cursor = (r.get("response_metadata") or {}).get("next_cursor") or None
            if not cursor:
                return out

    def channel(self, channel_id: str) -> dict:
        return self._web.conversations_info(channel=channel_id).get("channel", {})

    def members(self, channel_id: str) -> list[str]:
        out, cursor = [], None
        while True:
            r = self._web.conversations_members(channel=channel_id, limit=200, cursor=cursor)
            out += r.get("members", [])
            cursor = (r.get("response_metadata") or {}).get("next_cursor") or None
            if not cursor:
                return out

    def history(self, channel_id: str) -> list[dict]:
        messages, cursor = [], None
        while True:
            r = self._web.conversations_history(channel=channel_id, limit=200, cursor=cursor)
            messages += r.get("messages", [])
            cursor = (r.get("response_metadata") or {}).get("next_cursor") or None
            if not cursor:
                break
        for parent in [m for m in messages if m.get("reply_count")]:
            cursor = None
            while True:
                r = self._web.conversations_replies(channel=channel_id, ts=parent["ts"], limit=200, cursor=cursor)
                messages += [m for m in r.get("messages", []) if m.get("ts") != parent["ts"]]
                cursor = (r.get("response_metadata") or {}).get("next_cursor") or None
                if not cursor:
                    break
        return messages

    def user(self, user_id: str) -> dict | None:
        if user_id not in self._users:
            try:
                self._users[user_id] = self._web.users_info(user=user_id).get("user")
            except SlackApiError:
                self._users[user_id] = None
        return self._users[user_id]
