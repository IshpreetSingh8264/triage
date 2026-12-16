import unittest

from sqlmodel import Session as DbSession, select

from app.db import engine
from app.groups import resolve_groups_for_service, upsert_group
from app.models import ErrorGroup


class GroupTest(unittest.TestCase):
    def test_same_error_upserts_one_group_and_reopens(self):
        with DbSession(engine) as db:
            for row in db.exec(select(ErrorGroup)).all():
                db.delete(row)
            db.commit()
            upsert_group(
                db,
                service="payments",
                rule="error-level",
                template="db timeout",
                count=3,
                first_seen=100,
                last_seen=110,
            )
            db.commit()
            upsert_group(
                db,
                service="payments",
                rule="error-level",
                template="db timeout",
                count=2,
                first_seen=90,
                last_seen=120,
            )
            db.commit()
            group = db.exec(select(ErrorGroup)).one()
            self.assertEqual(group.count, 5)
            self.assertEqual(group.first_seen, 90)
            self.assertEqual(group.last_seen, 120)
            self.assertEqual(group.status, "open")

        self.assertEqual(
            resolve_groups_for_service("payments", status="resolved", resolved_by="fix"),
            1,
        )
        with DbSession(engine) as db:
            upsert_group(
                db,
                service="payments",
                rule="error-level",
                template="db timeout",
                count=1,
                first_seen=130,
                last_seen=130,
            )
            db.commit()
            group = db.exec(select(ErrorGroup)).one()
            self.assertEqual(group.status, "open")
            self.assertIsNone(group.resolved_at)


if __name__ == "__main__":
    unittest.main()
