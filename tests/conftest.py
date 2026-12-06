"""Shared test fixtures.

Tests never touch the real database: ``DATABASE_URL`` is pointed at a
temporary file before any app module is imported, and every test gets a
fresh schema through ``Base.metadata.create_all`` on its own engine.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_TEST_DIR = tempfile.mkdtemp(prefix="notebooklm-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DIR}/app.db"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture()
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture()
def test_engine(db_path):
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(test_engine):
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    session = TestingSession()
    yield session
    session.close()


@pytest.fixture()
def uploads_dir(tmp_path, monkeypatch):
    """Isolate file uploads: services store files under this temp dir."""
    target = tmp_path / "uploads"
    target.mkdir()
    monkeypatch.setattr(
        "app.services.source_service.default_uploads_dir", lambda: target
    )
    monkeypatch.setattr(
        "app.services.notebook_service.default_uploads_dir", lambda: target
    )
    return target


@pytest.fixture()
def client(db_session, uploads_dir):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
