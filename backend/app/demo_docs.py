import os

import fitz

from .config import UPLOAD_DIR

EDGES = [
    ("web", "gateway"),
    ("gateway", "orders"),
    ("gateway", "inventory"),
    ("orders", "payments"),
    ("payments", "postgres"),
    ("inventory", "redis"),
]

POSITIONS = {
    "web": (60, 120),
    "gateway": (230, 120),
    "orders": (400, 70),
    "inventory": (400, 190),
    "payments": (570, 70),
    "postgres": (720, 70),
    "redis": (570, 190),
}

RUNBOOKS = {
    "payments": """Payments service runbook

Symptoms
- checkout latency above 2s, HTTP 502 from orders
- "database error: connection refused by postgres"
- "timeout" while handling /checkout

Likely causes
1. Postgres connection pool exhausted or database restarted.
2. Bad deploy of payments (TypeError in amount calculation).
3. Network latency between payments and postgres.

Checks
- docker compose ps postgres
- docker compose logs payments --tail 100
- curl http://payments:8000/health

Fixes
- Restart payments to recycle DB connections: docker compose restart payments
- If a fresh deploy correlates with the errors, roll back the image.
- If the socket backlog is saturated, raise net.core.somaxconn.

Rollback
- docker compose up -d --no-deps --force-recreate payments
""",
    "orders": """Orders service runbook

Symptoms
- HTTP 502 "downstream payments failed"
- error spikes that start after payments errors

Notes
Orders is usually the first *loud* service when payments breaks, because it
calls payments synchronously. Do not restart orders first: check payments.
""",
    "inventory": """Inventory service runbook

Symptoms
- "redis error: connection refused by redis"
- gateway errors mentioning inventory
- slow checkout when redis is down

Checks
- docker compose logs redis --tail 50
- docker compose exec redis redis-cli ping

Fixes
- docker compose restart inventory
- docker compose exec redis redis-cli FLUSHDB (only if cache corruption suspected)
""",
    "gateway": """Gateway service runbook

Symptoms
- HTTP 502 from web, errors naming orders or inventory
- high p95 latency with no local errors

Notes
The gateway is an aggregator: its errors usually mirror a downstream failure.
Identify which downstream is failing from the "downstream call failed" line.
""",
    "web": """Web service runbook

Symptoms
- users see 5xx, loadgen reports failures
- errors always name gateway as the failed downstream

Notes
Web is the entry point and the loudest service during any outage. Treat its
errors as a symptom, not the root cause, unless gateway is healthy.
""",
}


def _new_doc():
    return fitz.open()


def architecture_pdf(path: str):
    doc = _new_doc()
    page = doc.new_page(width=842, height=595)
    page.insert_text((40, 50), "Checkout platform - architecture", fontsize=20)
    page.insert_text(
        (40, 75),
        "Services communicate over HTTP. Postgres backs payments, Redis backs inventory.",
        fontsize=10,
        color=(0.3, 0.3, 0.3),
    )

    centers = {}
    for name, (x, y) in POSITIONS.items():
        rect = fitz.Rect(x, y, x + 100, y + 36)
        page.draw_rect(rect, color=(0.15, 0.3, 0.6), width=1.2)
        page.insert_text((x + 12, y + 23), name, fontsize=11, color=(0.1, 0.1, 0.2))
        centers[name] = fitz.Point(x + 50, y + 18)

    for source, target in EDGES:
        start, end = centers[source], centers[target]
        page.draw_line(start, end, color=(0.4, 0.4, 0.4), width=1.1)
        page.draw_line(end, fitz.Point(end.x - 7, end.y - 4), color=(0.4, 0.4, 0.4), width=1.1)
        page.draw_line(end, fitz.Point(end.x - 7, end.y + 4), color=(0.4, 0.4, 0.4), width=1.1)

    page.insert_text(
        (40, 540),
        "Dependency list: " + ", ".join(f"{s} -> {t}" for s, t in EDGES),
        fontsize=8,
        color=(0.35, 0.35, 0.35),
    )
    doc.save(path)
    doc.close()


def runbook_pdf(service: str, text: str, path: str):
    doc = _new_doc()
    page = doc.new_page()
    y = 60
    for line in text.splitlines():
        if y > 780:
            page = doc.new_page()
            y = 60
        page.insert_text((50, y), line[:110], fontsize=10)
        y += 15
    doc.save(path)
    doc.close()


def build_demo_docs() -> list[dict]:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    items = []

    path = os.path.join(UPLOAD_DIR, "architecture.pdf")
    architecture_pdf(path)
    items.append({"name": "architecture.pdf", "kind": "diagram", "path": path})

    for service, text in RUNBOOKS.items():
        path = os.path.join(UPLOAD_DIR, f"runbook-{service}.pdf")
        runbook_pdf(service, text, path)
        items.append({"name": f"runbook-{service}.pdf", "kind": "runbook", "path": path})

    for item in items:
        doc = fitz.open(item["path"])
        item["text"] = "\n".join(page.get_text() for page in doc)
        doc.close()
    return items
