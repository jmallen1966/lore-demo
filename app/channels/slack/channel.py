"""The Slack channel's logic, with no Slack SDK in it so it can be tested on dicts: which events are for Lore, who the
sender is to Lore, one call to the conversation service, one reply back.

Who a Slack user is to Lore is the settings file's [slack] people table, read at start and never from the message.
The core still verifies the token it is given, as it does for the panel: the table decides only which token the
process presents. It is a development bridge, like the sign-in stub it maps onto, and refuses to load outside
development.

A conversation is one direct-message channel, or one thread of a channel Lore was mentioned in. The service keys a
conversation by the person as well, so two people in one thread each have their own conversation with Lore.

Nothing here logs a message's text, a token or a reply: event kinds and sizes only."""
from __future__ import annotations

import html
import json
import logging
import re
from typing import Callable

import httpx

log = logging.getLogger("lore.channels.slack")

MENTION = re.compile(r"<@([UW][A-Z0-9]+)(?:\|[^>]*)?>")

# what a person reads when Lore cannot answer them; not text a model reads
NOT_KNOWN = "Lore does not know you in Slack yet. An administrator can add your Slack member id to Lore's people table."
FAILED = "Lore could not answer this time."
NO_REPLY = "Lore gave no reply."

Say = Callable[[str, str, str | None], None]     # channel, text, thread_ts


class Unknown(Exception):
    """The service names nobody for the token the table gave."""


class Failed(Exception):
    """The assistant reported a failure, or the service did not answer."""


class People:
    """Slack user id -> the token the process presents for them. Development only."""

    def __init__(self, table: dict[str, str], environment: str) -> None:
        if environment != "development":
            raise RuntimeError(f"the Slack people table is a development bridge and cannot run with LORE_ENV={environment}")
        self._table = dict(table)

    def token_for(self, slack_user: str) -> str | None:
        return self._table.get(slack_user)


class Lore:
    """The conversation service as the panel uses it: one message posted, the event stream read to its reply."""

    def __init__(self, url: str, client: httpx.Client | None = None) -> None:
        self._url = url.rstrip("/")
        self._client = client or httpx.Client(timeout=httpx.Timeout(300, connect=10))

    def ask(self, token: str, conversation_id: str, text: str) -> str:
        """The reply's text. Raises Unknown on a 401 and Failed on an error event, a bad status or no reply."""
        reply: dict | None = None
        with self._client.stream("POST", f"{self._url}/conversations/{conversation_id}/messages",
                                 json={"text": text}, headers={"X-Lore-Token": token}) as r:
            if r.status_code == 401:
                raise Unknown("the service names nobody for the token")
            if r.status_code != 200:
                raise Failed(f"the service answered {r.status_code}")
            for line in r.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[len("data: "):])
                kind = event.get("event")
                if kind == "error":
                    raise Failed(str(event.get("message", "")))
                if kind == "reply":
                    reply = event
        if reply is None:
            raise Failed("the stream ended without a reply")
        return str(reply.get("text", ""))


def addressed(event: dict, bot_user: str) -> tuple[str, str | None, str] | None:
    """What a Slack event asks Lore, or None when it is not for Lore: (text, thread_ts, conversation id).

    A direct message is a conversation of its own; an @Lore mention in a channel is a conversation per thread. Edits,
    joins and other subtypes, messages from bots and Lore's own are not for Lore. A mention inside a direct message
    arrives twice, as a message and as an app_mention: the message is the one answered."""
    if event.get("bot_id") or event.get("subtype"):
        return None
    user, channel = event.get("user") or "", event.get("channel") or ""
    if not user or not channel or user == bot_user:
        return None
    kind = event.get("type")
    if kind == "message" and event.get("channel_type") == "im":
        text, thread = event.get("text") or "", None
        conversation = f"slack-{channel}"
    elif kind == "app_mention" and not channel.startswith("D"):
        text = event.get("text") or ""
        thread = event.get("thread_ts") or event.get("ts") or ""
        conversation = f"slack-{channel}-{thread.replace('.', '-')}"
    else:
        return None
    text = html.unescape(MENTION.sub("", text)).strip()
    if not text:
        return None
    return text, thread, conversation


def handle(event: dict, bot_user: str, people: People, lore: Lore, say: Say) -> str | None:
    """One Slack event in, at most one reply out. Returns what was said, or None when nothing was."""
    asked = addressed(event, bot_user)
    if asked is None:
        return None
    text, thread, conversation = asked
    channel, user = event["channel"], event["user"]
    token = people.token_for(user)
    if token is None:
        reply = NOT_KNOWN
    else:
        try:
            reply = lore.ask(token, conversation, text) or NO_REPLY
        except Unknown:
            reply = NOT_KNOWN
        except (Failed, httpx.HTTPError) as e:
            log.warning("slack %s: the assistant failed: %s", event.get("type"), type(e).__name__)
            reply = FAILED
    log.info("slack %s: %d characters in, %d out", event.get("type"), len(text), len(reply))
    say(channel, reply, thread)
    return reply
