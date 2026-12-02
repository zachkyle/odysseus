#!/usr/bin/env bash
# Deploy one green commit of a branch to this host.
#
# Rules:
#   * tracked local changes stop the deploy (uncommitted work is never lost)
#   * the target SHA must have a successful GitHub Actions run
#   * the merge is fast-forward only
#   * a failed start rolls back to the previous SHA
#
# Exit codes:
#   0  nothing to do, or deployed and healthy
#   2  deploy failed and rolled back
#   3  preconditions failed (dirty tree, not a repo, bad branch)
#   4  the commit has no green CI run (refused)
set -uo pipefail

APP_DIR="${ODYSSEUS_APP_DIR:-/home/opc/odysseus}"
BRANCH="${1:-${ODYSSEUS_DEPLOY_BRANCH:-main}}"
HEALTH_URL="http://127.0.0.1:${ODYSSEUS_PORT:-7011}/api/health"
LOG_DIR="$APP_DIR/data/logs"
LOG_FILE="$LOG_DIR/deploy.log"
NTFY_ENV="${ODYSSEUS_NTFY_ENV:-/home/opc/.config/ntfy/client.env}"
NTFY_URL="${ODYSSEUS_NTFY_URL:-https://prototype-instance.tail44acb4.ts.net:8443/odysseus-health}"

log() {
  local line
  line=$(printf '%s deploy: %s' "$(date -u +%FT%TZ)" "$*")
  printf '%s\n' "$line"
  [ -d "$LOG_DIR" ] && printf '%s\n' "$line" >>"$LOG_FILE"
}

# journald on this host is runtime-only: /var/log/journal does not exist, and
# a reboot discards the journal. This file is the durable record of what the
# timer did. Keep it small.
rotate_log() {
  [ -f "$LOG_FILE" ] || return 0
  [ "$(stat -c %s "$LOG_FILE" 2>/dev/null || echo 0)" -gt 2097152 ] || return 0
  tail -n 500 "$LOG_FILE" >"$LOG_FILE.tmp" 2>/dev/null && mv "$LOG_FILE.tmp" "$LOG_FILE"
}

mkdir -p "$LOG_DIR" 2>/dev/null || true
rotate_log

notify() {
  local title="$1" msg="$2"
  [ -f "$NTFY_ENV" ] || return 0
  local user pass
  user=$(grep -m1 '^NTFY_USER=' "$NTFY_ENV" | cut -d= -f2-)
  pass=$(grep -m1 '^NTFY_PASS=' "$NTFY_ENV" | cut -d= -f2-)
  [ -n "$user" ] && [ -n "$pass" ] || return 0
  curl -s -o /dev/null --max-time 10 -u "$user:$pass" \
    -H "Title: $title" -d "$msg" "$NTFY_URL" || true
}

cd "$APP_DIR" 2>/dev/null || { log "FAIL no app dir $APP_DIR"; exit 3; }
git rev-parse --git-dir >/dev/null 2>&1 || { log "FAIL not a git repo"; exit 3; }

# Only tracked changes can break a fast-forward merge. Untracked files are
# reported but do not block.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  log "SKIP tracked local changes are uncommitted; commit or stash them first"
  git status --porcelain --untracked-files=no | head -n 10
  exit 3
fi

log "fetching origin/$BRANCH"
if ! git fetch --quiet origin "$BRANCH"; then
  log "FAIL git fetch failed"
  exit 3
fi

local_sha=$(git rev-parse HEAD)
remote_sha=$(git rev-parse "origin/$BRANCH")

if [ "$local_sha" = "$remote_sha" ]; then
  log "OK already at $remote_sha"
  exit 0
fi

if git merge-base --is-ancestor "$remote_sha" "$local_sha"; then
  # Local commits are ahead of origin. This is a normal working state.
  log "OK local HEAD $local_sha is ahead of origin/$BRANCH $remote_sha; nothing to deploy"
  exit 0
fi

if ! git merge-base --is-ancestor "$local_sha" "$remote_sha"; then
  log "FAIL HEAD $local_sha and origin/$BRANCH $remote_sha have diverged; manual merge needed"
  exit 3
fi

# Refuse a commit that CI has not passed.
if ! command -v gh >/dev/null 2>&1; then
  log "FAIL gh CLI missing; cannot check CI status"
  exit 4
fi

runs=$(gh run list --branch "$BRANCH" --limit 40 --json headSha,conclusion,status \
  --jq "[.[] | select(.headSha == \"$remote_sha\" and .status == \"completed\" and .conclusion == \"success\")] | length" 2>/dev/null || echo "error")

if [ "$runs" = "error" ] || [ -z "$runs" ]; then
  log "FAIL could not read CI runs for $remote_sha"
  exit 4
fi
if [ "$runs" -lt 1 ]; then
  log "REFUSE no successful workflow run for $remote_sha"
  exit 4
fi
log "CI is green for $remote_sha"

log "fast-forward $local_sha -> $remote_sha"
if ! git merge --ff-only "origin/$BRANCH" >/dev/null 2>&1; then
  log "FAIL fast-forward merge failed"
  exit 3
fi

log "compile check"
if ! ./venv/bin/python -m compileall -q app.py routes src core services >/tmp/odysseus-deploy-compile.log 2>&1; then
  log "FAIL compile check; rolling back"
  tail -n 20 /tmp/odysseus-deploy-compile.log
  git reset --hard "$local_sha" >/dev/null 2>&1
  notify "Odysseus deploy failed" "Compile failed on $remote_sha. Rolled back to $local_sha."
  exit 2
fi

log "restarting"
if ! ./scripts/restart_app.sh; then
  log "FAIL restart failed; rolling back to $local_sha"
  git reset --hard "$local_sha" >/dev/null 2>&1
  ./scripts/restart_app.sh || log "FAIL rollback restart also failed"
  notify "Odysseus deploy failed" "Restart failed on $remote_sha. Rolled back to $local_sha."
  exit 2
fi

code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$HEALTH_URL" || true)
case "$code" in
  200|301|302|303|307|308) ;;
  *)
    log "FAIL health check returned $code; rolling back"
    git reset --hard "$local_sha" >/dev/null 2>&1
    ./scripts/restart_app.sh || true
    notify "Odysseus deploy failed" "Health check $code on $remote_sha. Rolled back to $local_sha."
    exit 2
    ;;
esac

log "OK deployed $remote_sha"
notify "Odysseus deployed" "Branch $BRANCH now at $remote_sha (was $local_sha)."
exit 0
