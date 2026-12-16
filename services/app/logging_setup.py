import json
import os
import threading
from datetime import datetime, timezone

from . import tracing
from .config import LOG_DIR, SERVICE_NAME

_lock = threading.Lock()
os.makedirs(LOG_DIR, exist_ok=True)
_path = os.path.join(LOG_DIR, f"{SERVICE_NAME}.jsonl")


def log_event(level: str, msg: str, **fields) -> None:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "service": SERVICE_NAME,
        "msg": msg,
        "trace_id": tracing.trace_id.get(),
        "span_id": tracing.span_id.get(),
        "parent_span_id": tracing.parent_span_id.get(),
    }
    entry.update(fields)
    line = json.dumps(entry, default=str)
    with _lock:
        with open(_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    print(line, flush=True)
