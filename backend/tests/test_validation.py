"""Payload validation at the boundaries: every invalid value is a clean 422, every valid edge is accepted."""
import pytest

from tests.factories import TODAY, make_entry

BAD_DATES = ["2026-02-30", "2026-13-01", "not-a-date", "28.11.2026", "2026-11-28T10:00:00Z", ""]


def ok(method, path, body=None, params=None, status=200):
    return pytest.param(method, path, body, params, status, id=f"{method} {path} {body or params} -> {status}"[:110])


def bad(method, path, body=None, params=None):
    return ok(method, path, body, params, 422)


FOOD = {"date": TODAY, "meal": 1, "grams": 100, "product": "X", "calories": 10}
PRODUCT = {"title": "P", "per100": {"calories": 10}}

CASES = [
    # ---- register / login
    bad("POST", "/api/auth/register", {"name": "", "email": "a@b.co", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x" * 121, "email": "a@b.co", "password": "password123"}),
    ok("POST", "/api/auth/register", {"name": "x" * 120, "email": "ok120@b.co", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a@b", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a b@c.co", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "@c.co", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a" * 251 + "@b.co", "password": "password123"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a@b.co", "password": "1234567"}),
    ok("POST", "/api/auth/register", {"name": "x", "email": "ok8@b.co", "password": "12345678"}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a@b.co", "password": "p" * 201}),
    bad("POST", "/api/auth/register", {"name": "x", "email": "a@b.co"}),
    bad("POST", "/api/auth/register", {}),
    bad("POST", "/api/auth/login", {"email": "nope", "password": "x"}),
    bad("POST", "/api/auth/login", {"email": "a@b.co", "password": "p" * 201}),
    # ---- profile
    bad("PUT", "/api/profile", {"growth_cm": 50}),
    ok("PUT", "/api/profile", {"growth_cm": 50.1}),
    ok("PUT", "/api/profile", {"growth_cm": 259.9}),
    bad("PUT", "/api/profile", {"growth_cm": 260}),
    bad("PUT", "/api/profile", {"sex": "other"}),
    bad("PUT", "/api/profile", {"birthday_date": "1990-02-30"}),
    bad("PUT", "/api/profile", {"activity_coefficient": 0.9}),
    bad("PUT", "/api/profile", {"activity_coefficient": 2.6}),
    ok("PUT", "/api/profile", {"activity_coefficient": 1.0}),
    ok("PUT", "/api/profile", {"activity_coefficient": 2.5}),
    bad("PUT", "/api/profile", {"goal": "bulk"}),
    bad("PUT", "/api/profile", {"pace": "turbo"}),
    bad("PUT", "/api/profile", {"target_kg": 20}),
    bad("PUT", "/api/profile", {"target_kg": 400}),
    bad("PUT", "/api/profile", {"current_weight_kg": 20}),
    bad("PUT", "/api/profile", {"current_weight_kg": 400}),
    ok("PUT", "/api/profile", {"current_weight_kg": 20.1}),
    bad("PUT", "/api/profile", {"custom_kcal_per_day": 799}),
    bad("PUT", "/api/profile", {"custom_kcal_per_day": 10001}),
    ok("PUT", "/api/profile", {"custom_kcal_per_day": 800}),
    ok("PUT", "/api/profile", {"custom_kcal_per_day": 10000}),
    bad("PUT", "/api/profile", {"custom_protein_g": -1}),
    bad("PUT", "/api/profile", {"custom_fat_g": 1001}),
    bad("PUT", "/api/profile", {"custom_carb_g": 2001}),
    bad("PUT", "/api/profile", {"water_goal_ml": -1}),
    bad("PUT", "/api/profile", {"water_goal_ml": 20001}),
    bad("PUT", "/api/profile", {"water_portions": [0]}),
    bad("PUT", "/api/profile", {"water_portions": [5001]}),
    bad("PUT", "/api/profile", {"water_portions": [100] * 9}),
    ok("PUT", "/api/profile", {"water_portions": [100] * 8}),
    ok("PUT", "/api/profile", {"water_portions": []}),
    bad("PUT", "/api/profile", {"unit_weight": "stone"}),
    bad("PUT", "/api/profile", {"unit_energy": "btu"}),
    bad("PUT", "/api/profile", {"food_noise_index": 101}),
    bad("PUT", "/api/profile", {"theme": "blue"}),
    bad("PUT", "/api/profile", {"onboarding_step": "x" * 33}),
    # ---- food entries
    bad("POST", "/api/food-entries", {**FOOD, "grams": 0}),
    bad("POST", "/api/food-entries", {**FOOD, "grams": -5}),
    ok("POST", "/api/food-entries", {**FOOD, "grams": 0.01}),
    ok("POST", "/api/food-entries", {**FOOD, "grams": 20000}),
    bad("POST", "/api/food-entries", {**FOOD, "grams": 20001}),
    bad("POST", "/api/food-entries", {**FOOD, "meal": 0}),
    bad("POST", "/api/food-entries", {**FOOD, "meal": 5}),
    bad("POST", "/api/food-entries", {**FOOD, "meal": "lunch"}),
    ok("POST", "/api/food-entries", {**FOOD, "meal": 4}),
    bad("POST", "/api/food-entries", {**FOOD, "calories": -1}),
    bad("POST", "/api/food-entries", {**FOOD, "calories": 100001}),
    bad("POST", "/api/food-entries", {**FOOD, "proteins": -0.1}),
    bad("POST", "/api/food-entries", {**FOOD, "product": "x" * 256}),
    bad("POST", "/api/food-entries", {k: v for k, v in FOOD.items() if k != "calories"}),  # product without calories
    bad("POST", "/api/food-entries", {k: v for k, v in FOOD.items() if k != "product"}),
    bad("POST", "/api/food-entries", {k: v for k, v in FOOD.items() if k != "date"}),
    *[bad("POST", "/api/food-entries", {**FOOD, "date": d}) for d in BAD_DATES],
    ok("POST", "/api/food-entries", {"date": TODAY, "meal": 1, "grams": 10, "product_id": 999999}, status=404),
    bad("PATCH", "/api/food-entries/1", {"grams": 0}),
    bad("PATCH", "/api/food-entries/1", {"grams": -1}),
    bad("PATCH", "/api/food-entries/1", {"meal": 5}),
    bad("PATCH", "/api/food-entries/1", {"date": "2026-02-30"}),
    ok("PATCH", "/api/food-entries/999999", {"grams": 5}, status=404),
    bad("PATCH", "/api/food-entries/abc", {"grams": 5}),
    # ---- water
    bad("POST", "/api/water", {"date": TODAY, "ml": 0}),
    bad("POST", "/api/water", {"date": TODAY, "ml": -250}),
    bad("POST", "/api/water", {"date": TODAY, "ml": 10001}),
    ok("POST", "/api/water", {"date": TODAY, "ml": 10000}),
    bad("POST", "/api/water", {"date": TODAY, "ml": 2.5}),
    bad("POST", "/api/water", {"date": TODAY}),
    *[bad("POST", "/api/water", {"date": d, "ml": 100}) for d in BAD_DATES],
    bad("GET", "/api/water/2026-02-30"),
    ok("DELETE", "/api/water/999999", status=404),
    # ---- weight
    bad("POST", "/api/weight", {"date": TODAY, "kg": 20}),
    bad("POST", "/api/weight", {"date": TODAY, "kg": 19.99}),
    bad("POST", "/api/weight", {"date": TODAY, "kg": 400}),
    bad("POST", "/api/weight", {"date": TODAY, "kg": -70}),
    bad("POST", "/api/weight", {"date": TODAY, "kg": "heavy"}),
    ok("POST", "/api/weight", {"date": TODAY, "kg": 20.01}),
    ok("POST", "/api/weight", {"date": TODAY, "kg": 399.99}),
    bad("GET", "/api/weight", params={"days": 0}),
    bad("GET", "/api/weight", params={"days": 3651}),
    ok("GET", "/api/weight", params={"days": 3650}),
    ok("DELETE", "/api/weight/2020-01-01", status=404),
    bad("DELETE", "/api/weight/not-a-date"),
    # ---- measurements
    bad("POST", "/api/measurements", {"date": TODAY, "waist_navel": 0}),
    bad("POST", "/api/measurements", {"date": TODAY, "waist_navel": -5}),
    bad("POST", "/api/measurements", {"date": TODAY, "neck": 400}),
    bad("POST", "/api/measurements", {"date": TODAY, "chest": "wide"}),
    bad("POST", "/api/measurements", {"date": TODAY, "weight_kg": 10}),
    ok("POST", "/api/measurements", {"date": TODAY, "chest": 0.1}),
    ok("POST", "/api/measurements", {"date": TODAY}),  # all fields optional
    bad("POST", "/api/measurements", {"date": TODAY, "clear_fields": ["unknown"]}),
    bad("POST", "/api/measurements", {"waist_navel": 80}),
    # ---- activities
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 0}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 1441}),
    ok("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 1440}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "chess", "duration_minutes": 10}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "GYM", "duration_minutes": 10}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 10, "kcal_burned": -1}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 10, "kcal_burned": 20001}),
    ok("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 10, "kcal_burned": 0}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 10, "notes": "n" * 1001}),
    bad("POST", "/api/activities", {"date": TODAY, "activity_type": "gym", "duration_minutes": 1.5}),
    bad("GET", "/api/activities", params={"date": "2026-02-30"}),
    # ---- peptides / memory
    bad("POST", "/api/peptides", {"drug": ""}),
    bad("POST", "/api/peptides", {"drug": "d" * 121}),
    bad("POST", "/api/peptides", {"drug": "d", "dose_mg": -0.1}),
    bad("POST", "/api/peptides", {"drug": "d", "dose_mg": 100001}),
    bad("POST", "/api/peptides", {"drug": "d", "logged_at": "yesterday"}),
    ok("POST", "/api/peptides", {"drug": "d", "dose_mg": 0, "logged_at": "2026-11-01T08:00:00"}),
    bad("POST", "/api/memory", {"fact": ""}),
    bad("POST", "/api/memory", {"fact": "f" * 501}),
    ok("POST", "/api/memory", {"fact": "f" * 500}),
    # ---- products
    bad("POST", "/api/products", {"title": "", "per100": {"calories": 1}}),
    bad("POST", "/api/products", {"title": "t" * 256, "per100": {"calories": 1}}),
    bad("POST", "/api/products", {"title": "t"}),
    bad("POST", "/api/products", {"title": "t", "per100": {}}),
    bad("POST", "/api/products", {"title": "t", "per100": {"calories": -1}}),
    bad("POST", "/api/products", {"title": "t", "per100": {"calories": 100001}}),
    bad("POST", "/api/products", {**PRODUCT, "default_portion_g": 0}),
    bad("POST", "/api/products", {**PRODUCT, "default_portion_g": 5001}),
    bad("POST", "/api/products", {**PRODUCT, "barcode": "9" * 33}),
    ok("POST", "/api/products", {**PRODUCT, "default_portion_g": 5000, "barcode": "9" * 32}),
    bad("PATCH", "/api/products/1", {"title": ""}),
    bad("PATCH", "/api/products/1", {"per100": {"calories": -5}}),
    ok("PATCH", "/api/products/999999", {"title": "ok"}, status=404),
    bad("GET", "/api/products/search", params={"q": ""}),
    bad("GET", "/api/products/search"),
    bad("GET", "/api/products/search", params={"q": "q" * 101}),
    bad("GET", "/api/products/search", params={"q": "борщ", "limit": 0}),
    bad("GET", "/api/products/search", params={"q": "борщ", "limit": 51}),
    ok("GET", "/api/products/search", params={"q": "борщ", "limit": 50}),
    # ---- diary / stats
    *[bad("GET", f"/api/diary/{d}") for d in BAD_DATES[:5]],
    bad("GET", "/api/diary/week", params={"date": "2026-02-30"}),
    bad("GET", "/api/stats", params={"days": 0}),
    bad("GET", "/api/stats", params={"days": 366}),
    ok("GET", "/api/stats", params={"days": 365}),
    # ---- account
    bad("PATCH", "/api/me", {"locale": "de"}),
    bad("PATCH", "/api/me", {"name": ""}),
    bad("PATCH", "/api/me", {"email": "broken"}),
    bad("PATCH", "/api/me", {"ai_provider": "openai"}),
    bad("PATCH", "/api/me", {"ai_model": "m" * 65}),
    bad("PATCH", "/api/me", {"timezone": "Mars/Base"}),
    ok("PATCH", "/api/me", {"timezone": "America/New_York", "locale": "en"}),
    bad("PUT", "/api/me/api-key", {"provider": "anthropic", "api_key": "short"}),
    bad("PUT", "/api/me/api-key", {"provider": "anthropic", "api_key": "k" * 301}),
    bad("PUT", "/api/me/api-key", {"provider": "openai", "api_key": "k" * 20}),
    bad("DELETE", "/api/me/api-key", params={"provider": "openai"}),
    bad("DELETE", "/api/me/api-key"),  # no active provider to default to
    bad("GET", "/api/ai/models", params={"provider": "openai"}),
    bad("GET", "/api/ai/models"),
    # ---- notifications
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 14, "start_hour": 9, "end_hour": 21}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 721, "start_hour": 9, "end_hour": 21}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 60, "start_hour": 24, "end_hour": 21}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 60, "start_hour": 9, "end_hour": 0}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 60, "start_hour": 9, "end_hour": 25}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 60, "start_hour": 12, "end_hour": 12}),
    bad("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 60, "start_hour": 18, "end_hour": 9}),
    ok("PUT", "/api/notifications/preferences", {"water_enabled": True, "interval_minutes": 15, "start_hour": 0, "end_hour": 24}),
    bad("POST", "/api/notifications/subscribe", {"endpoint": "short", "keys": {"p256dh": "p", "auth": "a"}}),
    bad("POST", "/api/notifications/subscribe", {"endpoint": "https://push.example.com/x", "keys": {"p256dh": "p"}}),
    bad("POST", "/api/notifications/subscribe", {"endpoint": "https://p.example.com/" + "x" * 1030, "keys": {"p256dh": "p", "auth": "a"}}),
]


@pytest.mark.parametrize(("method", "path", "body", "params", "expected"), CASES)
def test_payload_boundaries(client, user, method, path, body, params, expected):
    kwargs = {}
    if body is not None:
        kwargs["json"] = body
    if params is not None:
        kwargs["params"] = params
    if path == "/api/auth/register":
        client.post("/api/auth/logout")
    r = client.request(method, path, **kwargs)
    assert r.status_code == expected, f"{r.status_code}: {r.text[:300]}"
    if expected == 422:
        detail = r.json()["detail"]
        assert isinstance(detail, (list, str)) and detail  # a readable error, never a 500 or an empty body


def test_malformed_json_bodies_are_422_not_500(client, user):
    r = client.post("/api/food-entries", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422
    r = client.post("/api/water", content=b"[]", headers={"content-type": "application/json"})
    assert r.status_code == 422
    r = client.post("/api/water", content=b"", headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_unknown_fields_are_ignored_and_never_overwrite_server_owned_columns(client, user):
    e = make_entry(client, extra_field="x", user_id=999, id=12345)
    assert e["id"] != 12345 and "user_id" not in e and "extra_field" not in e
    prof = client.put("/api/profile", json={"user_id": 999, "created_at": "2001-01-01T00:00:00Z", "weight": 5}).json()
    assert prof["user_id"] == user["id"] and prof["created_at"] != "2001-01-01T00:00:00Z"


def test_strings_are_stored_verbatim_and_never_interpreted(client, user):
    nasty = "'; DROP TABLE users; -- <script>alert(1)</script> ‮ 😀 \x00"[:-2]
    e = make_entry(client, product=nasty)
    assert client.get(f"/api/diary/{TODAY}").json()["meals"]["1"][0]["product"] == nasty == e["product"]
    f = client.post("/api/memory", json={"fact": nasty}).json()
    assert f["fact"] == nasty
    assert client.get("/api/me").status_code == 200  # users table still there


def test_barcode_path_validation(client, user):
    for code, status in [("12345", 404), ("123456", 404), ("abc12345", 404), ("1" * 15, 404), ("12 34 56", 404)]:
        r = client.get(f"/api/products/barcode/{code}")
        assert r.status_code == status and r.json()["detail"] == "not_found", code


def test_chat_input_validation_runs_before_the_key_check(client, user):
    assert client.post("/api/chat", data={"text": "x" * 4001, "date": TODAY}).status_code == 422
    assert client.post("/api/chat", data={"text": "x" * 4000, "date": TODAY}).status_code == 402  # valid, no key
    assert client.post("/api/chat", data={"text": "hi", "date": TODAY, "meal": "9"}).status_code == 422
    assert client.post("/api/chat", data={"text": "hi", "date": TODAY, "meal": "0"}).status_code == 422
    assert client.post("/api/chat", data={"text": "   ", "date": TODAY}).status_code == 422
    assert client.post("/api/chat", data={"text": "hi", "date": "2026-02-30"}).status_code == 422
