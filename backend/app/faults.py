import json
import os
import threading

from .config import FAULT_FILE

_lock = threading.Lock()


def _read():
    try:
        with open(FAULT_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write(faults: dict) -> None:
    os.makedirs(os.path.dirname(FAULT_FILE), exist_ok=True)
    tmp = FAULT_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(faults, fh, indent=2)
    os.replace(tmp, FAULT_FILE)


def read_faults() -> dict:
    return _read()


def write_faults(faults: dict) -> dict:
    with _lock:
        _write(faults)
    return faults


def set_fault(service: str, mode: str, value=None) -> dict:
    with _lock:
        faults = _read()
        if mode == "clear":
            faults.pop(service, None)
        else:
            fault = {"mode": mode}
            if value is not None:
                fault["value"] = value
            faults[service] = fault
        _write(faults)
        return faults
