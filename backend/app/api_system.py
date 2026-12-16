from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlmodel import Session

from .api_sessions import spawn_investigation
from .db import get_session
from .groups import list_groups
from .models import ChatSession, new_id
from .store import add_message

router = APIRouter()


@router.post("/api/system/investigate")
async def system_investigate(db: Session = Depends(get_session)):
    open_groups = list_groups(status="open", limit=40)
    recent = [group for group in list_groups(limit=40) if group.status != "open"][:10]

    chat = ChatSession(
        id=new_id("ses"),
        incident_id=None,
        title=f"System-wide investigation · {datetime.now(timezone.utc).strftime('%H:%M UTC')}",
    )
    db.add(chat)
    db.commit()
    db.refresh(chat)

    if not open_groups:
        add_message(
            chat.id,
            "assistant",
            "text",
            "No open error groups right now. Everything tracked is recovered or resolved.",
        )
        return {
            "session": chat.model_dump(mode="json"),
            "started": False,
            "open_groups": 0,
        }

    lines = [
        f"- {group.service}: {group.template[:110]} "
        f"(x{group.count}, open since {datetime.fromtimestamp(group.first_seen, timezone.utc).strftime('%H:%M')} UTC)"
        for group in open_groups
    ]
    context = (
        "Investigate every unsolved error group across the whole system, not one incident.\n\n"
        "Open groups:\n" + "\n".join(lines)
    )
    if recent:
        context += "\n\nRecently closed groups (do NOT report these as new):\n" + "\n".join(
            f"- {group.service}: {group.template[:90]} -> {group.status} ({group.resolved_by})"
            for group in recent
        )
    context += (
        "\n\nProduce one prioritized report: which groups likely share a root cause, "
        "which to fix first, and a concrete approval-gated fix for each. Use the tools; "
        "call get_error_groups to see the full tracked history."
    )
    add_message(chat.id, "user", "text", context)
    status = spawn_investigation(chat.id)
    return {
        "session": chat.model_dump(mode="json"),
        "started": True,
        "open_groups": len(open_groups),
        "status": status,
    }
