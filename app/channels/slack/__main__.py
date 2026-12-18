"""The Slack channel process: python -m app.channels.slack. Socket Mode, so the box needs no public address: Slack
opens the connection out to this process. Each event is acknowledged at once and handled on a thread of its own.

Two jobs on the one connection. Questions: a direct message or an @Lore mention is answered as the person the
people table names (channel.py). Listening: every channel Lore is in is recorded into the lake as a Slack channel
record (recorder.py), when the lake is the S3 store and the lake file lists slack.channels; otherwise the process
answers questions and says in its log that it records nothing."""
from __future__ import annotations

import logging
import threading

from slack_sdk.socket_mode import SocketModeClient
from slack_sdk.socket_mode.request import SocketModeRequest
from slack_sdk.socket_mode.response import SocketModeResponse
from slack_sdk.web import WebClient

from ...shared import config
from ...shared.lake import load_lake
from ...shared.settings import Settings, load_settings
from .channel import Lore, People, handle
from .lake import LakeRecords
from .reader import WebReader
from .recorder import Recorder

log = logging.getLogger("lore.channels.slack")


def build_recorder(web: WebClient, bot_user: str, settings: Settings) -> Recorder | None:
    """The listener, or None with the reason logged: it needs the S3 lake and a slack.channels dataset to write to."""
    if config.object_store() != "s3":
        log.info("slack: recording nothing; the lake is not the S3 store (LORE_OBJECT_STORE)")
        return None
    path = config.lake_config()
    dataset = load_lake(path).find("slack", "channels") if path else None
    if dataset is None or dataset.kind != "incidents":
        log.info("slack: recording nothing; the lake file lists no slack.channels incidents dataset")
        return None
    records = LakeRecords(**config.s3(), sources=settings.sources, path=dataset.path)
    return Recorder(records, WebReader(web), bot_user)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    tokens = config.slack()
    if not tokens["bot_token"] or not tokens["app_token"]:
        raise SystemExit("LORE_SLACK_BOT_TOKEN and LORE_SLACK_APP_TOKEN are required; see .env.example")
    path = config.settings_file()
    settings = load_settings(path) if path else Settings()
    people = People(settings.slack_people, config.environment())
    web = WebClient(token=tokens["bot_token"])
    bot_user = str(web.auth_test()["user_id"])
    lore = Lore(config.assistant_url())
    recorder = build_recorder(web, bot_user, settings)

    def say(channel: str, text: str, thread_ts: str | None) -> None:
        web.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)

    def answer(event: dict) -> None:
        try:
            handle(event, bot_user, people, lore, say)
        except Exception as e:             # the process stays up; the kind of failure goes to the log, nothing else
            log.error("slack %s: unhandled %s", event.get("type"), type(e).__name__)

    def record(event: dict) -> None:
        try:
            if not recorder.joined(event):
                recorder.record(event)
        except Exception as e:
            log.error("slack %s: recording failed: %s", event.get("type"), type(e).__name__)

    def on_request(client: SocketModeClient, req: SocketModeRequest) -> None:
        if req.type != "events_api":
            return
        client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
        event = (req.payload or {}).get("event") or {}
        threading.Thread(target=answer, args=(event,), daemon=True).start()
        if recorder is not None:
            threading.Thread(target=record, args=(event,), daemon=True).start()

    client = SocketModeClient(app_token=tokens["app_token"], web_client=web)
    client.socket_mode_request_listeners.append(on_request)
    client.connect()
    log.info("slack: connected; %d people in the table", len(settings.slack_people))
    if recorder is not None:
        synced = recorder.sync_all()
        log.info("slack: recording %d channels", len(synced))
    threading.Event().wait()


main()
