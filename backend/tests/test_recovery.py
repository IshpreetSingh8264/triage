import time
import unittest

from sqlmodel import Session as DbSession, select

from app import recovery
from app.db import engine
from app.models import Incident, new_id
from app.ws import hub


class RecoveryTest(unittest.IsolatedAsyncioTestCase):
    def _clean(self):
        with DbSession(engine) as db:
            for row in db.exec(select(Incident).where(Incident.status == "open")).all():
                row.status = "resolved"
                db.add(row)
            db.commit()

    def _incident(self, service="payments") -> str:
        with DbSession(engine) as db:
            incident = Incident(
                id=new_id("inc"),
                service=service,
                rule="test",
                severity="high",
                title="recovery test",
                template="recovery-test",
                sample="sample",
                first_seen=time.time() - 700,
                last_seen=time.time() - 600,
                status="open",
            )
            db.add(incident)
            db.commit()
            return incident.id

    async def test_recovered_event_has_a_complete_payload(self):
        self._clean()
        incident_id = self._incident()

        events = []
        original = hub.broadcast

        async def capture(event):
            events.append(event)

        hub.broadcast = capture
        try:
            await recovery._recover_once()
        finally:
            hub.broadcast = original

        mine = [
            event
            for event in events
            if (event.get("incident") or {}).get("id") == incident_id
        ]
        self.assertEqual(len(mine), 1)
        payload = mine[0]["incident"]
        self.assertEqual(payload["status"], "recovered")
        self.assertEqual(payload["service"], "payments")
        self.assertTrue(payload["title"])
        self.assertIn("created_at", payload)

    async def test_fault_injected_before_commit_keeps_incident_open(self):
        self._clean()
        incident_id = self._incident()

        calls = {"n": 0}
        original = recovery.read_faults

        def fake_read_faults():
            calls["n"] += 1
            # first snapshot: clean; re-check right before commit: a fault appeared
            return {} if calls["n"] == 1 else {"payments": {"mode": "db_latency"}}

        recovery.read_faults = fake_read_faults
        try:
            await recovery._recover_once()
        finally:
            recovery.read_faults = original

        with DbSession(engine) as db:
            self.assertEqual(db.get(Incident, incident_id).status, "open")
            row = db.get(Incident, incident_id)
            db.delete(row)
            db.commit()


if __name__ == "__main__":
    unittest.main()
