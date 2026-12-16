from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from .approvals_service import EXECUTOR_PAUSED, create_approval, decide_approval
from .db import get_session
from .executor import classify
from .models import Approval, AuditEvent, ChatSession, PermissionRule
from .ws import hub

router = APIRouter()


@router.post("/api/sessions/{session_id}/fixes")
async def propose_fix(
    session_id: str, payload: dict, db: Session = Depends(get_session)
):
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(404, "session not found")

    fix = payload.get("fix") or payload
    approval = await create_approval(session_id, fix)
    if not approval:
        raise HTTPException(400, "command is required")
    return {**approval.model_dump(mode="json"), "classification": classify(approval.command)}


@router.get("/api/approvals")
async def list_approvals(db: Session = Depends(get_session), status: str | None = None):
    query = select(Approval).order_by(Approval.created_at.desc()).limit(100)
    if status:
        query = query.where(Approval.status == status)
    return [row.model_dump(mode="json") for row in db.exec(query).all()]


@router.post("/api/approvals/{approval_id}/decision")
async def decide(approval_id: str, payload: dict):
    code, body = await decide_approval(
        approval_id,
        payload.get("decision"),
        password=payload.get("password"),
        confirm=bool(payload.get("confirm_dangerous") or payload.get("confirm")),
        reason=payload.get("reason") or "",
    )
    if code >= 400:
        raise HTTPException(code, body)
    return body


@router.get("/api/permissions")
async def list_permissions(db: Session = Depends(get_session)):
    rows = db.exec(select(PermissionRule)).all()
    return [row.model_dump(mode="json") for row in rows]


@router.delete("/api/permissions/{rule_id}")
async def delete_permission(rule_id: str, db: Session = Depends(get_session)):
    rule = db.get(PermissionRule, rule_id)
    if not rule:
        raise HTTPException(404, "rule not found")
    db.delete(rule)
    db.commit()
    return {"deleted": rule_id}


@router.get("/api/audit")
async def audit_log(db: Session = Depends(get_session), limit: int = 100):
    rows = db.exec(
        select(AuditEvent).order_by(AuditEvent.ts.desc()).limit(limit)
    ).all()
    return [row.model_dump(mode="json") for row in rows]


@router.get("/api/executor")
async def executor_status():
    return {"paused": EXECUTOR_PAUSED["value"], "simulated": True}


@router.post("/api/executor/pause")
async def pause_executor(payload: dict):
    EXECUTOR_PAUSED["value"] = bool(payload.get("paused"))
    await hub.broadcast({"type": "executor", "paused": EXECUTOR_PAUSED["value"]})
    return {"paused": EXECUTOR_PAUSED["value"]}
