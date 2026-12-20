#!/usr/bin/env bash
# Nightly checks and tests for Odysseus. Runs 3-5am EST via scheduled task.
# Writes a markdown report + latest.md symlink copy for the 8am ntfy report.
set -uo pipefail

REPO="/home/opc/odysseus"
OUT_DIR="/home/opc/odysseus-workspace/nightly-reports"
STAMP="$(date -u +%Y-%m-%d)"
REPORT="$OUT_DIR/${STAMP}.md"
PY="$REPO/venv/bin/python"

mkdir -p "$OUT_DIR"
cd "$REPO" || exit 1

{
  echo "# Odysseus nightly checks - $(date -u '+%Y-%m-%d %H:%M UTC')"
  echo
  echo "## Static asset versions"
  if "$PY" scripts/stamp_asset_versions.py --check > /tmp/nightly-stamp.log 2>&1; then
    echo "PASS - all ?v= tokens match file hashes"
  else
    echo "FAIL - stale tokens:"
    tail -5 /tmp/nightly-stamp.log | sed 's/^/    /'
  fi
  echo
  echo "## Domain rules vs skills"
  if "$PY" scripts/check_domain_rules.py > /tmp/nightly-rules.log 2>&1; then
    tail -2 /tmp/nightly-rules.log | sed 's/^/    /'
    echo "PASS"
  else
    echo "FAIL"
    tail -5 /tmp/nightly-rules.log | sed 's/^/    /'
  fi
  echo
  echo "## Rule-adherence telemetry"
  "$PY" scripts/rule_audit_report.py --days 1 2>/dev/null | sed 's/^/    /' || echo "    no telemetry"
  echo
  echo "## Tool servers"
  timeout 600 "$PY" scripts/check_mcp_tools.py 2>/dev/null || echo "    check could not run"
  echo
  echo "## Test suite (capped at 90 minutes)"
  timeout 5400 "$PY" -m pytest -q --maxfail=5 -p no:cacheprovider > /tmp/nightly-pytest.log 2>&1
  TEST_RC=$?
  if [ "$TEST_RC" -eq 0 ]; then
    echo "PASS"
    tail -1 /tmp/nightly-pytest.log | sed 's/^/    /'
  elif [ "$TEST_RC" -eq 124 ]; then
    echo "TIMEOUT - suite did not finish in 90 minutes; last lines:"
    tail -5 /tmp/nightly-pytest.log | sed 's/^/    /'
  else
    echo "FAIL (rc=$TEST_RC) - last lines:"
    tail -10 /tmp/nightly-pytest.log | sed 's/^/    /'
  fi
  echo
  echo "## End"
} > "$REPORT" 2>&1

cp -f "$REPORT" "$OUT_DIR/latest.md"
echo "Nightly report written: $REPORT"
tail -20 "$REPORT"
