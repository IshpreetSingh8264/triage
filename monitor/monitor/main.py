import argparse
import json
import os
import time

import httpx

from .cluster import ClusterTracker
from .rules import load_rules
from .tailer import LogTailer

LOG_DIR = os.getenv("LOG_DIR", "/logs")
DATA_DIR = os.getenv("DATA_DIR", "/data")
RULES_FILE = os.getenv("RULES_FILE", "/config/rules.yaml")
BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8080")
SCAN_INTERVAL = float(os.getenv("SCAN_INTERVAL", "5"))
WINDOW = float(os.getenv("WINDOW_SECONDS", "30"))
THRESHOLD = int(os.getenv("THRESHOLD", "3"))
COOLDOWN = float(os.getenv("COOLDOWN_SECONDS", "60"))


def post_incident(incident):
    try:
        httpx.post(
            f"{BACKEND_URL.rstrip('/')}/internal/incidents",
            json=incident,
            timeout=2,
        )
    except Exception as exc:
        print(
            f"[monitor] backend unavailable ({exc}); incident not delivered: "
            f"{incident['title']}",
            flush=True,
        )


def run_once(tailer, rules, tracker, dry_run=False):
    entries = tailer.read_new()
    found = []
    for entry in entries:
        for rule in rules:
            if not rule.matches(entry):
                continue
            incident = tracker.add(
                entry.get("service", "?"),
                rule.name,
                rule.severity,
                entry.get("msg", ""),
                entry,
            )
            if incident:
                found.append(incident)
                if dry_run:
                    print(
                        "[monitor] DRY-RUN incident: " + json.dumps(incident),
                        flush=True,
                    )
                else:
                    print("[monitor] incident: " + incident["title"], flush=True)
                    post_incident(incident)
    return len(entries), found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tailer = LogTailer(LOG_DIR, DATA_DIR)
    tracker = ClusterTracker(WINDOW, THRESHOLD, COOLDOWN)

    while True:
        rules = load_rules(RULES_FILE)
        seen, found = run_once(tailer, rules, tracker, args.dry_run)
        print(
            f"[monitor] scanned {seen} new lines, {len(found)} incident(s)",
            flush=True,
        )
        if args.once:
            break
        time.sleep(SCAN_INTERVAL)


if __name__ == "__main__":
    main()
