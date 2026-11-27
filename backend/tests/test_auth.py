from app.services import google_auth
from tests.conftest import register


def test_auth_config(client):
    r = client.get("/api/auth/config")
    assert r.status_code == 200
    assert r.json() == {"google_client_id": "test-client-id.apps.googleusercontent.com"}


def test_register_login_logout_me(client):
    assert client.get("/api/me").status_code == 401
    me = register(client)
    assert me["email"] == "dmytro@example.com" and me["has_api_key"] is False
    assert me["onboarding"] == {"has_api_key": False, "has_profile": False, "has_goal": False, "onboarded": False}
    assert "calorize_session" in client.cookies
    assert client.get("/api/me").json()["name"] == "Дмитро Тестовий"

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401

    assert client.post("/api/auth/login", json={"email": "dmytro@example.com", "password": "wrong-pass"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "DMYTRO@example.com", "password": "password123"})
    assert r.status_code == 200 and r.json()["id"] == me["id"]
    assert client.get("/api/me").status_code == 200


def test_register_validation(client):
    register(client)
    assert client.post("/api/auth/register", json={"name": "x", "email": "dmytro@example.com", "password": "password123"}).status_code == 409
    assert client.post("/api/auth/register", json={"name": "x", "email": "not-an-email", "password": "password123"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "x", "email": "a@b.co", "password": "short"}).status_code == 422


def test_google_login(client, monkeypatch):
    calls = []

    def fake(credential):
        calls.append(credential)
        return {"sub": "g-123", "email": "Google.User@gmail.com", "name": "Google User", "email_verified": True}

    monkeypatch.setattr(google_auth, "verify_google_credential", fake)
    r = client.post("/api/auth/google", json={"credential": "fake-id-token-value"})
    assert r.status_code == 200 and r.json()["email"] == "google.user@gmail.com"
    assert calls == ["fake-id-token-value"]
    assert client.get("/api/me").status_code == 200

    # second login links to the same account
    client.post("/api/auth/logout")
    r2 = client.post("/api/auth/google", json={"credential": "fake-id-token-value"})
    assert r2.json()["id"] == r.json()["id"]


def test_google_links_existing_email_and_rejects_bad_token(client, monkeypatch):
    me = register(client, email="link@example.com")
    client.post("/api/auth/logout")
    monkeypatch.setattr(
        google_auth, "verify_google_credential",
        lambda c: {"sub": "g-9", "email": "link@example.com", "name": "L", "email_verified": True},
    )
    assert client.post("/api/auth/google", json={"credential": "x" * 20}).json()["id"] == me["id"]

    def boom(c):
        raise ValueError("bad token")

    monkeypatch.setattr(google_auth, "verify_google_credential", boom)
    client.post("/api/auth/logout")
    assert client.post("/api/auth/google", json={"credential": "y" * 20}).status_code == 401


def test_api_key_validation_and_encryption(client, user, monkeypatch):
    from app.ai import client as ai_client
    from app.db import SessionLocal
    from app.models import User

    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: k.startswith("fake-valid"))
    r = client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-invalid-placeholder"})
    assert r.status_code == 400 and r.json()["detail"] == "invalid_api_key"
    r = client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-valid-placeholder-1234"})
    assert r.status_code == 200 and r.json()["has_api_key"] and r.json()["api_key_hint"].endswith("1234")
    assert r.json()["ai_provider"] == "anthropic" and r.json()["ai_model"] is None  # model is never preselected
    assert r.json()["onboarding"]["has_api_key"] is False  # key alone is not enough: a model must be chosen
    with SessionLocal() as db:
        u = db.get(User, user["id"])
        assert u.anthropic_key_enc and "fake-valid" not in u.anthropic_key_enc  # encrypted at rest
    assert client.delete("/api/me/api-key", params={"provider": "anthropic"}).json()["has_api_key"] is False


def test_patch_and_delete_me(client, user):
    r = client.patch("/api/me", json={"name": "Нове Імʼя", "locale": "en", "timezone": "Europe/Warsaw"})
    assert r.json()["locale"] == "en" and r.json()["timezone"] == "Europe/Warsaw"
    assert client.patch("/api/me", json={"timezone": "Mars/Base"}).status_code == 422
    assert client.delete("/api/me").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_users_are_isolated(client):
    register(client, email="a@example.com")
    entry = client.post(
        "/api/food-entries", json={"date": "2026-11-26", "meal": 1, "grams": 100, "product": "Яблуко", "calories": 50}
    ).json()
    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    assert client.delete(f"/api/food-entries/{entry['id']}").status_code == 404
    assert client.patch(f"/api/food-entries/{entry['id']}", json={"grams": 5}).status_code == 404
    assert client.get("/api/diary/2026-11-26").json()["totals"]["calories"] == 0
