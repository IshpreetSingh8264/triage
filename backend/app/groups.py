from sqlmodel import Session as DbSession, select

from .db import engine
from .models import ErrorGroup, Incident, new_id, utcnow


def fingerprint(service: str, rule: str, template: str) -> str:
    return f"{service}|{rule}|{template}"


def upsert_group(
    db,
    *,
    service: str,
    rule: str,
    template: str,
    sample: str = "",
    count: int = 1,
    first_seen: float = 0,
    last_seen: float = 0,
) -> ErrorGroup:
    """One durable row per error signature; repeated identical logs just bump it."""
    key = fingerprint(service, rule, template)
    group = db.exec(select(ErrorGroup).where(ErrorGroup.fingerprint == key)).first()
    if group:
        group.count += max(1, int(count or 1))
        group.first_seen = min(group.first_seen or first_seen, first_seen)
        group.last_seen = max(group.last_seen, last_seen)
        if sample:
            group.sample = sample
        if group.status != "open":
            # recurrence after resolution: reopen and keep the history
            group.status = "open"
            group.resolved_at = None
            group.resolved_by = ""
        db.add(group)
    else:
        group = ErrorGroup(
            id=new_id("grp"),
            fingerprint=key,
            service=service,
            rule=rule,
            template=template,
            sample=sample,
            count=max(1, int(count or 1)),
            status="open",
            first_seen=first_seen,
            last_seen=last_seen,
        )
        db.add(group)
    return group


def list_groups(status: str | None = None, limit: int = 50) -> list[ErrorGroup]:
    with DbSession(engine) as db:
        query = select(ErrorGroup).order_by(ErrorGroup.last_seen.desc()).limit(limit)
        if status:
            query = query.where(ErrorGroup.status == status)
        return list(db.exec(query).all())


def group_counts() -> dict:
    groups = list_groups(limit=500)
    return {
        "open": sum(1 for group in groups if group.status == "open"),
        "recovered": sum(1 for group in groups if group.status == "recovered"),
        "resolved": sum(1 for group in groups if group.status == "resolved"),
    }


def resolve_group(
    group_id: str,
    status: str = "resolved",
    resolved_by: str = "manual",
    session_id: str | None = None,
) -> ErrorGroup | None:
    with DbSession(engine) as db:
        group = db.get(ErrorGroup, group_id)
        if not group:
            return None
        group.status = status
        group.resolved_at = utcnow()
        group.resolved_by = resolved_by
        group.session_id = session_id
        db.add(group)
        db.commit()
        db.refresh(group)
        return group


def resolve_groups_for_service(
    service: str,
    status: str = "resolved",
    resolved_by: str = "fix",
    session_id: str | None = None,
) -> int:
    with DbSession(engine) as db:
        rows = db.exec(
            select(ErrorGroup).where(
                ErrorGroup.service == service, ErrorGroup.status == "open"
            )
        ).all()
        for row in rows:
            row.status = status
            row.resolved_at = utcnow()
            row.resolved_by = resolved_by
            row.session_id = session_id
            db.add(row)
        db.commit()
        return len(rows)


def resolve_groups_for_incident(
    incident: Incident, status: str = "resolved", resolved_by: str = "manual"
) -> ErrorGroup | None:
    """Resolve the matching group unless another open incident still needs it."""
    key = fingerprint(incident.service, incident.rule, incident.template)
    with DbSession(engine) as db:
        others = db.exec(
            select(Incident).where(
                Incident.status == "open",
                Incident.service == incident.service,
                Incident.template == incident.template,
                Incident.id != incident.id,
            )
        ).first()
        if others:
            return None
        group = db.exec(select(ErrorGroup).where(ErrorGroup.fingerprint == key)).first()
        if not group or group.status != "open":
            return None
        group.status = status
        group.resolved_at = utcnow()
        group.resolved_by = resolved_by
        db.add(group)
        db.commit()
        db.refresh(group)
        return group


def backfill_groups() -> int:
    """Create groups for incidents that predate group tracking."""
    created = 0
    with DbSession(engine) as db:
        for incident in db.exec(select(Incident).where(Incident.status == "open")).all():
            key = fingerprint(incident.service, incident.rule, incident.template)
            if db.exec(select(ErrorGroup).where(ErrorGroup.fingerprint == key)).first():
                continue
            db.add(
                ErrorGroup(
                    id=new_id("grp"),
                    fingerprint=key,
                    service=incident.service,
                    rule=incident.rule,
                    template=incident.template,
                    sample=incident.sample,
                    count=incident.count,
                    status="open",
                    first_seen=incident.first_seen,
                    last_seen=incident.last_seen,
                )
            )
            created += 1
        db.commit()
    return created
