import asyncio
import time

from fastapi import APIRouter

from .config import LOG_DIR
from .rca.logs_reader import read_entries

router = APIRouter()


@router.get("/api/logs/recent")
async def recent_logs(service: str | None = None, limit: int = 300, minutes: int = 15):
    entries = await asyncio.to_thread(
        read_entries, LOG_DIR, time.time() - minutes * 60
    )
    if service:
        entries = [e for e in entries if e.get("service") == service]
    return entries[-limit:]


@router.get("/api/traces/{trace_id}")
async def get_trace(trace_id: str, minutes: int = 15):
    entries = await asyncio.to_thread(
        read_entries, LOG_DIR, time.time() - minutes * 60
    )
    lines = [entry for entry in entries if entry.get("trace_id") == trace_id]
    services = sorted({line.get("service") for line in lines if line.get("service")})
    return {"trace_id": trace_id, "services": services, "lines": lines}
