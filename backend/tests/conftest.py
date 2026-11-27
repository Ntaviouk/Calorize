import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="calorize-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["DATA_DIR"] = (_tmp / "data").as_posix()
os.environ["SECRET_KEY"] = "test-secret-key-0123456789-abcdefghijklmnop"
os.environ["DISABLE_SCHEDULER"] = "true"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id.apps.googleusercontent.com"
os.environ["FRONTEND_DIST"] = (_tmp / "no-dist").as_posix()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:  # lifespan seeds the catalog
        yield c


def register(client, email="dmytro@example.com", name="Дмитро Тестовий", password="password123"):
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def setup_profile(client, weight=94.0, goal="lose", pace="confident"):
    """Male, 187 cm, exactly 21 years old (birthday 21 years and 10 days ago)."""
    from datetime import date, timedelta

    t = date.today()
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

