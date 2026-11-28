"""Alembic: a single linear history that builds the exact schema the models expect (CI also runs `alembic check`)."""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.db import Base, engine

pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def cfg():
    return Config(str(ROOT / "alembic.ini"))


def _tables():
    with engine.connect() as conn:
        return set(inspect(conn).get_table_names())


def test_history_is_linear_with_a_single_head(cfg):
    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1
    revisions = list(script.walk_revisions())
    assert len(revisions) >= 2 and all(len(r.down_revision or ()) <= 1 or isinstance(r.down_revision, str) for r in revisions)
    assert [r.revision for r in revisions][-1].startswith("0001")  # the base is the initial schema


def test_models_and_migrations_agree(client, cfg):
    """`alembic check` must report no pending upgrade operations."""
    engine.dispose()
    command.check(cfg)


def test_upgrade_from_an_empty_database_builds_every_table_and_downgrade_removes_them(client, cfg):
    engine.dispose()
    try:
        command.downgrade(cfg, "base")
        assert _tables() <= {"alembic_version"}
        command.upgrade(cfg, "head")
        assert {t.name for t in Base.metadata.sorted_tables} <= _tables()
        command.upgrade(cfg, "head")  # idempotent
        command.check(cfg)
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == ScriptDirectory.from_config(cfg).get_current_head()
            assert conn.scalar(text("SELECT count(*) FROM pg_extension WHERE extname = 'pg_trgm'")) == 1
            idx = conn.scalar(text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_products_search_text_trgm'"))
            assert idx and "gin" in idx.lower() and "gin_trgm_ops" in idx
    finally:
        engine.dispose()
        command.upgrade(cfg, "head")  # never leave the shared test database half-migrated


def test_key_constraints_exist(client):
    with engine.connect() as conn:
        insp = inspect(conn)
        assert any(u["column_names"] == ["email"] for u in insp.get_unique_constraints("users")) or any(
            i["column_names"] == ["email"] and i["unique"] for i in insp.get_indexes("users"))
        assert any(set(u["column_names"]) == {"user_id", "date"} for u in insp.get_unique_constraints("weight_logs"))
        cascades = {fk["referred_table"]: fk["options"].get("ondelete") for fk in insp.get_foreign_keys("food_intake")}
        assert cascades["users"] == "CASCADE"  # deleting a user wipes their rows
        for table in ("water_logs", "activity_logs", "peptide_logs", "memory_facts", "chat_messages", "profiles",
                      "weight_logs", "body_measurements", "push_subscriptions", "notification_preferences"):
            assert {fk["options"].get("ondelete") for fk in insp.get_foreign_keys(table) if fk["referred_table"] == "users"} == {"CASCADE"}, table
