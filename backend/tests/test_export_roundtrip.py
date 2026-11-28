"""Export -> import into a fresh account -> export again must be lossless (ignoring ids and bookkeeping timestamps)."""
import copy
import json
import re
from pathlib import Path

import pytest

from app.services import export
from tests.conftest import register, setup_profile
from tests.factories import make_activity, make_entry, make_measurement, make_memory, make_peptide, make_product
from tests.factories import make_water, make_weight

# The reference export's top-level keys, in order. `mira_intro_seen_at` below is a third-party key: never rename it.
TOP_KEYS = [
    "exported_at", "account", "profile", "health_settings", "subscription", "notification_preferences",
    "food_intake", "weight_logs", "water_logs", "daily_water", "body_measurements", "activity_logs",
    "health_daily_metrics", "peptide_logs", "memory_facts", "products_created", "reviews",
]
PROFILE_KEYS = [
    "user_id", "sex", "growth_cm", "birthday_date", "activity_coefficient", "kcal_adjustment", "kcal_per_day",
    "custom_kcal_per_day", "target_kg", "is_maintaining", "is_recomposing", "custom_protein_g", "custom_fat_g",
    "custom_carb_g", "water_goal_ml", "water_portions", "unit_weight", "unit_portion", "unit_length", "unit_volume",
    "unit_energy", "units_confirmed_at", "food_noise_index", "food_noise_tested_at", "onboarded_at",
    "onboarding_step", "mira_intro_seen_at", "glp_worry", "glp_goal", "glp_app_context", "glp_health",
    "created_at", "updated_at", "goal", "pace", "theme",
]
VOLATILE_PROFILE = {"user_id", "created_at", "updated_at"}


def populate_rich(client):
    setup_profile(client, goal="lose", pace="fast")
    client.put("/api/profile", json={
        "custom_protein_g": 160, "custom_fat_g": 65, "custom_carb_g": 220, "water_goal_ml": 3000,
        "food_noise_index": 42, "theme": "light",
    })
    day1, day2 = "2026-11-24", "2026-11-25"
    make_entry(client, day=day1, meal=1, grams=45, product='Сирок "Дружба"', category="dairy", calories=89,
               proteins=2.8, fats=8.7, carbohydrates=0, sodium=427.5, saturated_fat=5.4, fiber=0.5, sugar=1.2)
    make_entry(client, day=day1, meal=4, grams=230, product="Кава з молоком", is_drink=True, calories=100, approximate=True)
    make_entry(client, day=day2, meal=3, grams=333.3, product="Салат 🥗", calories=187)
    for d, kg in ((day1, 94.5), (day2, 93.8)):
        make_weight(client, day=d, kg=kg)
    make_water(client, day=day1, ml=300)
    make_water(client, day=day2, ml=500)
    make_measurement(client, day=day1, chest=100, waist_navel=90, neck=38, hips=99.5, biceps=35)
    make_activity(client, day=day1, activity_type="running", minutes=45, notes="ранкова пробіжка")
    make_activity(client, day=day2, activity_type="yoga", minutes=30, kcal_burned=77)
    make_peptide(client, drug="Semaglutide", dose_mg=0.25)
    make_memory(client, "Не їм горіхи")
    make_memory(client, "Тренування вранці")
    make_product(client, title="Мій протеїн", per100={"calories": 380, "proteins": 80, "fats": 6, "carbohydrates": 6})


def normalize(exp: dict) -> dict:
    """Drop what legitimately differs between two accounts: ids, account data, bookkeeping timestamps."""
    n = copy.deepcopy(exp)
    n.pop("exported_at")
    n.pop("account")
    for k in VOLATILE_PROFILE:
        n["profile"].pop(k)
    for k in ("user_id", "created_at", "updated_at"):
        n["subscription"].pop(k)
    for w in n["weight_logs"]:
        w.pop("source")  # imported rows are labelled source="import"
    for p in n["products_created"]:
        p.pop("created_at")  # the importer keeps it, but the value is not part of the contract
    return n


@pytest.fixture()
def roundtrip(client, make_client):
    register(client, email="source@example.com", name="Source")
    populate_rich(client)
    exported = json.loads(client.get("/api/export").content)
    fresh = make_client()
    register(fresh, email="target@example.com", name="Target")
    r = fresh.post("/api/import", files={"file": ("calorize-data.json", json.dumps(exported), "application/json")})
    assert r.status_code == 200, r.text
    return exported, json.loads(fresh.get("/api/export").content), r.json(), fresh


def test_top_level_keys_and_order_are_exactly_the_documented_contract(client, user):
    exp = json.loads(client.get("/api/export").content)
    assert list(exp) == TOP_KEYS == export.TOP_KEYS
    assert list(exp["profile"]) == PROFILE_KEYS
    assert "mira_intro_seen_at" in exp["profile"]  # third-party key, deliberately not renamed to "antonia_..."
    assert not any("antonia" in k for k in exp["profile"])


def test_every_exported_key_is_documented_in_architecture_md():
    doc = (Path(__file__).resolve().parents[2] / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    section = doc[doc.index("## Export format"):doc.index("## REST API")]
    for key in TOP_KEYS:
        assert f"`{key}" in section, f"{key} is not documented in ARCHITECTURE.md"


def test_export_is_an_attachment_with_the_documented_file_name(client, user):
    r = client.get("/api/export")
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["content-disposition"] == 'attachment; filename="calorize-data.json"'
    assert r.content.decode("utf-8").startswith("{\n")  # pretty-printed, human-readable


def test_empty_account_exports_empty_sections(client, user):
    exp = json.loads(client.get("/api/export").content)
    for key in ("food_intake", "weight_logs", "water_logs", "daily_water", "body_measurements", "activity_logs",
                "peptide_logs", "memory_facts", "products_created", "reviews", "notification_preferences",
                "health_daily_metrics"):
        assert exp[key] == [], key
    assert exp["health_settings"] is None


def test_roundtrip_is_lossless(roundtrip):
    original, again, result, _ = roundtrip
    assert result["skipped"] == 0
    assert {"food_intake": 3, "weight_logs": 3, "water_logs": 2, "body_measurements": 1, "activity_logs": 2,
            "peptide_logs": 1, "memory_facts": 2, "products_created": 1}.items() <= result["imported"].items()
    a, b = normalize(original), normalize(again)
    for key in a:
        assert a[key] == b[key], f"section {key!r} changed in the round trip"


def test_roundtrip_preserves_plan_relevant_profile_fields(roundtrip):
    original, again, _, fresh = roundtrip
    for key in ("sex", "growth_cm", "birthday_date", "activity_coefficient", "target_kg", "custom_protein_g",
                "custom_fat_g", "custom_carb_g", "water_goal_ml", "goal", "pace", "food_noise_index"):
        assert again["profile"][key] == original["profile"][key], key
    assert again["profile"]["kcal_per_day"] == original["profile"]["kcal_per_day"]
    plan = fresh.get("/api/plan").json()
    assert plan["goal"] == "lose" and plan["pace"] == "fast" and plan["kcal_per_day"] == original["profile"]["kcal_per_day"]


def test_roundtrip_restores_the_theme(roundtrip):
    """ARCHITECTURE.md: the export profile carries goal, pace and theme "so a restore keeps the plan"."""
    original, again, _, _ = roundtrip
    assert original["profile"]["theme"] == "light"
    assert again["profile"]["theme"] == "light"


def test_roundtrip_values_survive_exactly(roundtrip):
    _, again, _, _ = roundtrip
    food = {f["product"]: f for f in again["food_intake"]}
    assert food['Сирок "Дружба"']["sodium"] == 427.5 and food['Сирок "Дружба"']["saturated_fat"] == 5.4
    assert food["Кава з молоком"]["is_drink"] is True and food["Кава з молоком"]["approximate"] is True
    assert food["Салат 🥗"]["grams"] == 333.3
    assert [a["notes"] for a in again["activity_logs"]][0] == "ранкова пробіжка"
    assert again["body_measurements"][0]["hips"] == 99.5
    assert {d["date"]: d["total_ml"] for d in again["daily_water"]} == {"2026-11-24": 300 + 230, "2026-11-25": 500}


def test_importing_the_same_file_twice_adds_nothing(roundtrip):
    original, again, _, fresh = roundtrip
    second = fresh.post("/api/import", content=json.dumps(original), headers={"content-type": "application/json"}).json()
    assert second["imported"] == {}
    assert normalize(json.loads(fresh.get("/api/export").content)) == normalize(again)


def test_import_never_overwrites_existing_profile_values(client, make_client, user):
    setup_profile(client)
    exported = json.loads(client.get("/api/export").content)
    other = make_client()
    register(other, email="other@example.com")
    other.put("/api/profile", json={"growth_cm": 170, "sex": "female", "target_kg": 60})
    other.post("/api/import", content=json.dumps(exported), headers={"content-type": "application/json"})
    prof = other.get("/api/profile").json()
    assert prof["growth_cm"] == 170 and prof["sex"] == "female" and prof["target_kg"] == 60  # kept
    assert prof["activity_coefficient"] == 1.375 and prof["birthday_date"]  # empty ones were filled


def test_imported_rows_belong_to_the_importing_user_only(roundtrip, client):
    _, _, _, fresh = roundtrip
    me_source = client.get("/api/me").json()["id"]
    me_fresh = fresh.get("/api/me").json()["id"]
    assert me_source != me_fresh
    assert len(client.get("/api/memory").json()) == 2 and len(fresh.get("/api/memory").json()) == 2
    fresh.delete("/api/me")
    assert len(client.get("/api/memory").json()) == 2  # deleting the importer does not touch the source account


def test_import_accepts_only_calorize_exports(client, user):
    post = lambda body: client.post("/api/import", content=body, headers={"content-type": "application/json"})  # noqa: E731
    assert post(b"{}").status_code == 422
    assert post(json.dumps({"unrelated": 1}).encode()).status_code == 422
    assert post(b"null").status_code == 422
    assert post(json.dumps({"account": {}}).encode()).status_code == 200
    assert client.post("/api/import", files={"nofile": ("x", b"{}")}).status_code == 422


def test_import_skips_invalid_rows_and_reports_them(client, user):
    data = {
        "food_intake": [
            {"date": "2026-11-20", "meal": 1, "product": "Ok", "grams": 100, "calories": 50},
            {"date": "garbage", "meal": 1, "product": "Bad date"},
            {"date": "2026-11-20", "meal": 9, "product": "Bad meal"},
            {"date": "2026-11-20", "meal": 1, "product": 123},
        ],
        "weight_logs": [{"date": "2026-11-20", "kg": 80}, {"date": "2026-11-21", "kg": 5}, {"date": "x", "kg": 80}],
        "water_logs": [{"logged_at": "2026-11-20T10:00:00.000000Z", "ml": 250}, {"logged_at": "nope", "ml": 250},
                       {"logged_at": "2026-11-20T11:00:00Z", "ml": 0}],
        "activity_logs": [{"logged_at": "2026-11-20T10:00:00Z", "activity_type": "chess", "duration_minutes": 5}],
        "memory_facts": [{"fact": ""}, {"fact": "  "}, {"fact": 5}, {"fact": "ok"}],
        "peptide_logs": [{"logged_at": "2026-11-20T10:00:00Z", "drug": 5}, {"logged_at": "bad", "drug": "x"}],
        "products_created": [{"title": ""}, {"title": "Fine", "calories": 10}],
        "body_measurements": [{"date": "nope"}, {"date": "2026-11-20", "waist_navel": 80}],
    }
    r = client.post("/api/import", content=json.dumps(data), headers={"content-type": "application/json"}).json()
    assert r["imported"] == {"food_intake": 1, "weight_logs": 1, "water_logs": 1, "memory_facts": 1,
                             "products_created": 1, "body_measurements": 1}
    assert r["skipped"] == 3 + 2 + 2 + 1 + 3 + 2 + 1 + 1


def test_import_size_limit(client, user):
    big = b'{"food_intake": [], "pad": "' + b"x" * (20 * 1024 * 1024) + b'"}'
    assert client.post("/api/import", content=big, headers={"content-type": "application/json"}).status_code == 413


def test_import_localizes_water_and_activity_days_to_the_users_timezone(client, user):
    client.patch("/api/me", json={"timezone": "Europe/Kyiv"})
    data = {
        "account": {},
        "water_logs": [{"logged_at": "2026-11-20T22:30:00.000000Z", "ml": 200}],  # 00:30 on the 21st in Kyiv
        "activity_logs": [{"logged_at": "2026-11-20T22:30:00Z", "activity_type": "yoga", "duration_minutes": 20,
                           "kcal_burned": 40, "source": "weird-source"}],
    }
    client.post("/api/import", content=json.dumps(data), headers={"content-type": "application/json"})
    assert client.get("/api/water/2026-11-21").json()["water_ml"] == 200
    assert client.get("/api/water/2026-11-20").json()["water_ml"] == 0
    acts = client.get("/api/activities", params={"date": "2026-11-21"}).json()
    assert len(acts) == 1 and acts[0]["source"] == "manual"  # unknown sources are normalized


def test_backdated_water_and_activity_keep_their_day_through_a_roundtrip(client, make_client, user):
    make_water(client, day="2026-10-01", ml=300)
    make_activity(client, day="2026-10-02", activity_type="gym", minutes=20)
    exported = json.loads(client.get("/api/export").content)
    assert exported["water_logs"][0]["date"] == "2026-10-01" and exported["activity_logs"][0]["date"] == "2026-10-02"
    other = make_client()
    register(other, email="restore@example.com")
    other.post("/api/import", content=json.dumps(exported), headers={"content-type": "application/json"})
    assert other.get("/api/water/2026-10-01").json()["water_ml"] == 300
    assert len(other.get("/api/activities", params={"date": "2026-10-02"}).json()) == 1


def test_import_of_a_reference_export_without_our_date_keys_falls_back_to_logged_at(client, user):
    data = {"account": {}, "water_logs": [{"logged_at": "2026-10-05T09:00:00.000000Z", "ml": 150}]}
    client.post("/api/import", content=json.dumps(data), headers={"content-type": "application/json"})
    assert client.get("/api/water/2026-10-05").json()["water_ml"] == 150
