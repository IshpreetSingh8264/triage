import asyncio
import time
import traceback

from sqlmodel import Session as DbSession, select

from .config import LOG_DIR
from .db import engine
from .faults import read_faults
from .groups import fingerprint
from .models import ErrorGroup, Incident, utcnow
from .rca.logs_reader import read_entries
from .rca.topology import load_topology
from .rca.traces import parse_ts
from .ws import hub

# Seconds of silence after the last error (and after the fault clears) before an
# incident is marked recovered.
RECOVERY_QUIET_SECONDS = 20
RECENT_ERROR_SECONDS = 30
SNAPSHOT_SECONDS = 120


def _dependency_closure(topology: dict, service: str) -> set[str]:
    seen = {service}
    queue = [service]
    while queue:
        node = queue.pop()
        for dep in topology["nodes"].get(node, {}).get("depends_on", []):
            if dep not in seen:
                seen.add(dep)
                queue.append(dep)
    return seen


def _affected_by_faults(service: str, faults: dict, topology: dict) -> bool:
    return bool(_dependency_closure(topology, service) & set(faults))


def _recent_errors(entries: list[dict], now: float):
    recent: dict[str, int] = {}
    last: dict[str, float] = {}
    for entry in entries:
        if entry.get("level") != "ERROR":
            continue
        service = entry.get("service")
        ts = parse_ts(entry.get("ts"))
        last[service] = max(last.get(service, 0), ts)
        if now - ts <= RECENT_ERROR_SECONDS:
            recent[service] = recent.get(service, 0) + 1
    return recent, last


async def auto_recover():
    while True:
        await asyncio.sleep(5)
        try:
            await _recover_once()
        except Exception:
            traceback.print_exc()


async def _recover_once():
    now = time.time()
    entries = await asyncio.to_thread(read_entries, LOG_DIR, now - SNAPSHOT_SECONDS)
    recent, last_error = _recent_errors(entries, now)
    topology = load_topology()

    with DbSession(engine) as db:
        candidates = db.exec(
            select(Incident).where(Incident.status == "open")
        ).all()

    if not candidates:
        return

    payloads = []
    with DbSession(engine) as db:
        marked = []
        faults = read_faults()
        for incident in candidates:
            fresh = db.get(Incident, incident.id)
            if fresh is None or fresh.status != "open":
                continue
            if _affected_by_faults(fresh.service, faults, topology):
                continue
            if recent.get(fresh.service, 0) > 0:
                continue
            quiet_for = now - max(fresh.last_seen, last_error.get(fresh.service, 0))
            if quiet_for < RECOVERY_QUIET_SECONDS:
                continue
            fresh.status = "recovered"
            fresh.resolved_at = utcnow()
            db.add(fresh)
            marked.append(fresh)

        if not marked:
            return

        db.flush()

        # Re-check immediately before committing, inside the write transaction:
        # a fault injected or an error written since the snapshot must keep the
        # incident open. Dependency faults count too (payments breaking makes
        # the web incident unrecoverable).
        final_now = time.time()
        final_entries = await asyncio.to_thread(
            read_entries, LOG_DIR, final_now - RECENT_ERROR_SECONDS
        )
        final_recent, _ = _recent_errors(final_entries, final_now)
        final_faults = read_faults()

        still_recovered = []
        for incident in marked:
            if _affected_by_faults(incident.service, final_faults, topology):
                incident.status = "open"
                db.add(incident)
            elif final_recent.get(incident.service, 0) > 0:
                incident.status = "open"
                db.add(incident)
            else:
                still_recovered.append(incident)
                others = db.exec(
                    select(Incident).where(
                        Incident.status == "open",
                        Incident.service == incident.service,
                        Incident.template == incident.template,
                        Incident.id != incident.id,
                    )
                ).first()
                group = db.exec(
                    select(ErrorGroup).where(
                        ErrorGroup.fingerprint
                        == fingerprint(incident.service, incident.rule, incident.template)
                    )
                ).first()
                if group and group.status == "open" and not others:
                    group.status = "recovered"
                    group.resolved_at = utcnow()
                    group.resolved_by = "auto"
                    db.add(group)
        db.commit()

        # Build payloads while the session is still open: after commit the
        # instances are expired and model_dump() would be empty or raise.
        for incident in still_recovered:
            db.refresh(incident)
            payloads.append(incident.model_dump(mode="json"))

    for payload in payloads:
        await hub.broadcast(
            {
                "type": "incident",
                "incident": payload,
                "created": False,
                "recovered": True,
            }
        )
