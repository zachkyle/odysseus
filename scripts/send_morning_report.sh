#!/usr/bin/env bash
# 8am EST morning report via ntfy: nightly checks + hedge-fund daily + rule audit.
set -uo pipefail

NIGHTLY="/home/opc/odysseus-workspace/nightly-reports/latest.md"
HF_DIR="/home/opc/odysseus-workspace/hedge-fund-reports"
NTFY_URL="http://127.0.0.1:8091/odysseus"

MSG=""
if [ -r "$NIGHTLY" ]; then
  # Section verdict lines only (PASS/FAIL/TIMEOUT + counts), max ~1200 chars
  MSG+="$(grep -E '^(# |## |PASS|FAIL|TIMEOUT|[0-9]+ of [0-9]+ tool servers)' "$NIGHTLY" | head -20 | tr '\n' ' ' | cut -c1-1200)"
else
  MSG+="Nightly checks: no report found. "
fi

HF_LATEST="$(ls -t "$HF_DIR"/*.md 2>/dev/null | head -1)"
if [ -n "$HF_LATEST" ] && [ -r "$HF_LATEST" ]; then
  MSG+=$'\n\n'"Hedge-Fund ($(basename "$HF_LATEST")): "
  MSG+="$(grep -E '^(#|##|- \*\*)' "$HF_LATEST" | head -8 | tr '\n' ' ' | cut -c1-900)"
fi

MSG+=$'\n\n'"Rule audit: "
MSG+="$(/home/opc/odysseus/venv/bin/python /home/opc/odysseus/scripts/rule_audit_report.py --days 1 2>/dev/null | head -4 | tr '\n' ' ' | cut -c1-300)"

curl -sf -H "Title: Odysseus 8am report" -d "$MSG" "$NTFY_URL" > /dev/null \
  && echo "sent $(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
  || { echo "ntfy send FAILED"; exit 1; }
