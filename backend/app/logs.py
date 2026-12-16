import asyncio
import json
import os

from .config import DATA_DIR, LOG_DIR
from .ws import hub

OFFSETS_FILE = os.path.join(DATA_DIR, "backend_offsets.json")


def _load_offsets():
    try:
        with open(OFFSETS_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_offsets(offsets):
    tmp = OFFSETS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(offsets, fh)
    os.replace(tmp, OFFSETS_FILE)


def read_new_lines(offsets):
    entries = []
    try:
        names = sorted(os.listdir(LOG_DIR))
    except OSError:
        return entries
    for name in names:
        if not name.endswith(".jsonl"):
            continue
        path = os.path.join(LOG_DIR, name)
        offset = offsets.get(name, 0)
        try:
            if os.path.getsize(path) < offset:
                offset = 0
            with open(path, encoding="utf-8", errors="replace") as fh:
                fh.seek(offset)
                for line in fh:
                    if not line.endswith("\n"):
                        break
                    offset += len(line.encode("utf-8"))
                    try:
                        entries.append(json.loads(line))
                    except ValueError:
                        continue
                offsets[name] = offset
        except OSError:
            continue
    return entries


async def stream_logs():
    """Tail the shared log volume and broadcast new lines over the WebSocket."""
    offsets = _load_offsets()
    while True:
        entries = read_new_lines(offsets)
        if entries:
            _save_offsets(offsets)
            for entry in entries:
                await hub.broadcast({"type": "log", "line": entry})
        await asyncio.sleep(1.0)
