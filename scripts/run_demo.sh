#!/usr/bin/env bash
# Start the Lore demo server in the background and write a log file.
#   scripts/run_demo.sh          start (builds the interface if needed)
#   scripts/run_demo.sh stop     stop it
#   scripts/run_demo.sh status   is it running?
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
PIDFILE=logs/lore-demo.pid
LOG=logs/lore-demo.log

running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

case "${1:-start}" in
  start)
    if running; then echo "already running (pid $(cat "$PIDFILE"))"; exit 0; fi
    [ -d web/dist ] || (cd web && npm run build)
    nohup .venv/bin/lore serve >>"$LOG" 2>&1 &
    echo $! >"$PIDFILE"
    for _ in $(seq 1 40); do
      running || break
      curl -sf "http://127.0.0.1:${PORT:-8000}/api/status" >/dev/null 2>&1 && break
      sleep 0.5
    done
    if running; then
      echo "started (pid $(cat "$PIDFILE")), log in $LOG, serving on ${HOST:-127.0.0.1}:${PORT:-8000}"
    else
      echo "failed to start; see $LOG"; tail -5 "$LOG"; exit 1
    fi
    ;;
  stop)
    if running; then
      pid="$(cat "$PIDFILE")"; kill "$pid"
      for _ in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done   # wait until it has exited
      rm -f "$PIDFILE"; echo "stopped"
    else echo "not running"; fi
    ;;
  status)
    if running; then echo "running (pid $(cat "$PIDFILE"))"; else echo "not running"; fi
    ;;
  *) echo "usage: $0 [start|stop|status]"; exit 2 ;;
esac
