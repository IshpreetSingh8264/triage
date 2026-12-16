import re
import time
from collections import defaultdict, deque

_NUM = re.compile(r"\b\d+(?:\.\d+)?\b")
_HEX = re.compile(r"\b[0-9a-f]{8,}\b")
_URL = re.compile(r"https?://\S+")


def template(msg: str) -> str:
    text = msg.lower()
    text = _URL.sub("<url>", text)
    text = _HEX.sub("<id>", text)
    text = _NUM.sub("<n>", text)
    return text[:120]


class ClusterTracker:
    def __init__(self, window=30.0, threshold=3, cooldown=60.0):
        self.window = window
        self.threshold = threshold
        self.cooldown = cooldown
        self.hits = defaultdict(deque)
        self.last_alert = {}

    def add(self, service, rule, severity, msg, entry, now=None):
        now = now or time.time()
        key = (service, rule, template(msg))
        bucket = self.hits[key]
        bucket.append(now)
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()

        if len(bucket) < self.threshold:
            return None
        if now - self.last_alert.get(key, 0) < self.cooldown:
            return None

        self.last_alert[key] = now
        return {
            "service": service,
            "rule": rule,
            "severity": severity,
            "title": f"{rule} in {service}: {template(msg)[:60]}",
            "template": template(msg),
            "sample": msg,
            "count": len(bucket),
            "first_seen": bucket[0],
            "last_seen": now,
            "trace_id": entry.get("trace_id"),
        }
