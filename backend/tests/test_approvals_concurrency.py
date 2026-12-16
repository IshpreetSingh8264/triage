import asyncio
import atexit
import os
import shutil
import tempfile
import unittest

# Point the app at a throwaway data dir BEFORE importing any app module. This
# module is imported first by unittest discovery, so every later test module
# shares the same temporary database.
_TMP = tempfile.mkdtemp(prefix="triage-tests-")
os.environ["DATA_DIR"] = os.path.join(_TMP, "data")
os.environ["LOG_DIR"] = os.path.join(_TMP, "logs")
os.environ["CONTROL_DIR"] = os.path.join(_TMP, "control")
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["LLM_MODEL"] = ""
for _key in ("DATA_DIR", "LOG_DIR", "CONTROL_DIR"):
    os.makedirs(os.environ[_key], exist_ok=True)
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)

import httpx  # noqa: E402
from sqlmodel import Session as DbSession, select  # noqa: E402

from app.db import engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ChatSession, Incident, new_id  # noqa: E402

init_db()


def asgi_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    )


class ApprovalFlowTest(unittest.IsolatedAsyncioTestCase):
    async def _new_session(self) -> str:
        with DbSession(engine) as db:
            chat = ChatSession(id=new_id("ses"), title="in-process test")
            db.add(chat)
            db.commit()
            return chat.id

    async def _propose(self, client, session_id: str, command: str) -> dict:
        response = await client.post(
            f"/api/sessions/{session_id}/fixes",
            json={
                "fix": {
                    "title": "test fix",
                    "command": command,
                    "target_service": command.split()[-1],
                }
            },
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def _executions(self, client, session_id: str, approval_id: str) -> list:
        detail = (await client.get(f"/api/sessions/{session_id}")).json()
        return [
            message
            for message in detail["messages"]
            if message["kind"] == "execution" and message["data"].get("id") == approval_id
        ]

    async def test_two_parallel_decisions_execute_once(self):
        session_id = await self._new_session()
        async with asgi_client() as client:
            approval = await self._propose(client, session_id, "docker compose restart payments")

            async def decide():
                return (
                    await client.post(
                        f"/api/approvals/{approval['id']}/decision",
                        json={"decision": "allow_once"},
                    )
                ).status_code

            codes = await asyncio.gather(decide(), decide())
            self.assertEqual(sorted(codes), [200, 409])
            self.assertEqual(len(await self._executions(client, session_id, approval["id"])), 1)
            await client.delete(f"/api/sessions/{session_id}")

    async def test_deny_and_allow_cannot_both_win(self):
        session_id = await self._new_session()
        async with asgi_client() as client:
            approval = await self._propose(client, session_id, "docker compose restart orders")

            async def allow():
                return "allow", (
                    await client.post(
                        f"/api/approvals/{approval['id']}/decision",
                        json={"decision": "allow_once"},
                    )
                ).status_code

            async def deny():
                return "deny", (
                    await client.post(
                        f"/api/approvals/{approval['id']}/decision",
                        json={"decision": "deny", "reason": "audit test"},
                    )
                ).status_code

            results = await asyncio.gather(allow(), deny())
            winners = [name for name, code in results if code == 200]
            self.assertEqual(len(winners), 1)

            row = next(
                item
                for item in (await client.get("/api/approvals")).json()
                if item["id"] == approval["id"]
            )
            executions = await self._executions(client, session_id, approval["id"])
            if row["status"] == "denied":
                self.assertEqual(executions, [])
                self.assertEqual(row["result"], "denied: audit test")
            else:
                self.assertEqual(row["status"], "executed")
                self.assertEqual(len(executions), 1)
            await client.delete(f"/api/sessions/{session_id}")

    async def test_standing_rule_skips_the_next_prompt(self):
        session_id = await self._new_session()
        command = "docker compose restart inventory"
        async with asgi_client() as client:
            first = await self._propose(client, session_id, command)
            decision = await client.post(
                f"/api/approvals/{first['id']}/decision",
                json={"decision": "allow_always"},
            )
            self.assertEqual(decision.status_code, 200)

            second = await self._propose(client, session_id, command)
            self.assertEqual(second["status"], "executed")

            for rule in (await client.get("/api/permissions")).json():
                if rule["pattern"] == command:
                    await client.delete(f"/api/permissions/{rule['id']}")
            await client.delete(f"/api/sessions/{session_id}")

    async def test_parallel_open_session_returns_one_session(self):
        with DbSession(engine) as db:
            incident = Incident(
                id=new_id("inc"),
                service="web",
                rule="test",
                severity="high",
                title="double click race",
                template="double-click-race",
                sample="sample",
                first_seen=0,
                last_seen=0,
            )
            db.add(incident)
            db.commit()
            incident_id = incident.id

        async with asgi_client() as client:
            responses = await asyncio.gather(
                *[
                    client.post(f"/api/incidents/{incident_id}/session")
                    for _ in range(5)
                ]
            )
            ids = {response.json()["id"] for response in responses}
            self.assertEqual(len(ids), 1)

            with DbSession(engine) as db:
                active = db.exec(
                    select(ChatSession).where(
                        ChatSession.incident_id == incident_id,
                        ChatSession.status == "active",
                    )
                ).all()
                self.assertEqual(len(active), 1)

            for session_id in ids:
                await client.delete(f"/api/sessions/{session_id}")
        with DbSession(engine) as db:
            row = db.get(Incident, incident_id)
            if row:
                db.delete(row)
                db.commit()

    async def test_executed_approval_card_is_reconciled_on_reload(self):
        session_id = await self._new_session()
        async with asgi_client() as client:
            approval = await self._propose(client, session_id, "docker compose restart web")
            await client.post(
                f"/api/approvals/{approval['id']}/decision",
                json={"decision": "allow_once"},
            )
            detail = (await client.get(f"/api/sessions/{session_id}")).json()
            card = next(
                message
                for message in detail["messages"]
                if message["kind"] == "approval"
                and message["data"].get("id") == approval["id"]
            )
            self.assertEqual(card["data"]["status"], "executed")
            await client.delete(f"/api/sessions/{session_id}")

    async def test_investigation_is_queued_while_one_runs(self):
        from unittest.mock import patch

        session_id = await self._new_session()
        calls = []

        async def fake_investigation(sid, max_steps=None):
            calls.append(sid)
            await asyncio.sleep(0.15)

        async with asgi_client() as client:
            with patch("app.api_sessions.run_investigation", fake_investigation):
                first = await client.post(f"/api/sessions/{session_id}/investigate", json={})
                second = await client.post(f"/api/sessions/{session_id}/investigate", json={})
                self.assertEqual(first.json()["status"], "started")
                self.assertEqual(second.json()["status"], "queued")
                await asyncio.sleep(0.6)
                self.assertEqual(len(calls), 2)
            await client.delete(f"/api/sessions/{session_id}")


if __name__ == "__main__":
    unittest.main()
