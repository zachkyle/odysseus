#!/usr/bin/env python3
"""Summarize data/logs/rule_audit.jsonl - rule-adherence telemetry.

    rule_audit_report.py [--days N]

Shows per-day ok/failure counts and the most common failure kinds, so
prompt changes can be measured instead of guessed.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOG = Path(__file__).resolve().parent.parent / "data" / "logs" / "rule_audit.jsonl"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    if not LOG.exists():
        print(f"no telemetry yet: {LOG}")
        return 1

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    per_day = defaultdict(lambda: {"ok": 0, "failure": 0})
    kinds = Counter()
    for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
            ts = datetime.strptime(rec["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (ValueError, KeyError):
            continue
        if ts < cutoff:
            continue
        day = ts.strftime("%Y-%m-%d")
        verdict = "failure" if rec.get("verdict") == "failure" else "ok"
        per_day[day][verdict] += 1
        if verdict == "failure":
            kinds[rec.get("kind", "?")] += 1

    print(f"Rule adherence, last {args.days} day(s)")
    print(f"{'day':12} {'turns':>6} {'ok':>6} {'fail':>6} {'fail%':>6}")
    for day in sorted(per_day):
        c = per_day[day]
        total = c["ok"] + c["failure"]
        rate = 100.0 * c["failure"] / total if total else 0.0
        print(f"{day:12} {total:6d} {c['ok']:6d} {c['failure']:6d} {rate:5.1f}%")
    if kinds:
        print("\nTop failure kinds")
        for kind, n in kinds.most_common(10):
            print(f"  {n:4d}  {kind}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
