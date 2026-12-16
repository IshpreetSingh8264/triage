import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .db import get_session
from .groups import resolve_groups_for_incident, upsert_group
from .models import ChatSession, Incident, new_id, utcnow
from .store import add_message
from .ws import hub

router = APIRouter()
_SESSION_LOCK = asyncio.Lock()


@router.post("/internal/incidents")
async def ingest_incident(payload: dict, db: Session = Depends(get_session)):
    now = time.time()
    existing = db.exec(
        select(Incident)
        .where(
            Incident.service == payload.get("service", "?"),
            Incident.template == payload.get("template", ""),
            Incident.status == "open",
        )
        .order_by(Incident.last_seen.desc())
    ).first()

    if existing and now - existing.last_seen < 300:
        existing.count += int(payload.get("count") or 1)
        existing.last_seen = float(payload.get("last_seen") or now)
        db.add(existing)
        db.commit()
        db.refresh(existing)
        incident, created = existing, False
    else:
        incident = Incident(
            id=new_id("inc"),
            service=payload.get("service", "?"),
            rule=payload.get("rule", "unknown"),
            severity=payload.get("severity", "medium"),
            title=payload.get("title", "Incident"),
            template=payload.get("template", ""),
            sample=payload.get("sample", ""),
            count=int(payload.get("count") or 1),
            first_seen=float(payload.get("first_seen") or now),
            last_seen=float(payload.get("last_seen") or now),
            trace_id=payload.get("trace_id"),
        )
        db.add(incident)
        db.commit()
        db.refresh(incident)
        created = True

    upsert_group(
        db,
        service=incident.service,
        rule=incident.rule,
        template=incident.template,
        sample=incident.sample,
        count=int(payload.get("count") or 1),
        first_seen=incident.first_seen,
        last_seen=incident.last_seen,
    )
    db.commit()

    await hub.broadcast(
        {
            "type": "incident",
            "incident": incident.model_dump(mode="json"),
            "created": created,
        }
    )
    return {"id": incident.id, "created": created}


@router.get("/api/incidents")
async def list_incidents(db: Session = Depends(get_session), limit: int = 100):
    rows = db.exec(
        select(Incident).order_by(Incident.created_at.desc()).limit(limit)
    ).all()
    return [row.model_dump(mode="json") for row in rows]


@router.get("/api/incidents/{incident_id}")
async def get_incident(incident_id: str, db: Session = Depends(get_session)):
    incident = db.get(Incident, incident_id)
    if not incident:
        return {"error": "not found"}
    return incident.model_dump(mode="json")


@router.post("/api/incidents/{incident_id}/session")
async def open_session(incident_id: str, db: Session = Depends(get_session)):
    incident = db.get(Incident, incident_id)
    if not incident:
        return {"error": "not found"}

    async with _SESSION_LOCK:
        existing = db.exec(
            select(ChatSession)
            .where(
                ChatSession.incident_id == incident_id,
                ChatSession.status == "active",
            )
            .order_by(ChatSession.updated_at.desc())
        ).first()

        if existing:
            return existing.model_dump(mode="json")

        chat = ChatSession(
            id=new_id("ses"),
            incident_id=incident_id,
            title=incident.title,
        )
        db.add(chat)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.exec(
                select(ChatSession)
                .where(
                    ChatSession.incident_id == incident_id,
                    ChatSession.status == "active",
                )
                .order_by(ChatSession.updated_at.desc())
            ).first()
            if existing:
                return existing.model_dump(mode="json")
            raise HTTPException(409, "could not open a session")

    db.refresh(chat)
    add_message(
        chat.id,
        "assistant",
        "incident",
        f"Incident detected: {incident.title}",
        incident.model_dump(mode="json"),
    )
    return chat.model_dump(mode="json")


@router.patch("/api/incidents/{incident_id}")
async def update_incident(
    incident_id: str, payload: dict, db: Session = Depends(get_session)
):
    incident = db.get(Incident, incident_id)
    if not incident:
        return {"error": "not found"}
    if "status" in payload:
        incident.status = payload["status"]
        if incident.status == "open":
            incident.resolved_at = None
        else:
            incident.resolved_at = utcnow()
    db.add(incident)
    db.commit()
    db.refresh(incident)
    if incident.status in ("resolved", "recovered"):
        resolve_groups_for_incident(
            incident,
            status="resolved" if incident.status == "resolved" else "recovered",
            resolved_by="manual",
        )
    return incident.model_dump(mode="json")
