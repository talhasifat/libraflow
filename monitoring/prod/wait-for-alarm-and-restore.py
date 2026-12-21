#!/usr/bin/env python3
"""Watch one PROD alarm during an approved test, then run its prepared recovery command."""

import argparse
from datetime import datetime, timezone
import json
import os
import subprocess
import time


def event(name, **fields):
    print(json.dumps({"event": name, "utc": datetime.now(timezone.utc).isoformat(), **fields}), flush=True)


def watch(alarm, profile, remaining, interval):
    deadline = time.monotonic() + remaining
    command = [
        "aws", "cloudwatch", "describe-alarms", "--profile", profile, "--region", "us-east-2",
        "--alarm-names", alarm, "--query", "MetricAlarms[0].StateValue", "--output", "text",
        "--cli-connect-timeout", "3", "--cli-read-timeout", "3", "--no-cli-pager",
    ]
    while (budget := deadline - time.monotonic()) > 0:
        response = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=min(6, budget),
            env={**os.environ, "AWS_MAX_ATTEMPTS": "1"},
        )
        state = response.stdout.strip()
        event("alarm-polled", state=state)
        if state == "ALARM":
            return "alarm"
        if state != "OK":
            raise ValueError(f"Expected OK or ALARM for {alarm}, got {state!r}")
        time.sleep(max(0, min(interval, deadline - time.monotonic())))
    return "deadline"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("alarm", help="Exact alarm name with a verified OK baseline immediately before disruption")
    parser.add_argument("--started-at", type=datetime.fromisoformat, required=True, help="Actual scale-down time with UTC offset")
    parser.add_argument("--profile", default="libraflow")
    parser.add_argument("--limit-seconds", type=int, default=300)
    parser.add_argument("--poll-seconds", type=int, default=5)
    parser.add_argument("--restore", nargs=argparse.REMAINDER, required=True, help="Prepared recovery command and arguments, placed last")
    args = parser.parse_args()
    if not args.alarm.startswith("trainee-30260-libraflow-alarm-prod-") or not args.restore:
        parser.error("provide the assigned PROD alarm and an explicit recovery command")
    if args.started_at.utcoffset() is None or not 1 <= args.limit_seconds <= 300 or not 1 <= args.poll_seconds <= 10:
        parser.error("use an offset-qualified start, a 1–300 second limit and a 1–10 second poll interval")
    elapsed = (datetime.now(timezone.utc) - args.started_at).total_seconds()
    if elapsed < 0:
        parser.error("the start time must describe a disruption that already occurred")

    reason = "watch-interrupted"
    try:
        reason = watch(args.alarm, args.profile, args.limit_seconds - elapsed, args.poll_seconds)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        reason = "watch-error"
        event("watch-error", error=str(error))
    finally:
        event("restore-requested", reason=reason)
        subprocess.run(args.restore, check=True, timeout=30)
        event("restore-command-completed", reason=reason)
    return {"alarm": 0, "deadline": 4, "watch-error": 5}[reason]


if __name__ == "__main__":
    raise SystemExit(main())
