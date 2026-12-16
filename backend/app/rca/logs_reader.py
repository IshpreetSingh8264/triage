import os

from .traces import parse_ts


def read_entries(log_dir: str, since_ts: float, until_ts: float | None = None) -> list[dict]:
    entries = []
    try:
        names = sorted(os.listdir(log_dir))
    except OSError:
        return entries
    for name in names:
        if not name.endswith(".jsonl"):
            continue
        path = os.path.join(log_dir, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = __import__("json").loads(line)
                    except ValueError:
                        continue
                    ts = parse_ts(entry.get("ts"))
                    if ts >= since_ts and (until_ts is None or ts <= until_ts):
                        entries.append(entry)
        except OSError:
            continue
    entries.sort(key=lambda entry: entry.get("ts") or "")
    return entries


def error_templates(entries: list[dict]) -> dict:
    out = {}
    for entry in entries:
        if entry.get("level") != "ERROR":
            continue
        service = entry.get("service", "?")
        msg = entry.get("msg", "")[:120]
        bucket = out.setdefault(service, {})
        bucket[msg] = bucket.get(msg, 0) + 1
    return {
        service: sorted(items.items(), key=lambda item: item[1], reverse=True)[:5]
        for service, items in out.items()
    }
