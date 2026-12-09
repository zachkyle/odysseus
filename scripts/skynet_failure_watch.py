#!/usr/bin/env python3
"""ntfy -> CTO dispatch trigger for SkyNet failures.

Polls the local ntfy topic for new notifications. When a message looks like a
SkyNet failure, it fingerprints the failure and dispatches the CTO (a C-Suite
officer task) to investigate, fix and document it.

Dedupe rules - the point is that each failure happens only once:
  - Same fingerprint while a CTO task is still active  -> no new task.
  - Same fingerprint after the task completed           -> reopen that SAME
    task with the recurrence history (24h cooldown), so the CTO sees that
    the previous fix did not hold and must find the root cause.
  - More than MAX_RECURRENCES                           -> mark chronic,
    stop dispatching, report once.

Run every minute from cron. State: data/skynet_failure_watch.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

NTFY_URL = os.environ.get("ODYSSEUS_NTFY_URL", "http://127.0.0.1:8091/odysseus")
STATE_FILE = REPO / "data" / "skynet_failure_watch.json"
MAX_RECURRENCES = 5
RECUR_COOLDOWN_SECONDS = 24 * 3600

FAILURE_RE = re.compile(
    r"\b(fail(?:ed|ure)?|error|offline|timeout|timed out|critical|exception|"
    r"crash(?:ed)?|unavailable|traceback|down)\b",
    re.IGNORECASE,
)
# Never dispatch on our own CTO summaries (avoids an infinite loop).
IGNORE_TITLE_RE = re.compile(r"^(cto:|odysseus:) ", re.IGNORECASE)


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"last_time": int(time.time()), "fingerprints": {}}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def poll_ntfy(since: int) -> list[dict]:
    url = f"{NTFY_URL}/json?poll=1&since={since}"
    req = urllib.request.Request(url, headers={"User-Agent": "Odysseus-CTO-Watch/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # ntfy down - nothing to do this minute
        print(f"ntfy poll failed: {exc}")
        return []
    messages = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("event") == "message":
            messages.append(msg)
    return messages


def fingerprint(title: str, message: str) -> str:
    text = f"{title} {message}".lower()
    text = re.sub(r"[0-9a-f]{8,}", " ", text)      # ids, uuids, hashes
    text = re.sub(r"\d+(?:\.\d+)?", " ", text)     # numbers, times, counts
    text = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha1(text[:400].encode("utf-8")).hexdigest()[:12]


def cto_prompt(title: str, message: str, fp: str, count: int, prior_notes: list[str]) -> str:
    history = "\n".join(f"- {n}" for n in prior_notes[-5:]) or "- (none)"
    recurrence = (
        f"RECURRENCE #{count}: this exact failure was seen before. "
        "The previous fix did not hold - find the ROOT cause, not the symptom."
        if count > 1 else "First occurrence."
    )
    return f"""You are the CTO of Odysseus (C-Suite officer). A SkyNet failure notification arrived.

FAILURE NOTIFICATION
Title: {title}
Message: {message}
Fingerprint: {fp}
{recurrence}
Prior attempts:
{history}

YOUR JOB (do all of it, in order):
1. INVESTIGATE: find the failing component. Evidence first - logs (`journalctl -u <unit> -n 100`, `tail`), service state (`systemctl status`, `curl` health endpoints), test output, recent git changes (`git log`, `git diff`). Name the exact file, line or service.
2. ROOT CAUSE: state why it failed in one sentence. If it is a recurrence, explain why the earlier fix did not hold.
3. CORRECT IT: make the minimal durable fix with your tools (edit files, fix config, correct code). If a service restart is needed, do it. Do not leave a TODO.
4. VERIFY: re-run the failing check, test or endpoint and show it passing. A fix without verification is not a fix.
5. DOCUMENT with the Archivist: fetch the archivist skill with `manage_skills action=view name=archivist` and follow it. Record under Known errors: date, symptom, root cause, fix, verification, fingerprint {fp}.
6. REPORT: send a short summary via ntfy:
   curl -s -H 'Title: CTO: fixed {fp}' -d '<cause one line> | <fix one line> | verified' {NTFY_URL}
7. If you cannot fix it, say plainly what blocks you and push that to ntfy with the same title prefix.

Do not repeat a call that already returned data. Verify before you declare DONE."""


def dispatch(state: dict, msg: dict, fp: str) -> None:
    from core.database import SessionLocal, ScheduledTask  # noqa: E402

    now = datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC, like the DB
    entry = state["fingerprints"].setdefault(fp, {
        "count": 0, "first_seen": now.isoformat(), "last_seen": None,
        "task_id": None, "status": "new", "notes": [],
    })
    entry["count"] += 1
    entry["last_seen"] = now.isoformat()
    title = str(msg.get("title") or "SkyNet failure")
    message = str(msg.get("message") or "")
    entry["notes"].append(f"{now:%Y-%m-%d %H:%M} UTC: {message[:160]}")

    db = SessionLocal()
    try:
        task = None
        if entry.get("task_id"):
            task = db.query(ScheduledTask).filter(ScheduledTask.id == entry["task_id"]).first()

        prompt = cto_prompt(title, message, fp, entry["count"], entry["notes"])

        if task is not None:
            last_run = task.last_run or task.updated_at
            cooldown_done = last_run and (now - last_run) > timedelta(seconds=RECUR_COOLDOWN_SECONDS)
            if entry["count"] > MAX_RECURRENCES:
                entry["status"] = "chronic"
                print(f"CHRONIC ({entry['count']}x) - not dispatching: {fp}")
            elif task.status == "active":
                print(f"CTO task already active - not duplicating: {fp}")
            elif cooldown_done:
                task.status = "active"
                task.next_run = now
                task.scheduled_date = now
                task.schedule = "once"
                task.prompt = prompt
                db.commit()
                entry["status"] = "reopened"
                print(f"Reopened CTO task {task.id} for recurrence #{entry['count']}: {fp}")
            else:
                print(f"In 24h cooldown - not re-dispatching: {fp}")
        elif entry["count"] <= MAX_RECURRENCES:
            task_id = str(uuid.uuid4())
            db.add(ScheduledTask(
                id=task_id,
                owner="admin",
                name=f"CTO: investigate failure {fp}",
                prompt=prompt,
                task_type="llm",
                schedule="once",
                scheduled_date=now,
                next_run=now,
                status="active",
                output_target="session",
                notifications_enabled=True,
            ))
            db.commit()
            entry["task_id"] = task_id
            entry["status"] = "dispatched"
            print(f"Dispatched CTO task {task_id}: {fp}")
    finally:
        db.close()


def main() -> int:
    state = load_state()
    # ntfy `since` is inclusive - +1 avoids re-reading the last message.
    messages = poll_ntfy(int(state.get("last_time") or time.time()) + 1)
    dispatched = 0
    for msg in messages:
        state["last_time"] = max(int(state.get("last_time") or 0), int(msg.get("time") or 0))
        title = str(msg.get("title") or "")
        message = str(msg.get("message") or "")
        if IGNORE_TITLE_RE.match(title):
            continue
        if not FAILURE_RE.search(title + " " + message):
            continue
        dispatch(state, msg, fingerprint(title, message))
        dispatched += 1
    save_state(state)
    print(f"checked {len(messages)} message(s), {dispatched} failure(s) handled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
