import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .api_approvals import router as approvals_router
from .api_faults import router as faults_router
from .api_groups import router as groups_router
from .api_incidents import router as incidents_router
from .api_logs import router as logs_router
from .api_llm import router as llm_router
from .api_sessions import router as sessions_router
from .api_stats import router as stats_router
from .api_system import router as system_router
from .db import init_db
from .docs_api import router as docs_router
from .groups import backfill_groups
from .logs import stream_logs
from .llm_runtime import load_from_db
from .recovery import auto_recover
from .rca.llm import available as llm_available
from .ws import hub


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_from_db()
    backfill_groups()
    tasks = [asyncio.create_task(stream_logs()), asyncio.create_task(auto_recover())]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Triage backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(incidents_router)
app.include_router(sessions_router)
app.include_router(faults_router)
app.include_router(approvals_router)
app.include_router(logs_router)
app.include_router(docs_router)
app.include_router(stats_router)
app.include_router(llm_router)
app.include_router(groups_router)
app.include_router(system_router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "llm": llm_available(),
        "model": config.LLM_MODEL or None,
        "demo_mode": config.DEMO_MODE,
    }


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
    except Exception:
        hub.disconnect(ws)
