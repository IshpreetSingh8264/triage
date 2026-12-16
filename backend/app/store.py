import json

from sqlmodel import Session as DbSession

from .db import engine
from .models import ChatSession, Message, new_id, utc_iso, utcnow


def add_message(
    session_id: str,
    role: str,
    kind: str = "text",
    content: str = "",
    data: dict | None = None,
) -> Message:
    with DbSession(engine) as db:
        chat = db.get(ChatSession, session_id)
        if chat:
            chat.updated_at = utcnow()
            db.add(chat)
        message = Message(
            id=new_id("msg"),
            session_id=session_id,
            role=role,
            kind=kind,
            content=content,
            data_json=json.dumps(data or {}, default=str),
        )
        db.add(message)
        db.commit()
        db.refresh(message)
    return message


def message_dict(message: Message) -> dict:
    return {
        "id": message.id,
        "session_id": message.session_id,
        "role": message.role,
        "kind": message.kind,
        "content": message.content,
        "data": json.loads(message.data_json or "{}"),
        "created_at": utc_iso(message.created_at),
    }
