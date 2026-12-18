"""The Slack channel process: python -m app.channels.slack. Socket Mode, so the box needs no public address: Slack
opens the connection out to this process. Each event is acknowledged at once and handled on a thread of its own."""
from __future__ import annotations

import logging
import threading

from slack_sdk.socket_mode import SocketModeClient
from slack_sdk.socket_mode.request import SocketModeRequest
from slack_sdk.socket_mode.response import SocketModeResponse
from slack_sdk.web import WebClient

from ...shared import config
from ...shared.settings import Settings, load_settings
from .channel import Lore, People, handle

log = logging.getLogger("lore.channels.slack")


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

    def say(channel: str, text: str, thread_ts: str | None) -> None:
        web.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)

    def answer(event: dict) -> None:
        try:
            handle(event, bot_user, people, lore, say)
        except Exception as e:             # the process stays up; the kind of failure goes to the log, nothing else
            log.error("slack %s: unhandled %s", event.get("type"), type(e).__name__)

    def on_request(client: SocketModeClient, req: SocketModeRequest) -> None:
        if req.type != "events_api":
            return
        client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
        event = (req.payload or {}).get("event") or {}
        threading.Thread(target=answer, args=(event,), daemon=True).start()

    client = SocketModeClient(app_token=tokens["app_token"], web_client=web)
    client.socket_mode_request_listeners.append(on_request)
    client.connect()
    log.info("slack: connected; %d people in the table", len(settings.slack_people))
    threading.Event().wait()


main()
