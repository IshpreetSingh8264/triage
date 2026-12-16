import asyncio
import random
import time
import uuid

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .config import DOWNSTREAMS, POSTGRES_DSN, REDIS_URL, SERVICE_NAME
from .db import do_postgres_work, do_redis_work
from .faults import get_fault
from .logging_setup import log_event
from .tracing import parent_span_id, span_id, trace_id

app = FastAPI(title=f"{SERVICE_NAME} service")


@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id.set(request.headers.get("x-trace-id") or uuid.uuid4().hex[:16])
    parent_span_id.set(request.headers.get("x-span-id"))
    span_id.set(uuid.uuid4().hex[:8])
    response = await call_next(request)
    response.headers["x-trace-id"] = trace_id.get() or ""
    response.headers["x-span-id"] = span_id.get() or ""
    return response


@app.get("/health")
async def health():
    return {"service": SERVICE_NAME, "status": "ok"}


def _error_kind(exc: Exception) -> str:
    text = str(exc).lower()
    if "timed out" in text or "timeout" in text:
        return "timeout"
    if "connect" in text or "connection" in text:
        return "connection_error"
    return "downstream_error"


@app.get("/checkout")
async def checkout():
    started = time.perf_counter()
    fault = get_fault(SERVICE_NAME) or {}
    mode = fault.get("mode")

    if mode == "crash":
        log_event(
            "ERROR",
            "service unavailable: crash loop",
            error_type="service_unavailable",
        )
        return JSONResponse(
            status_code=503,
            content={"service": SERVICE_NAME, "error": "service unavailable"},
        )

    if mode == "error":
        detail = fault.get("error", "unhandled exception")
        log_event(
            "ERROR", f"unhandled exception: {detail}", error_type="unhandled_exception"
        )
        raise HTTPException(status_code=500, detail=detail)

    if mode == "bad_deploy" and random.random() < 0.35:
        log_event(
            "ERROR",
            "TypeError: 'NoneType' object has no attribute 'amount'",
            error_type="type_error",
        )
        raise HTTPException(status_code=500, detail="internal server error")

    if mode == "noisy" and random.random() < 0.6:
        # shadow error: loud in the logs, but it does not fail the request
        log_event(
            "ERROR",
            "background cache refresh failed, retrying",
            error_type="background_error",
        )

    if mode == "latency":
        await asyncio.sleep(float(fault.get("value", 2.0)))

    downstream = {}
    for name, base in DOWNSTREAMS.items():
        call_started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(
                    base.rstrip("/") + "/checkout",
                    headers={
                        "x-trace-id": trace_id.get() or "",
                        "x-span-id": span_id.get() or "",
                    },
                )
            latency = round((time.perf_counter() - call_started) * 1000, 1)
            downstream[name] = resp.status_code
            if resp.status_code >= 500:
                raise RuntimeError(
                    f"downstream {name} returned HTTP {resp.status_code}"
                )
            log_event(
                "INFO",
                f"downstream ok: {name}",
                downstream=name,
                http_status=resp.status_code,
                latency_ms=latency,
            )
        except Exception as exc:
            latency = round((time.perf_counter() - call_started) * 1000, 1)
            log_event(
                "ERROR",
                f"downstream call failed: {name}: {exc}",
                error_type=_error_kind(exc),
                downstream=name,
                latency_ms=latency,
            )
            raise HTTPException(status_code=502, detail=f"downstream {name} failed")

    if POSTGRES_DSN:
        try:
            if mode == "db_latency":
                await asyncio.sleep(float(fault.get("value", 2.0)))
            if mode == "db_down":
                raise RuntimeError("connection refused by postgres")
            await run_in_threadpool(do_postgres_work)
        except Exception as exc:
            log_event("ERROR", f"database error: {exc}", error_type="db_error")
            raise HTTPException(status_code=503, detail="database unavailable")

    if REDIS_URL:
        try:
            if mode == "db_latency":
                await asyncio.sleep(float(fault.get("value", 2.0)))
            if mode == "db_down":
                raise RuntimeError("connection refused by redis")
            await run_in_threadpool(do_redis_work)
        except Exception as exc:
            log_event("ERROR", f"redis error: {exc}", error_type="redis_error")
            raise HTTPException(status_code=503, detail="cache unavailable")

    latency = round((time.perf_counter() - started) * 1000, 1)
    log_event("INFO", "checkout completed", http_status=200, latency_ms=latency)
    return {
        "service": SERVICE_NAME,
        "ok": True,
        "downstream": downstream,
        "latency_ms": latency,
    }
