import os
import time

import httpx

WEB_URL = os.getenv("WEB_URL", "http://web:8000")
RATE = float(os.getenv("RATE", "1.0"))


def main():
    client = httpx.Client(timeout=15.0)
    n = 0
    while True:
        n += 1
        started = time.perf_counter()
        try:
            resp = client.get(WEB_URL.rstrip("/") + "/checkout")
            elapsed = (time.perf_counter() - started) * 1000
            print(
                f"[loadgen] #{n} status={resp.status_code} in {elapsed:.0f}ms",
                flush=True,
            )
        except Exception as exc:
            print(f"[loadgen] #{n} error={exc}", flush=True)
        time.sleep(RATE)


if __name__ == "__main__":
    main()
