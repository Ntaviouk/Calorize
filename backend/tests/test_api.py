from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.services import off
from tests.conftest import setup_profile

TODAY = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()  # the app's "today" is the user's local day


def test_profile_to_plan(client, user):
    prof = client.get("/api/profile").json()
    assert prof["current_weight_kg"] is None and prof["sex"] is None
    setup_profile(client)
    plan = client.get("/api/plan").json()
    assert plan["bmr"] == 2009 and plan["tdee"] == 2762 and plan["kcal_per_day"] == 2362
    assert plan["protein_g"] == 188 and plan["fat_g"] in (70, 71)
    assert plan["bmi"] == 26.9 and plan["bmi_category"] == "over"
    assert plan["body_fat_pct"] is None and plan["body_fat_missing"] == ["waist_navel", "neck"]
    assert plan["weeks_to_goal"] == 25 and plan["goal_date"]
    assert plan["water_goal_ml"] == 2800
    assert [o["key"] for o in plan["pace_options"]] == ["calm", "confident", "fast"]
    prof = client.get("/api/profile").json()
    assert prof["kcal_per_day"] == 2362 and prof["kcal_adjustment"] == 400 and prof["current_weight_kg"] == 94

    me = client.get("/api/me").json()
    assert me["onboarding"]["has_profile"] and me["onboarding"]["has_goal"] and not me["onboarding"]["onboarded"]
    assert client.post("/api/profile/complete-onboarding").json()["onboarding"]["onboarded"] is True

    # weight change recomputes the plan
    client.post("/api/weight", json={"date": TODAY, "kg": 90})
    assert client.get("/api/plan").json()["protein_g"] == 180
    assert client.get("/api/plan").json()["kcal_per_day"] < 2362


def test_goal_variants(client, user):
    setup_profile(client, goal="maintain")
    assert client.get("/api/plan").json()["kcal_per_day"] == 2762
    setup_profile(client, goal="muscle")
    assert client.get("/api/plan").json()["kcal_per_day"] == 3012
    setup_profile(client, goal="gain", pace="calm")
    assert client.get("/api/plan").json()["kcal_per_day"] == 3062


def test_diary_crud_and_totals(client, user):
    setup_profile(client)
    products = client.get("/api/products/search", params={"q": "гречка"}).json()
    assert products and products[0]["title"] == "Гречка варена"
    buck = products[0]
    r = client.post("/api/food-entries", json={"date": TODAY, "meal": 2, "grams": 200, "product_id": buck["id"]})
    assert r.status_code == 200
    e = r.json()
    assert e["calories"] == 220 and e["product"] == "Гречка варена" and e["proteins"] == 8.4

    manual = client.post(
        "/api/food-entries",
        json={"date": TODAY, "meal": 4, "grams": 330, "product": "Кола", "is_drink": True, "calories": 139,
              "carbohydrates": 35, "approximate": True},
    ).json()
    assert manual["is_drink"] and manual["approximate"]
    assert client.post("/api/food-entries", json={"date": TODAY, "meal": 4, "grams": 10, "product": "x"}).status_code == 422
    assert client.post("/api/food-entries", json={"date": TODAY, "meal": 9, "grams": 10, "product_id": 1}).status_code == 422

    diary = client.get(f"/api/diary/{TODAY}").json()
    assert diary["totals"]["calories"] == 359
    assert [len(diary["meals"][k]) for k in "1234"] == [0, 1, 0, 1]
    assert diary["goal"]["kcal"] == 2362 and diary["goal"]["protein"] == 188
    assert diary["water"]["drinks_ml"] == 330 and diary["water"]["goal_ml"] == 2800
    assert diary["water"]["portions"] == [250, 500, 1000]

    p = client.patch(f"/api/food-entries/{e['id']}", json={"grams": 100, "meal": 3}).json()
    assert p["calories"] == 110 and p["meal"] == 3 and p["proteins"] == 4.2
    assert client.get(f"/api/diary/{TODAY}").json()["totals"]["calories"] == 249

    week = client.get("/api/diary/week", params={"date": TODAY}).json()
    assert len(week) == 7 and week[0]["date"] <= TODAY <= week[-1]["date"]
    assert any(d["has_entries"] and d["calories"] == 249 for d in week)

    assert client.delete(f"/api/food-entries/{e['id']}").status_code == 204
    assert client.get(f"/api/diary/{TODAY}").json()["totals"]["calories"] == 139


def test_barcode_with_off_mocked(client, user, monkeypatch):
    calls = []

    def fake_fetch(code):
        calls.append(code)
        if code != "4820000000019":
            return None
        return {
            "title": "Печиво Тестове", "title_en": None, "brand": "Рошен", "barcode": code, "category": "sweets",
            "is_drink": False,
            "per100": {"calories": 450.0, "proteins": 6.0, "fats": 18.0, "carbohydrates": 65.0, "fiber": 2.0,
                       "sugar": 25.0, "added_sugar": 0.0, "sodium": 380.0, "saturated_fat": 8.0},
        }

    monkeypatch.setattr(off, "fetch_barcode", fake_fetch)
    r = client.get("/api/products/barcode/4820000000019")
    assert r.status_code == 200
    p = r.json()
    assert p["title"] == "Печиво Тестове" and p["source"] == "off" and p["is_mine"] is False
    assert p["per100"]["calories"] == 450 and p["per100"]["sodium"] == 380
    # second call is served from the local cache
    assert client.get("/api/products/barcode/4820000000019").json()["id"] == p["id"]
    assert calls == ["4820000000019"]
    r = client.get("/api/products/barcode/4820000000026")
    assert r.status_code == 404 and r.json()["detail"] == "not_found"


def test_off_mapping():
    m = off.map_product(
        {"code": "123456789012", "product_name": "Milk", "product_name_uk": "Молоко", "brands": "Галичина, X",
         "categories_tags": ["en:beverages", "en:dairies"],
         "nutriments": {"energy-kcal_100g": 52, "proteins_100g": 2.9, "fat_100g": 2.6, "carbohydrates_100g": 4.7,
                        "sugars_100g": 4.7, "sodium_100g": 0.045, "saturated-fat_100g": 1.6, "fiber_100g": 0}}
    )
    assert m["title"] == "Молоко" and m["brand"] == "Галичина" and m["per100"]["sodium"] == 45
    assert m["per100"]["saturated_fat"] == 1.6 and m["is_drink"] is True


def test_search_falls_back_to_off_and_caches(client, user, monkeypatch):
    fake = {
        "title": "Унікальний Тестовий Батончик", "title_en": None, "brand": None, "barcode": "4820111111111",
        "category": "snacks", "is_drink": False,
        "per100": {"calories": 400.0, "proteins": 5.0, "fats": 20.0, "carbohydrates": 50.0, "fiber": 0.0,
                   "sugar": 20.0, "added_sugar": 0.0, "sodium": 100.0, "saturated_fat": 5.0},
    }
    monkeypatch.setattr(off, "search_products", lambda q, limit=20: [fake])
    res = client.get("/api/products/search", params={"q": "унікальний"}).json()
    assert [p["title"] for p in res] == ["Унікальний Тестовий Батончик"]
    monkeypatch.setattr(off, "search_products", lambda q, limit=20: [])
    assert len(client.get("/api/products/search", params={"q": "унікальний"}).json()) == 1  # cached locally


def test_seed_catalog_and_search(client, user):
    from app.db import SessionLocal
    from app.models import Product
    from app.seed.catalog import seed_catalog
    from sqlalchemy import func, select

    with SessionLocal() as db:
        n = db.scalar(select(func.count(Product.id)))
        assert n >= 150
        assert seed_catalog(db) == 0  # idempotent
    assert client.get("/api/products/search", params={"q": "БОРЩ"}).json()[0]["title"].startswith("Борщ")
    assert any("Яготинське" in (p["brand"] or "") for p in client.get("/api/products/search", params={"q": "яготинське"}).json())
    assert client.get("/api/products/search", params={"q": "sour cream"}).json()


def test_my_products_crud(client, user):
    r = client.post("/api/products", json={"title": "Мій протеїн", "per100": {"calories": 380, "proteins": 80, "fats": 6, "carbohydrates": 6}})
    assert r.status_code == 200 and r.json()["is_mine"] and r.json()["source"] == "user"
    pid = r.json()["id"]
    assert [p["id"] for p in client.get("/api/products/mine").json()] == [pid]
    assert client.get("/api/products/search", params={"q": "протеїн"}).json()[0]["id"] == pid
    assert client.patch(f"/api/products/{pid}", json={"per100": {"calories": 400}}).json()["per100"]["calories"] == 400
    # cannot touch global products
    glob = client.get("/api/products/search", params={"q": "борщ"}).json()[0]
    assert client.patch(f"/api/products/{glob['id']}", json={"title": "hack"}).status_code == 404
    assert client.delete(f"/api/products/{glob['id']}").status_code == 404
    assert client.delete(f"/api/products/{pid}").status_code == 204


def test_from_photo_requires_key(client, user):
    r = client.post("/api/products/from-photo", files={"image": ("a.jpg", b"\xff\xd8\xff\xe0abc", "image/jpeg")})
    assert r.status_code == 402 and r.json()["detail"] == "no_api_key"


def test_water_weight_activities(client, user):
    setup_profile(client)
    w = client.post("/api/water", json={"date": TODAY, "ml": 500}).json()
    client.post("/api/water", json={"date": TODAY, "ml": 250})
    day = client.get(f"/api/water/{TODAY}").json()
    assert day["water_ml"] == 750 and day["total_ml"] == 750 and len(day["logs"]) == 2 and day["goal_ml"] == 2800
    # logs come oldest first: the diary's Undo button acts on the last one
    assert [x["ml"] for x in day["logs"]] == [500, 250]
    assert client.post("/api/water", json={"date": TODAY, "ml": 0}).status_code == 422
    assert client.delete(f"/api/water/{w['id']}").status_code == 204
    assert client.get(f"/api/water/{TODAY}").json()["water_ml"] == 250

    # weight upsert + delete
    client.post("/api/weight", json={"date": TODAY, "kg": 93.4})
    client.post("/api/weight", json={"date": TODAY, "kg": 93.0})
    ws = client.get("/api/weight", params={"days": 30}).json()
    assert [(x["date"], x["kg"]) for x in ws] == [(TODAY, 93.0)]
    assert client.delete(f"/api/weight/{TODAY}").status_code == 204
    assert client.get("/api/weight").json() == []

    types = client.get("/api/activities/types").json()
    assert {t["key"] for t in types} >= {"gym", "running", "walking"} and types[0]["icon"]
    client.post("/api/weight", json={"date": TODAY, "kg": 94})
    a = client.post("/api/activities", json={"date": TODAY, "activity_type": "gym", "duration_minutes": 60}).json()
    assert a["kcal_burned"] == 494 and a["source"] == "calculated" and a["met"] == 5.0
    m = client.post("/api/activities", json={"date": TODAY, "activity_type": "yoga", "duration_minutes": 30, "kcal_burned": 90}).json()
    assert m["source"] == "manual" and m["kcal_burned"] == 90
    assert client.post("/api/activities", json={"date": TODAY, "activity_type": "chess", "duration_minutes": 5}).status_code == 422
    assert len(client.get("/api/activities", params={"date": TODAY}).json()) == 2
    diary = client.get(f"/api/diary/{TODAY}").json()
    assert diary["burned_kcal"] == 584 and diary["weight_kg"] == 94
    assert client.delete(f"/api/activities/{a['id']}").status_code == 204


def test_measurements_peptides_memory_stats(client, user):
    setup_profile(client)
    m = client.post("/api/measurements", json={"date": TODAY, "waist_navel": 90, "neck": 38, "weight_kg": 92}).json()
    client.post("/api/measurements", json={"date": TODAY, "chest": 100})  # upsert same day
    ms = client.get("/api/measurements").json()
    assert len(ms) == 1 and ms[0]["id"] == m["id"] and ms[0]["chest"] == 100 and ms[0]["waist_navel"] == 90
    plan = client.get("/api/plan").json()
    assert plan["body_fat_pct"] and plan["body_fat_missing"] == []
    assert client.get("/api/weight").json()[0]["kg"] == 92

    pep = client.post("/api/peptides", json={"drug": "Semaglutide", "dose_mg": 0.25}).json()
    assert client.get("/api/peptides").json()[0]["drug"] == "Semaglutide"
    assert client.delete(f"/api/peptides/{pep['id']}").status_code == 204

    f = client.post("/api/memory", json={"fact": "Алергія на арахіс"}).json()
    assert client.get("/api/memory").json()[0]["fact"] == "Алергія на арахіс"
    assert client.delete(f"/api/memory/{f['id']}").status_code == 204
    assert client.delete(f"/api/memory/{f['id']}").status_code == 404

    client.post("/api/food-entries", json={"date": TODAY, "meal": 1, "grams": 100, "product": "X", "calories": 300, "proteins": 10})
    s = client.get("/api/stats", params={"days": 7}).json()
    assert len(s["days"]) == 7 and s["days"][-1]["calories"] == 300
    assert s["averages"]["calories"] == 300 and s["goal_kcal"] == plan["kcal_per_day"] and s["weight"]


def test_notifications(client, user):
    key = client.get("/api/notifications/vapid-public-key").json()["key"]
    assert len(key) > 60
    assert client.get("/api/notifications/vapid-public-key").json()["key"] == key  # stable (persisted)
    prefs = client.get("/api/notifications/preferences").json()
    assert prefs == {"water_enabled": False, "interval_minutes": 90, "start_hour": 9, "end_hour": 21}
    new = {"water_enabled": True, "interval_minutes": 60, "start_hour": 8, "end_hour": 22}
    assert client.put("/api/notifications/preferences", json=new).json() == new
    assert client.post("/api/notifications/test").status_code == 400  # no subscription yet
    sub = {"endpoint": "https://push.example.com/abc123456", "keys": {"p256dh": "p", "auth": "a"}}
    assert client.post("/api/notifications/subscribe", json=sub).status_code == 204
    assert client.post("/api/notifications/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204


def test_water_reminder_logic(client, user, monkeypatch):
    from datetime import datetime, timezone

    from app.db import SessionLocal
    from app.models import NotificationPreference, PushSubscription
    from app.services import push

    setup_profile(client)
    client.put("/api/notifications/preferences", json={"water_enabled": True, "interval_minutes": 60, "start_hour": 0, "end_hour": 24})
    sent = []

    def fake_send(sub, payload):
        sent.append(payload)
        return True

    monkeypatch.setattr(push, "_send", fake_send)
    with SessionLocal() as db:
        db.add(PushSubscription(user_id=user["id"], endpoint="https://push.example.com/xyz", p256dh="p", auth="a"))
        db.commit()
        now = datetime.now(timezone.utc)
        assert push.send_water_reminders(db, now) == 1
        assert "💧" in sent[0]["body"] and sent[0]["url"] == "/"
        assert push.send_water_reminders(db, now) == 0  # interval not elapsed
        assert db.get(NotificationPreference, user["id"]).last_sent_at is not None


def test_validation_errors_are_clean(client, user):
    assert client.put("/api/profile", json={"growth_cm": 5}).status_code == 422
    assert client.post("/api/weight", json={"date": "not-a-date", "kg": 80}).status_code == 422
    assert client.get("/api/diary/2026-13-45").status_code == 422



def test_custom_kcal_target(client, user):
    setup_profile(client)
    base = client.get("/api/plan").json()
    assert base["kcal_per_day"] == 2362 and base["kcal_is_custom"] is False

    prof = client.put("/api/profile", json={"custom_kcal_per_day": 2000}).json()
    assert prof["custom_kcal_per_day"] == 2000 and prof["kcal_per_day"] == 2000
    plan = client.get("/api/plan").json()
    assert plan["kcal_per_day"] == 2000 and plan["kcal_is_custom"] is True
    assert plan["tdee"] == 2762 and plan["bmr"] == 2009

    # weight / profile changes keep the custom target
    client.post("/api/weight", json={"date": TODAY, "kg": 90})
    client.put("/api/profile", json={"pace": "fast"})
    plan = client.get("/api/plan").json()
    assert plan["kcal_per_day"] == 2000 and plan["kcal_is_custom"] is True
    assert client.get("/api/profile").json()["kcal_per_day"] == 2000

    # null resets to the calculated value
    prof = client.put("/api/profile", json={"custom_kcal_per_day": None}).json()
    assert prof["custom_kcal_per_day"] is None
    plan = client.get("/api/plan").json()
    assert plan["kcal_is_custom"] is False and plan["kcal_per_day"] != 2000
    assert prof["kcal_per_day"] == plan["kcal_per_day"]
