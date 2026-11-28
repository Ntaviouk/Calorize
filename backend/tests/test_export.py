import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from tests.conftest import register, setup_profile

TODAY = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()  # the app's "today" is the user's local day

TOP_KEYS = [
    "exported_at", "account", "profile", "health_settings", "subscription", "notification_preferences",
    "food_intake", "weight_logs", "water_logs", "daily_water", "body_measurements", "activity_logs",
    "health_daily_metrics", "peptide_logs", "memory_facts", "products_created", "reviews",
]


def _populate(client):
    setup_profile(client)
    client.post("/api/food-entries", json={
        "date": "2026-11-26", "meal": 3, "grams": 45, "product": 'Сирок плавлений "Дружба"', "category": "dairy",
        "calories": 89, "proteins": 2.8, "fats": 8.7, "carbohydrates": 0, "sodium": 427.5, "saturated_fat": 5.4,
    })
    client.post("/api/food-entries", json={
        "date": "2026-11-26", "meal": 4, "grams": 230, "product": "Кава з молоком", "is_drink": True,
        "calories": 100, "proteins": 4, "fats": 4, "carbohydrates": 10,
    })
    client.post("/api/weight", json={"date": "2026-11-26", "kg": 94})
    client.post("/api/activities", json={"date": "2026-11-27", "activity_type": "gym", "duration_minutes": 60})
    client.post("/api/water", json={"date": "2026-11-26", "ml": 300})
    client.post("/api/memory", json={"fact": "Не їм горіхи"})
    client.post("/api/products", json={"title": "Вершковий суп з овочами", "per100": {"calories": 73, "proteins": 2.1, "fats": 3.3, "carbohydrates": 8.9}})
    client.post("/api/measurements", json={"date": "2026-11-26", "waist_navel": 90, "neck": 38})
    client.post("/api/peptides", json={"drug": "Test", "dose_mg": 1.5})


def test_export_shape(client, user):
    _populate(client)
    r = client.get("/api/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and "calorize-data.json" in r.headers["content-disposition"]
    data = json.loads(r.content)
    assert list(data.keys()) == TOP_KEYS
    assert data["exported_at"].endswith("+00:00")
    assert list(data["account"].keys()) == ["id", "name", "email", "locale", "timezone", "registered_at"]
    assert data["health_settings"] is None and data["notification_preferences"] == [] and data["reviews"] == []
    assert data["subscription"]["renewal_failures"] == 0 and data["subscription"]["premium_until"] is None
    prof = data["profile"]
    assert prof["user_id"] == user["id"] and prof["birthday_date"].endswith("T00:00:00.000000Z")
    assert prof["kcal_per_day"] == 2362 and prof["unit_weight"] == "kg" and prof["water_portions"] == [250, 500, 1000]
    for k in ("mira_intro_seen_at", "glp_worry", "glp_goal", "glp_app_context", "glp_health"):
        assert k in prof
    food = data["food_intake"][0]
    assert list(food.keys()) == [
        "date", "meal", "product", "category", "approximate", "is_drink", "grams", "calories", "proteins", "fats",
        "carbohydrates", "fiber", "sugar", "added_sugar", "sodium", "saturated_fat",
    ]
    assert food["grams"] == 45 and food["calories"] == 89 and food["sodium"] == 427.5
    assert data["weight_logs"][0] == {"date": "2026-11-26", "kg": 94, "source": "manual"}
    assert list(data["activity_logs"][0].keys()) == ["logged_at", "activity_type", "duration_minutes", "kcal_burned", "source", "notes", "date"]
    assert data["activity_logs"][0]["kcal_burned"] == 494 and data["activity_logs"][0]["logged_at"].endswith(".000000Z")
    assert data["daily_water"] == [{"date": "2026-11-26", "water_ml": 300, "drinks_ml": 230, "total_ml": 530}]
    assert list(data["products_created"][0].keys()) == ["title", "calories", "proteins", "fats", "carbohydrates", "created_at"]
    assert list(data["memory_facts"][0].keys()) == ["fact", "created_at"]


def test_import_round_trip_and_idempotency(client, user):
    _populate(client)
    exported = json.loads(client.get("/api/export").content)
    client.post("/api/auth/logout")

    register(client, email="second@example.com")
    r = client.post("/api/import", files={"file": ("calorize-data.json", json.dumps(exported), "application/json")})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["imported"]["food_intake"] == 2 and res["imported"]["weight_logs"] == 2
    assert res["imported"]["activity_logs"] == 1 and res["imported"]["memory_facts"] == 1

    again = json.loads(client.get("/api/export").content)
    assert [(w["date"], w["kg"]) for w in again["weight_logs"]] == [(w["date"], w["kg"]) for w in exported["weight_logs"]]
    assert {w["source"] for w in again["weight_logs"]} == {"import"}
    for key in ("food_intake", "water_logs", "activity_logs", "memory_facts",
                "body_measurements", "peptide_logs"):
        assert again[key] == exported[key], key
    assert [p["title"] for p in again["products_created"]] == [p["title"] for p in exported["products_created"]]
    assert sum(d["water_ml"] for d in again["daily_water"]) == 300
    assert again["profile"]["kcal_per_day"] is not None
    assert again["profile"]["growth_cm"] == exported["profile"]["growth_cm"]
    assert again["account"]["email"] == "second@example.com"

    # importing the same file again adds nothing (also via raw JSON body)
    r2 = client.post("/api/import", content=json.dumps(exported), headers={"content-type": "application/json"})
    assert r2.status_code == 200 and r2.json()["imported"] == {}
    assert len(json.loads(client.get("/api/export").content)["food_intake"]) == 2


def test_import_rejects_garbage_and_skips_bad_rows(client, user):
    assert client.post("/api/import", content=b"not json", headers={"content-type": "application/json"}).status_code == 422
    assert client.post("/api/import", content=b"[1,2]", headers={"content-type": "application/json"}).status_code == 422
    bad = {"food_intake": [{"date": "nope", "meal": 1, "product": "x"}, {"date": TODAY, "meal": 7, "product": "y"}]}
    r = client.post("/api/import", content=json.dumps(bad), headers={"content-type": "application/json"})
    assert r.json() == {"imported": {}, "skipped": 2}
