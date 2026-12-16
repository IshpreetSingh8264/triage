import os

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from .config import DB_PATH, DATA_DIR
from . import models  # noqa: F401  (register tables)

os.makedirs(DATA_DIR, exist_ok=True)
engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False, "timeout": 30},
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


def init_db():
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:
        # Additive migration for databases created before resolved_at existed.
        columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(incident)")]
        if "resolved_at" not in columns:
            conn.exec_driver_sql("ALTER TABLE incident ADD COLUMN resolved_at DATETIME")
        # Repair any duplicate active sessions before enforcing one per incident.
        conn.exec_driver_sql(
            "UPDATE chatsession SET status = 'archived' "
            "WHERE incident_id IS NOT NULL AND status = 'active' AND id NOT IN ("
            "  SELECT MAX(id) FROM chatsession "
            "  WHERE incident_id IS NOT NULL AND status = 'active' GROUP BY incident_id)"
        )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_chatsession_active_incident "
            "ON chatsession(incident_id) WHERE status = 'active' AND incident_id IS NOT NULL"
        )


def get_session():
    with Session(engine) as session:
        yield session
