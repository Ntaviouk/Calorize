import os
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

_ENV = dotenv_values(Path(__file__).resolve().parents[1] / ".env")


def _cfg(name: str) -> str:
    return os.environ.get(name) or _ENV.get(name) or ""


# libpq must be on PATH before psycopg is imported (Windows dev machines only)
_libpq = _cfg("LIBPQ_DIR")
if sys.platform == "win32" and _libpq and os.path.isdir(_libpq):
    os.environ["PATH"] = _libpq + os.pathsep + os.environ.get("PATH", "")
    try:
        os.add_dll_directory(_libpq)
    except (OSError, AttributeError):
        pass

_test_url = _cfg("TEST_DATABASE_URL")
if not _test_url.startswith("postgresql"):
    raise RuntimeError("TEST_DATABASE_URL (a PostgreSQL URL for a dedicated test database) is required to run tests")
_app_url = _ENV.get("DATABASE_URL") or ""
if _app_url and _app_url == _test_url:
    raise RuntimeError("TEST_DATABASE_URL must differ from DATABASE_URL: tests wipe every table")

_tmp = Path(tempfile.mkdtemp(prefix="calorize-test-"))
os.environ["DATABASE_URL"] = _test_url
os.environ["DATA_DIR"] = (_tmp / "data").as_posix()
os.environ["SECRET_KEY"] = "test-secret-key-0123456789-abcdefghijklmnop"
os.environ["DISABLE_SCHEDULER"] = "true"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id.apps.googleusercontent.com"
os.environ["FRONTEND_DIST"] = (_tmp / "no-dist").as_posix()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    """Build the schema once per session by running the real Alembic migrations on the test database."""
    from alembic import command
    from alembic.config import Config

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    Base.metadata.drop_all(engine)
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def client():
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    with TestClient(app) as c:  # lifespan seeds the catalog
        yield c

def register(client, email="dmytro@example.com", name="Дмитро Тестовий", password="password123"):
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def setup_profile(client, weight=94.0, goal="lose", pace="confident"):
    """Male, 187 cm, exactly 21 years old (birthday 21 years and 10 days ago)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    t = datetime.now(ZoneInfo("Europe/Kyiv")).date()  # user's local day, not the runner's
    birthday = (t.replace(year=t.year - 21, day=min(t.day, 28)) - timedelta(days=10)).isoformat()
    r = client.put(
        "/api/profile",
        json={
            "sex": "male", "growth_cm": 187, "birthday_date": birthday, "activity_coefficient": 1.375,
            "goal": goal, "pace": pace, "target_kg": 85, "current_weight_kg": weight,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def user(client):
    return register(client)

