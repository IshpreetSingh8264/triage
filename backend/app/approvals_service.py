import asyncio

from sqlalchemy import update
from sqlmodel import Session as DbSession, select

from .db import engine
from .executor import classify, simulate
from .groups import resolve_groups_for_service
from .models import Approval, AuditEvent, ChatSession, PermissionRule, new_id, utcnow
from .store import add_message, message_dict
from .ws import hub

EXECUTOR_PAUSED = {"value": False}
_LOCKS: dict[str, asyncio.Lock] = {}


def _lock_for(approval_id: str) -> asyncio.Lock:
    existing = _LOCKS.get(approval_id)
    if existing is not None:
        return existing
    # Prune locks that no request holds or waits on before adding a new one.
    for key in [
        key
        for key, lock in _LOCKS.items()
        if not lock.locked() and not getattr(lock, "_waiters", None)
    ]:
        _LOCKS.pop(key, None)
    lock = asyncio.Lock()
    _LOCKS[approval_id] = lock
    return lock


def find_matching_rule(db, command: str, session_id: str):
    """A standing allow-always or session-scoped rule for this exact command."""
    for rule in db.exec(select(PermissionRule)).all():
        if rule.pattern != command:
            continue
        if rule.scope == "always":
            return rule
        if rule.scope == "session" and rule.session_id == session_id:
            return rule
    return None


async def create_approval(session_id: str, fix: dict) -> Approval | None:
    with DbSession(engine) as db:
        chat = db.get(ChatSession, session_id)
        if not chat:
            return None
        command = (fix.get("command") or "").strip()
        if not command:
            return None
        classification = classify(command)
        approval = Approval(
            id=new_id("apr"),
            session_id=session_id,
            title=fix.get("title") or command,
            command=command,
            risk=classification["risk"],
            target_service=fix.get("target_service") or "",
            rationale=fix.get("why") or "",
            expected_effect=fix.get("expected_effect") or "",
            rollback=fix.get("rollback") or "",
            requires_sudo=classification["requires_sudo"],
        )
        db.add(approval)
        db.commit()
        db.refresh(approval)

        message = add_message(
            session_id,
            "assistant",
            "approval",
            f"Fix proposed: {approval.title}",
            {**approval.model_dump(mode="json"), "classification": classification},
        )

        rule = find_matching_rule(db, command, session_id)

    await hub.broadcast(
        {
            "type": "approval",
            "approval": approval.model_dump(mode="json"),
            "classification": classification,
            "matched_rule": rule.model_dump(mode="json") if rule else None,
        }
    )
    await hub.broadcast(
        {
            "type": "message",
            "session_id": session_id,
            "message": message_dict(message),
        }
    )

    # Honor standing rules: a previously granted "allow always/session" is an
    # approval. Destructive commands still need a human click every time.
    if rule and classification["risk"] != "critical":
        await decide_approval(
            approval.id, "allow_once", scope_override=rule.scope, auto=True
        )
        with DbSession(engine) as db:
            approval = db.get(Approval, approval.id)

    return approval


async def decide_approval(
    approval_id: str,
    decision: str,
    password: str | None = None,
    confirm: bool = False,
    reason: str = "",
    scope_override: str | None = None,
    auto: bool = False,
) -> tuple[int, dict]:
    """Check -> simulate -> commit under a per-approval lock.

    The approval row is also claimed with an atomic UPDATE ... WHERE
    status='pending', so a second decision cannot execute the same fix twice,
    override a deny, or slip past the pause switch.
    """
    if decision not in ("allow_once", "allow_always", "allow_session", "deny"):
        return 400, {"error": "invalid decision"}

    async with _lock_for(approval_id):
        with DbSession(engine) as db:
            db.expire_all()
            approval = db.get(Approval, approval_id)
            if not approval:
                return 404, {"error": "approval not found"}
            if approval.status != "pending":
                return 409, {"error": f"approval already {approval.status}"}

            classification = classify(approval.command)

            if decision != "deny":
                if not classification["allowlisted"] and not confirm:
                    return 200, {
                        "status": "confirmation_required",
                        "risk": classification["risk"],
                        "allowlisted": False,
                        "reasons": classification["dangerous_reasons"],
                        "message": "This command is not in the allowlist. Confirm it explicitly before it can run.",
                    }
                if classification["dangerous"] and not confirm:
                    return 200, {
                        "status": "confirmation_required",
                        "risk": "critical",
                        "allowlisted": classification["allowlisted"],
                        "reasons": classification["dangerous_reasons"],
                        "message": "This command matches a destructive pattern. Confirm explicitly.",
                    }
                if approval.requires_sudo and not password:
                    return 200, {
                        "status": "password_required",
                        "prompt": "[sudo] password for engineer:",
                        "approval_id": approval.id,
                    }

            claimed = db.execute(
                update(Approval)
                .where(Approval.id == approval_id, Approval.status == "pending")
                .values(status="executing")
            )
            if claimed.rowcount != 1:
                db.rollback()
                return 409, {"error": "approval was claimed by another decision"}
            db.commit()

            # Re-check the pause switch after the claim: it can flip between
            # the request check and the execution.
            if EXECUTOR_PAUSED["value"] and decision != "deny":
                approval.status = "pending"
                db.add(approval)
                db.commit()
                return 423, {"error": "executor is paused"}

            try:
                if decision == "deny":
                    approval.status = "denied"
                    approval.scope = "deny"
                    approval.result = f"denied: {reason}" if reason else "denied"
                    approval.decided_at = utcnow()
                    db.add(approval)
                    db.add(
                        AuditEvent(
                            id=new_id("aud"),
                            session_id=approval.session_id,
                            approval_id=approval.id,
                            action="deny",
                            command=approval.command,
                            decision="denied",
                            result=reason,
                        )
                    )
                    db.commit()
                    outcome = {"status": "denied"}
                else:
                    scope = scope_override or {
                        "allow_once": "once",
                        "allow_always": "always",
                        "allow_session": "session",
                    }[decision]
                    if decision in ("allow_always", "allow_session") and not auto:
                        db.add(
                            PermissionRule(
                                id=new_id("rule"),
                                pattern=approval.command,
                                scope=scope,
                                session_id=approval.session_id if scope == "session" else None,
                            )
                        )
                    result = simulate(
                        approval.command,
                        password=password,
                        target_service=approval.target_service,
                    )
                    approval.status = "executed"
                    approval.scope = scope
                    approval.result = result.get("stdout", "")
                    approval.decided_at = utcnow()
                    approval.executed_at = utcnow()
                    db.add(approval)
                    db.add(
                        AuditEvent(
                            id=new_id("aud"),
                            session_id=approval.session_id,
                            approval_id=approval.id,
                            action="execute",
                            command=approval.command,
                            decision="allowed",
                            scope=scope,
                            result=result.get("effect", ""),
                        )
                    )
                    db.commit()
                    if result.get("cleared_service"):
                        resolve_groups_for_service(
                            result["cleared_service"],
                            status="resolved",
                            resolved_by="fix",
                            session_id=approval.session_id,
                        )
                    outcome = {**result}
            except Exception:
                approval.status = "pending"
                db.add(approval)
                db.commit()
                raise

            db.refresh(approval)
            approval_payload = approval.model_dump(mode="json")
            approval_session = approval.session_id

        if outcome.get("status") == "executed":
            outcome["approval"] = approval_payload
            message = add_message(
                approval_session,
                "assistant",
                "execution",
                outcome.get("stdout", ""),
                {
                    **approval_payload,
                    "execution": outcome,
                },
            )
            await hub.broadcast(
                {
                    "type": "message",
                    "session_id": approval_session,
                    "message": message_dict(message),
                }
            )
        await hub.broadcast(
            {"type": "approval_decision", "approval": approval_payload}
        )
        return 200, outcome
