import uuid
from datetime import datetime, timezone
from typing import Optional

from pydantic import field_serializer
from sqlmodel import Field, SQLModel


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


class UTCModel(SQLModel):
    """Serialize every datetime field as explicit UTC (RFC3339 with Z)."""

    @field_serializer(
        "created_at",
        "updated_at",
        "decided_at",
        "executed_at",
        "resolved_at",
        "ts",
        when_used="json",
        check_fields=False,
    )
    def _serialize_utc(self, value):
        return utc_iso(value) if isinstance(value, datetime) else value


class Incident(UTCModel, table=True):
    id: str = Field(primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)
    service: str
    rule: str
    severity: str
    title: str
    template: str
    sample: str
    count: int = 1
    first_seen: float
    last_seen: float
    trace_id: Optional[str] = None
    status: str = "open"
    resolved_at: Optional[datetime] = None


class ErrorGroup(UTCModel, table=True):
    """One durable error signature: service + rule + normalized message template."""

    id: str = Field(primary_key=True)
    fingerprint: str = Field(index=True, unique=True)
    service: str
    rule: str
    template: str
    sample: str = ""
    count: int = 0
    status: str = "open"
    first_seen: float = 0
    last_seen: float = 0
    resolved_at: Optional[datetime] = None
    resolved_by: str = ""
    session_id: Optional[str] = None


class ChatSession(UTCModel, table=True):
    id: str = Field(primary_key=True)
    incident_id: Optional[str] = None
    title: str
    status: str = "active"
    summary: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Message(UTCModel, table=True):
    id: str = Field(primary_key=True)
    session_id: str = Field(index=True)
    role: str
    kind: str = "text"
    content: str = ""
    data_json: str = "{}"
    created_at: datetime = Field(default_factory=utcnow)


class Approval(UTCModel, table=True):
    id: str = Field(primary_key=True)
    session_id: str = Field(index=True)
    title: str
    command: str
    risk: str = "medium"
    target_service: str = ""
    rationale: str = ""
    expected_effect: str = ""
    rollback: str = ""
    requires_sudo: bool = False
    status: str = "pending"
    scope: Optional[str] = None
    result: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    decided_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None


class PermissionRule(UTCModel, table=True):
    id: str = Field(primary_key=True)
    pattern: str
    scope: str = "always"
    session_id: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class AuditEvent(UTCModel, table=True):
    id: str = Field(primary_key=True)
    ts: datetime = Field(default_factory=utcnow)
    session_id: Optional[str] = None
    approval_id: Optional[str] = None
    actor: str = "engineer"
    action: str
    command: str = ""
    decision: str = ""
    scope: str = ""
    result: str = ""


class Doc(UTCModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    kind: str = "runbook"
    path: str = ""
    text: str = ""
    topology_json: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str
