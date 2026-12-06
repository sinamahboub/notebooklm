"""Migration tests: upgrade to head, downgrade to base, upgrade again.

Runs against a throwaway SQLite file in tmp_path — never the real
database — exactly like the skill requires: test on a copy first.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

REPO_ROOT = Path(__file__).resolve().parents[1]


def _alembic_config(db_path: Path) -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return config


def _tables(db_path: Path) -> set[str]:
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_migration_upgrade_creates_all_tables(tmp_path, monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    db_path = tmp_path / "mig.db"
    command.upgrade(_alembic_config(db_path), "head")
    assert _tables(db_path) == {
        "notebooks",
        "sources",
        "notes",
        "chat_messages",
        "shares",
        "studio_outputs",
        "alembic_version",
    }


def test_migration_downgrade_then_upgrade_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    db_path = tmp_path / "mig.db"
    config = _alembic_config(db_path)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    assert _tables(db_path) == {"alembic_version"}
    command.upgrade(config, "head")
    assert "notebooks" in _tables(db_path)
