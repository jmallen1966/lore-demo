#!/usr/bin/env bash
# The core's two processes in one container: the MCP server and the HTTP API. If either stops, the container
# stops, and the orchestrator restarts it.
set -euo pipefail
python -m app.mcp_server & mcp=$!
python -m app.api & api=$!
trap 'kill $mcp $api 2>/dev/null' TERM INT
wait -n
kill $mcp $api 2>/dev/null || true
exit 1
