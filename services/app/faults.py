import json
import os

from .config import FAULT_FILE

_cache = {"mtime": None, "data": {}}


def _load():
    try:
        mtime = os.stat(FAULT_FILE).st_mtime
    except OSError:
        return {}
    if mtime != _cache["mtime"]:
        try:
            with open(FAULT_FILE, encoding="utf-8") as fh:
                _cache["data"] = json.load(fh)
        except (OSError, ValueError):
            _cache["data"] = {}
        _cache["mtime"] = mtime
    return _cache["data"]


def get_fault(service: str):
    return _load().get(service)
