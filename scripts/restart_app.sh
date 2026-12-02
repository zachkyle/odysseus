#!/usr/bin/env bash
# Restart the native Odysseus uvicorn process and wait until it answers.
#
# Exit codes:
#   0  new process answers HTTP 200 on /
#   1  the old process would not stop
#   2  the new process did not answer in time
#   3  the venv or app directory is missing
set -uo pipefail

APP_DIR="${ODYSSEUS_APP_DIR:-/home/opc/odysseus}"
PORT="${ODYSSEUS_PORT:-7011}"
HOST="${ODYSSEUS_HOST:-127.0.0.1}"
LOG="$APP_DIR/data/logs/uvicorn-native.log"
HEALTH_PATH="${ODYSSEUS_HEALTH_PATH:-/api/health}"
PY="$APP_DIR/venv/bin/python"

log() { printf '%s restart: %s\n' "$(date -u +%FT%TZ)" "$*"; }

# Find the process that owns the listening socket. This is precise: a pgrep
# pattern can also match an unrelated shell whose command line contains the
# same text.
listener_pids() {
  ss -lntpH "sport = :$PORT" 2>/dev/null \
    | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u | grep -vx "$$" || true
}

if [ ! -x "$PY" ]; then
  log "FAIL missing interpreter $PY"
  exit 3
fi
if [ ! -f "$APP_DIR/app.py" ]; then
  log "FAIL missing $APP_DIR/app.py"
  exit 3
fi

mkdir -p "$(dirname "$LOG")"

pids=$(listener_pids)
if [ -n "$pids" ]; then
  log "stopping pid(s): $(echo "$pids" | tr '\n' ' ')"
  # shellcheck disable=SC2086
  kill -TERM $pids 2>/dev/null || true
  for _ in $(seq 1 20); do
    sleep 1
    if [ -z "$(listener_pids)" ]; then
      break
    fi
  done
  still=$(listener_pids)
  if [ -n "$still" ]; then
    log "TERM ignored, sending KILL to $(echo "$still" | tr '\n' ' ')"
    # shellcheck disable=SC2086
    kill -KILL $still 2>/dev/null || true
    sleep 2
  fi
  still=$(listener_pids)
  if [ -n "$still" ]; then
    log "FAIL process survived KILL: $still"
    exit 1
  fi
fi

log "starting uvicorn on $HOST:$PORT"
cd "$APP_DIR" || exit 3
setsid nohup "$PY" -m uvicorn app:app --host "$HOST" --port "$PORT" \
  >>"$LOG" 2>&1 </dev/null &
new_pid=$!
log "started pid $new_pid"

for _ in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "http://$HOST:$PORT$HEALTH_PATH" || true)
  case "$code" in
    200|301|302|303|307|308)
      log "OK healthy after ${_}s (pid $new_pid, HTTP $code)"
      exit 0
      ;;
  esac
  if ! kill -0 "$new_pid" 2>/dev/null; then
    log "FAIL process $new_pid exited during startup; tail of log:"
    tail -n 20 "$LOG"
    exit 2
  fi
  sleep 1
done

log "FAIL no healthy HTTP code after 60s; tail of log:"
tail -n 20 "$LOG"
exit 2
