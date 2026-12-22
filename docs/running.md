# Running the app

Three services and the panel, each in its own terminal, after `set -a; . ./.env; set +a` in the repo root
(`.env` is gitignored; `.env.example` lists every setting). `make setup-app` once. The datasets Lore reads are
declared in `lake.toml`, copied from `lake.toml.example` and named by `LORE_LAKE_CONFIG`; a dataset not listed there
is not read. Lore's own non-secret settings, the bucket's two areas and the audit file's path, are `lore.toml`, copied
from `lore.toml.example` and named by `LORE_SETTINGS`; unset, the defaults apply, which are the example's values.

| What | Command | Where |
|---|---|---|
| MCP server | `make mcp-serve` | 127.0.0.1:8020/mcp |
| HTTP API for the panel | `make api-serve` | 127.0.0.1:8030 |
| Conversation service | `make assistant-serve` | 127.0.0.1:8010 |
| Panel | `make ui-dev` | 127.0.0.1:5173, proxies to the API and the assistant |
| Lore in Slack | `make slack-serve` | no port: connects out to Slack, asks the conversation service, writes channel records to the lake |

On the VM the five run as systemd units that start on boot, `lore-app.target`, installed by `make vm-install`
from `deploy/vm/`; `sudo systemctl restart lore-app-assistant` restarts one, `lore-app.target` all. Their output
goes to `logs/<name>.log`. Run by hand instead, in the background, with pid files in `logs/<name>.pid`; the
assistant runs as `uvicorn app.assistant.service:app`, so `pkill -f app.assistant` misses it.

Restart after a Python change; Vite serves panel changes live. The assistant reads `app/assistant/prompts/system.md`
and the tool list at start, and the MCP server reads the schema at start, so a prompt, tool or schema change needs
the service restarted. The FalkorDB adapter indexes new types when it connects.

The Slack process is optional. It needs a Slack app of your own, installed in a workspace of your own; no paid or
enterprise plan is needed. At api.slack.com/apps: create the app, turn on Socket Mode (this makes the app-level
token, with `connections:write`), add the bot scopes `app_mentions:read`, `chat:write`, `im:history` and `im:write`,
subscribe the bot to the events `app_mention` and `message.im`, and install it to the workspace. The bot token
(`xoxb-`) and the app-level token (`xapp-`) go in `.env` as `LORE_SLACK_BOT_TOKEN` and `LORE_SLACK_APP_TOKEN`. Who
a Slack user is to Lore is the `[slack]` people table in `lore.toml`: a Slack member id on the left (a profile's
"Copy member ID"), a Lore user on the right, which with the development sign-in is one of its dev users. Nobody
listed means Lore answers nobody. Then, with the assistant running, `make slack-serve`: a direct message to the bot,
or @Lore in a channel it was invited to, is answered as that person, in the thread when there is one.

The same process listens. Every channel Lore is invited to is recorded into the lake as a Slack channel record, the
shape the incident reader reads for `slack.channels` in `lake.toml`, one file per channel id under that path in the
source area: at start and on each invite the channel is fetched whole, history and thread replies included, and each
message after that is appended. The invite is the switch; leaving the channel stops it; direct messages are never
recorded. Listening needs the S3 lake (`LORE_OBJECT_STORE=s3`) and these on the Slack app besides the question
path's: bot scopes `channels:history`, `groups:history`, `channels:read`, `groups:read` and `users:read`, and the
events `message.channels`, `message.groups` and `member_joined_channel`; reinstall the app after adding them.

`make test-app` runs on the fakes and never touches the live graph, lake or model. `LORE_LIVE_TESTS=1` runs the
conformance suites against a throwaway graph on the configured FalkorDB, deleted afterwards.

The box (`deploy/box`) is a separate stack, built from this code with its own `lore.env`, serving the panel at
`127.0.0.1:8088/lore-ui/` behind Caddy. The prototype (`engine/`, `web/`) runs with `scripts/run_demo.sh` on 8000.
