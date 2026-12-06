"""Database engine and session handling (SQLAlchemy 2.0, sync style).

The project is a local single-user app on SQLite, so the sync API is the
right fit — no async machinery for a database that only one process
touches. SQLAlchemy stays the access layer, so switching the URL to
another database later needs no model changes.

Foreign keys are enforced for SQLite via a connect-time PRAGMA, so
``ondelete="CASCADE"`` on the models is real and not just documentation.
"""

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@event.listens_for(Engine, "connect")
def _enforce_sqlite_foreign_keys(dbapi_connection, connection_record):
    # Only SQLite connections have this cursor behaviour; the check keeps
    # the listener harmless for any other backend.
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def build_engine(database_url: str | None = None):
    url = database_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
