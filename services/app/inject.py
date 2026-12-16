import json
import os
import sys

from .config import FAULT_FILE

USAGE = "usage: python -m app.inject <service> <mode|clear> [value|error]"


def main():
    if len(sys.argv) < 3:
        print(USAGE)
        raise SystemExit(1)

    service, mode = sys.argv[1], sys.argv[2]
    value = sys.argv[3] if len(sys.argv) > 3 else None

    data = {}
    if os.path.exists(FAULT_FILE):
        try:
            with open(FAULT_FILE, encoding="utf-8") as fh:
                data = json.load(fh)
        except ValueError:
            data = {}

    if mode == "clear":
        data.pop(service, None)
    else:
        fault = {"mode": mode}
        if value is not None:
            try:
                fault["value"] = float(value)
            except ValueError:
                fault["error"] = value
        data[service] = fault

    with open(FAULT_FILE, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    print(json.dumps(data))


if __name__ == "__main__":
    main()
