from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from .db import get_session
from .groups import group_counts, list_groups, resolve_group
from .ws import hub

router = APIRouter()


@router.get("/api/groups")
async def get_groups(
    status: str | None = None, limit: int = 50, db: Session = Depends(get_session)
):
    groups = list_groups(status=status, limit=limit)
    return {
        "groups": [group.model_dump(mode="json") for group in groups],
        "counts": group_counts(),
    }


@router.post("/api/groups/{group_id}/resolve")
async def resolve(group_id: str, payload: dict | None = None):
    status = (payload or {}).get("status") or "resolved"
    group = resolve_group(group_id, status=status, resolved_by="manual")
    if not group:
        raise HTTPException(404, "group not found")
    await hub.broadcast({"type": "group", "group": group.model_dump(mode="json")})
    return group.model_dump(mode="json")
