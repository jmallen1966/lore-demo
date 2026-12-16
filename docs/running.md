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

Run in the background with pid files in `logs/{mcp,api,assistant,ui-dev}.pid`. The assistant runs as
`uvicorn app.assistant.service:app`, so `pkill -f app.assistant` misses it: stop it by its pid file or
`pkill -f "uvicorn app.assistant.service"`.

Restart after a Python change; Vite serves panel changes live. The assistant reads `app/assistant/prompts/system.md`
and the tool list at start, and the MCP server reads the schema at start, so a prompt, tool or schema change needs
the service restarted. The FalkorDB adapter indexes new types when it connects.

`make test-app` runs on the fakes and never touches the live graph, lake or model. `LORE_LIVE_TESTS=1` runs the
conformance suites against a throwaway graph on the configured FalkorDB, deleted afterwards.

The box (`deploy/box`) is a separate stack, built from this code with its own `lore.env`, serving the panel at
`127.0.0.1:8088/lore-ui/` behind Caddy. The prototype (`engine/`, `web/`) runs with `scripts/run_demo.sh` on 8000.
