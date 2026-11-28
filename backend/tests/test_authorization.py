"""Authorization and tenant isolation: user B can never read, change or even detect user A's data."""
import re

import pytest

from app.main import app
from tests.conftest import register
from tests.factories import TODAY, make_entry, make_product, populate

PUBLIC = {
    ("GET", "/api/auth/config"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/google"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/health"),
}


def _protected_routes():
    """(METHOD, path) of every /api operation that is not public, read from the OpenAPI document."""
    out = []
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if path.startswith("/api") and (method.upper(), path) not in PUBLIC:
                out.append((method.upper(), path))
    return sorted(out)


def _fill(path: str) -> str:
    path = path.replace("{day}", TODAY)
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.mark.parametrize(("method", "path"), _protected_routes(), ids=lambda v: v)
def test_every_protected_endpoint_returns_401_without_a_session(client, method, path):
    r = client.request(method, _fill(path))
    assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
    assert r.json() == {"detail": "not_authenticated"}


def test_the_route_table_is_not_empty():
    assert len(_protected_routes()) >= 45  # guards the parametrization above against silently collecting nothing


@pytest.fixture()
def two(client, make_client):
    """(A, B, ids): A has one of everything, B is a fresh account in a separate cookie jar."""
    register(client, email="alice@example.com", name="Alice")
    ids = populate(client)
    b = make_client()
    register(b, email="bob@example.com", name="Bob")
    return client, b, ids


FOREIGN_ID_REQUESTS = [
    ("PATCH", "/api/food-entries/{entry}", {"grams": 5}),
    ("DELETE", "/api/food-entries/{entry}", None),
    ("DELETE", "/api/water/{water}", None),
    ("DELETE", "/api/measurements/{measurement}", None),
    ("DELETE", "/api/activities/{activity}", None),
    ("PATCH", "/api/products/{product}", {"title": "hacked"}),
    ("DELETE", "/api/products/{product}", None),
    ("DELETE", "/api/peptides/{peptide}", None),
    ("DELETE", "/api/memory/{memory}", None),
]


@pytest.mark.parametrize(("method", "template", "body"), FOREIGN_ID_REQUESTS, ids=lambda v: str(v)[:40])
def test_user_b_gets_404_on_user_a_ids_and_nothing_changes(two, method, template, body):
    a, b, ids = two
    path = template.format(**{k: v["id"] for k, v in ids.items() if "id" in v})
    r = b.request(method, path, json=body)
    assert r.status_code == 404, f"{method} {path} -> {r.status_code} {r.text}"
    # A's data is untouched
    diary = a.get(f"/api/diary/{TODAY}").json()
    assert diary["meals"]["1"][0]["grams"] == 100
    assert [p["title"] for p in a.get("/api/products/mine").json()] == ["Мій продукт"]
    assert len(a.get("/api/peptides").json()) == 1 and len(a.get("/api/memory").json()) == 1
    assert len(a.get(f"/api/water/{TODAY}").json()["logs"]) == 1
    assert len(a.get("/api/measurements").json()) == 1 and len(a.get("/api/activities").json()) == 1


def test_user_b_cannot_delete_weight_of_a_date_only_a_has(two):
    a, b, _ = two
    assert b.delete(f"/api/weight/{TODAY}").status_code == 404
    assert [w["date"] for w in a.get("/api/weight").json()] == [TODAY]


def test_lists_never_leak_user_a_data_to_user_b(two):
    _, b, _ = two
    diary = b.get(f"/api/diary/{TODAY}").json()
    assert diary["totals"]["calories"] == 0 and all(not meal for meal in diary["meals"].values())
    assert diary["activities"] == [] and diary["weight_kg"] is None
    water = b.get(f"/api/water/{TODAY}").json()
    assert water["logs"] == [] and water["total_ml"] == 0
    assert b.get("/api/weight").json() == []
    assert b.get("/api/measurements").json() == []
    assert b.get("/api/activities", params={"date": TODAY}).json() == []
    assert b.get("/api/peptides").json() == []
    assert b.get("/api/memory").json() == []
    assert b.get("/api/products/mine").json() == []
    assert b.get("/api/chat/messages").json() == []
    stats = b.get("/api/stats", params={"days": 7}).json()
    assert all(d["calories"] == 0 and d["water_ml"] == 0 and d["burned_kcal"] == 0 for d in stats["days"])
    assert stats["weight"] == []
    assert not any(d["has_entries"] for d in b.get("/api/diary/week", params={"date": TODAY}).json())


def test_export_contains_only_the_callers_data(two):
    a, b, _ = two
    exp_a, exp_b = a.get("/api/export").json(), b.get("/api/export").json()
    assert exp_a["account"]["email"] == "alice@example.com" and exp_b["account"]["email"] == "bob@example.com"
    assert len(exp_a["food_intake"]) == 1
    for key in ("food_intake", "weight_logs", "water_logs", "body_measurements", "activity_logs", "peptide_logs",
                "memory_facts", "products_created"):
        assert exp_b[key] == [], key
    assert "alice" not in b.get("/api/export").text.lower()


def test_private_products_are_invisible_to_other_users(two):
    a, b, ids = two
    title = "Ексклюзивний батончик Аліси"
    make_product(a, title=title, barcode="4820999000011")
    assert any(p["title"] == title for p in a.get("/api/products/search", params={"q": "ексклюзивний"}).json())
    assert b.get("/api/products/search", params={"q": "ексклюзивний"}).json() == []
    r = b.get("/api/products/barcode/4820999000011")  # no barcode leak either
    assert r.status_code == 404 and r.json()["detail"] == "not_found"
    r = b.post("/api/food-entries", json={"date": TODAY, "meal": 1, "grams": 50, "product_id": ids["product"]["id"]})
    assert r.status_code == 404 and r.json()["detail"] == "product_not_found"


def test_global_products_are_shared_but_read_only(two):
    a, b, _ = two
    found_a = a.get("/api/products/search", params={"q": "борщ"}).json()[0]
    found_b = b.get("/api/products/search", params={"q": "борщ"}).json()[0]
    assert found_a["id"] == found_b["id"] and found_b["is_mine"] is False
    assert b.post(
        "/api/food-entries", json={"date": TODAY, "meal": 2, "grams": 100, "product_id": found_b["id"]}
    ).status_code == 200
    assert b.patch(f"/api/products/{found_b['id']}", json={"title": "x"}).status_code == 404
    assert b.delete(f"/api/products/{found_b['id']}").status_code == 404
    assert b.get("/api/products/mine").json() == []


def test_chat_images_are_owner_only(two, monkeypatch):
    from app.ai import client as ai_client
    from tests.fakes import FakeClient, Resp, text

    a, b, _ = two
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    a.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-0000"})
    a.patch("/api/me", json={"ai_model": "claude-haiku-5-5"})
    monkeypatch.setattr(ai_client, "make_client", lambda key: FakeClient([Resp("end_turn", [text("ok")])]))
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    msg = a.post("/api/chat", data={"text": "фото", "date": TODAY}, files={"image": ("p.jpg", jpeg, "image/jpeg")}).json()
    url = msg["messages"][0]["image_url"]
    assert a.get(url).status_code == 200
    assert b.get(url).status_code == 404
    assert b.get("/api/chat/messages").json() == []
    assert b.delete("/api/chat/messages").status_code == 204  # clears only B's (empty) history
    assert len(a.get("/api/chat/messages").json()) == 2


def test_chat_image_names_cannot_traverse_directories(two):
    _, b, _ = two
    for name in ("..%2F..%2Fetc%2Fpasswd", "u1_../x.jpg", "u2_" + "g" * 32 + ".jpg"):
        assert b.get(f"/api/chat/images/{name}").status_code == 404


def test_deleting_an_account_removes_only_that_users_data(two):
    a, b, _ = two
    make_entry(b, product="Банан")
    assert b.delete("/api/me").status_code == 204
    assert b.get("/api/me").status_code == 401
    assert len(a.get(f"/api/diary/{TODAY}").json()["meals"]["1"]) == 1
    assert a.get("/api/me").json()["email"] == "alice@example.com"


def test_ai_keys_are_per_user(two, monkeypatch):
    from app.ai import client as ai_client

    a, b, _ = two
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    a.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-0000"})
    assert a.get("/api/me").json()["has_api_key"] is True
    me_b = b.get("/api/me").json()
    assert me_b["has_api_key"] is False and me_b["providers"]["anthropic"] == {"has_key": False, "hint": None}
    r = b.post("/api/chat", data={"text": "hi", "date": TODAY})
    assert r.status_code == 402 and r.json()["detail"] == "no_api_key"
    assert b.get("/api/ai/models", params={"provider": "anthropic"}).status_code == 402


def test_push_subscription_endpoint_cannot_be_unsubscribed_by_another_user(two):
    a, b, _ = two
    sub = {"endpoint": "https://push.example.com/shared-endpoint-1", "keys": {"p256dh": "p", "auth": "a"}}
    assert a.post("/api/notifications/subscribe", json=sub).status_code == 204
    assert b.post("/api/notifications/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204
    assert b.post("/api/notifications/test").status_code == 400  # B has no subscription of their own
    # A's subscription survived B's attempt
    from app.db import SessionLocal
    from app.models import PushSubscription
    from sqlalchemy import select

    with SessionLocal() as db:
        assert db.scalar(select(PushSubscription).where(PushSubscription.endpoint == sub["endpoint"])) is not None
