import json

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from .db import get_session
from .models import ChatSession, Incident, Setting

router = APIRouter()


@router.get("/api/stats")
async def stats(db: Session = Depends(get_session)):
    last = db.get(Setting, "last_diagnosis")
    open_incidents = len(
        db.exec(select(Incident).where(Incident.status == "open")).all()
    )
    sessions = len(db.exec(select(ChatSession)).all())
    return {
        "last_diagnosis": json.loads(last.value) if last else None,
        "open_incidents": open_incidents,
        "sessions": sessions,
    }
