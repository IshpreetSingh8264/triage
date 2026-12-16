import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from .db import get_session
from .diagnose import run_diagnosis
from .agent import run_investigation
from .models import Approval, ChatSession, Incident, Message, utc_iso
from .store import add_message, message_dict
from .ws import hub

router = APIRouter()

TASKS = set()
RUNNING: dict[str, asyncio.Task] = {}
QUEUED: set[str] = set()


def spawn(coro):
    task = asyncio.create_task(coro)
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)


def spawn_investigation(session_id: str, max_steps: int | None = None) -> str:
    """Run now, or queue behind the run already active for this session."""
    task = RUNNING.get(session_id)
    if task and not task.done():
        QUEUED.add(session_id)
        return "queued"
    QUEUED.discard(session_id)
    task = asyncio.create_task(run_investigation(session_id, max_steps))
    RUNNING[session_id] = task
    task.add_done_callback(lambda finished: _investigation_done(session_id, finished))
    return "started"


def _investigation_done(session_id: str, task: asyncio.Task) -> None:
    RUNNING.pop(session_id, None)
    if session_id in QUEUED:
        QUEUED.discard(session_id)
        spawn_investigation(session_id)


@router.get("/api/sessions")
async def list_sessions(
    db: Session = Depends(get_session), status: str | None = None, limit: int = 100
):
    query = select(ChatSession).order_by(ChatSession.updated_at.desc()).limit(limit)
    if status:
        query = query.where(ChatSession.status == status)
    rows = db.exec(query).all()
    incident_ids = [row.incident_id for row in rows if row.incident_id]
    incidents = (
        {
            item.id: item
            for item in db.exec(select(Incident).where(Incident.id.in_(incident_ids))).all()
        }
        if incident_ids
        else {}
    )
    result = []
    for row in rows:
        incident = incidents.get(row.incident_id)
        result.append(
            {
                **row.model_dump(mode="json"),
                "service": incident.service if incident else None,
                "severity": incident.severity if incident else None,
                "incident_title": incident.title if incident else None,
                "incident_status": incident.status if incident else None,
                "incident_resolved_at": utc_iso(incident.resolved_at) if incident else None,
            }
        )
    return result


@router.get("/api/sessions/{session_id}")
async def get_session_detail(session_id: str, db: Session = Depends(get_session)):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    messages = db.exec(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at)
    ).all()

    # The approval card is stored when the fix is proposed. Reconcile it with
    # the live Approval row so an executed/denied fix never shows "pending"
    # again after a reload.
    approval_ids = []
    for message in messages:
        if message.kind != "approval":
            continue
        try:
            approval_id = json.loads(message.data_json or "{}").get("id")
        except ValueError:
            continue
        if approval_id:
            approval_ids.append(approval_id)
    live = (
        {
            row.id: row.model_dump(mode="json")
            for row in db.exec(
                select(Approval).where(Approval.id.in_(approval_ids))
            ).all()
        }
        if approval_ids
        else {}
    )
    rendered = []
    for message in messages:
        data = message_dict(message)
        if message.kind == "approval" and data["data"].get("id") in live:
            data["data"] = {**data["data"], **live[data["data"]["id"]]}
        rendered.append(data)

    return {
        "session": chat.model_dump(mode="json"),
        "messages": rendered,
    }


@router.patch("/api/sessions/{session_id}")
async def update_session(
    session_id: str, payload: dict, db: Session = Depends(get_session)
):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    for field in ("title", "status", "summary"):
        if field in payload:
            setattr(chat, field, payload[field])
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat.model_dump(mode="json")


@router.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str, db: Session = Depends(get_session)):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    messages = db.exec(select(Message).where(Message.session_id == session_id)).all()
    for message in messages:
        db.delete(message)
    db.delete(chat)
    db.commit()
    return {"deleted": session_id}


@router.post("/api/sessions/{session_id}/messages")
async def post_message(
    session_id: str, payload: dict, db: Session = Depends(get_session)
):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    content = (payload.get("content") or "").strip()
    if not content:
        raise HTTPException(400, "empty message")
    message = add_message(session_id, "user", "text", content)
    dumped = message_dict(message)
    await hub.broadcast(
        {"type": "message", "session_id": session_id, "message": dumped}
    )
    investigation = None
    if payload.get("investigate"):
        investigation = spawn_investigation(session_id)
    return {"message": dumped, "investigation": investigation}


@router.post("/api/sessions/{session_id}/diagnose")
async def diagnose(session_id: str, db: Session = Depends(get_session)):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    spawn(run_diagnosis(session_id))
    return {"status": "started", "session_id": session_id}


@router.post("/api/sessions/{session_id}/investigate")
async def investigate(
    session_id: str, payload: dict | None = None, db: Session = Depends(get_session)
):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")
    max_steps = (payload or {}).get("max_steps")
    status = spawn_investigation(session_id, int(max_steps) if max_steps else None)
    return {"status": status, "session_id": session_id}
