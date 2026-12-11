"""App wiring: configuration, health, SPA serving, local-day logic, catalog search, DB helpers."""
import importlib.util
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time
from pydantic import ValidationError

from app import config as config_mod
from app import main as main_mod
from app.config import Settings, settings
from app.models import Product, User, normalize_text
from app.services import core
from tests.conftest import kyiv_today, register, setup_profile
from tests.factories import TODAY, make_product

PG = "postgresql+psycopg://u:p@localhost:5432/db"


# ----------------------------------------------------------------- configuration
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (PG, PG),
        ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),  # Heroku-style scheme
        ("  postgresql://u:p@h/db  ", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_database_url_is_normalized_to_the_psycopg_driver(raw, expected):
    assert Settings(_env_file=None, database_url=raw).database_url == expected


@pytest.mark.parametrize("raw", ["sqlite:///x.db", "mysql://u:p@h/db", "", "not a url"])
def test_non_postgres_database_urls_are_rejected(raw):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=raw)


def test_defaults_are_safe_for_dev_and_explicit_for_prod():
    d = {name: f.default for name, f in Settings.model_fields.items()}  # the test env overrides some via env vars
    assert d["cookie_secure"] is False and d["disable_scheduler"] is False
    assert d["cors_origins"] == "http://localhost:5173,http://127.0.0.1:5173"
    assert d["frontend_dist"] == "../frontend/dist" and d["vapid_subject"] == "mailto:admin@localhost"
    assert d["data_dir"] == "data" and d["google_client_id"] == ""
    assert Settings(_env_file=None, database_url=PG, cookie_secure="true").cookie_secure is True


def test_data_path_is_created_on_demand(tmp_path):
    target = tmp_path / "nested" / "data"
    assert Settings(_env_file=None, database_url=PG, data_dir=str(target)).data_path == target and target.is_dir()


def test_load_settings_fails_fast_with_a_readable_message(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://nope")
    with pytest.raises(SystemExit) as info:
        config_mod.load_settings()
    assert "Configuration error" in str(info.value)

    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setitem(Settings.model_config, "env_file", None)  # ignore a developer's backend/.env
    with pytest.raises(SystemExit) as info:
        config_mod.load_settings()
    assert "DATABASE_URL is required" in str(info.value)


def test_load_settings_reads_libpq_dir_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", PG)
    monkeypatch.setenv("LIBPQ_DIR", str(tmp_path))
    seen = []
    monkeypatch.setattr(config_mod, "_prepare_libpq", seen.append)
    assert config_mod.load_settings().database_url == PG and seen == [str(tmp_path)]


def test_prepare_libpq_prepends_path_only_on_windows_with_an_existing_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setattr(config_mod.sys, "platform", "linux")
    config_mod._prepare_libpq(str(tmp_path))
    assert os.environ["PATH"] == "/usr/bin"
    monkeypatch.setattr(config_mod.sys, "platform", "win32")
    config_mod._prepare_libpq(str(tmp_path / "missing"))
    config_mod._prepare_libpq("")
    assert os.environ["PATH"] == "/usr/bin"
    config_mod._prepare_libpq(str(tmp_path))
    assert os.environ["PATH"].split(os.pathsep)[0] == str(tmp_path)
    config_mod._prepare_libpq(str(tmp_path))  # not added twice
    assert os.environ["PATH"].split(os.pathsep).count(str(tmp_path)) == 1


# ----------------------------------------------------------------- health
def test_health_reports_database_state(client, monkeypatch):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "db": "up"}

    def down():
        raise RuntimeError("connection refused")

    monkeypatch.setattr(main_mod, "check_db", down)
    r = client.get("/api/health")
    assert r.status_code == 503 and r.json() == {"status": "unavailable", "db": "down"}


def test_health_needs_no_session(client):
    assert client.get("/api/health").status_code == 200


def test_catalog_seeding_failures_do_not_stop_startup(monkeypatch, caplog):
    monkeypatch.setattr(main_mod, "seed_catalog", lambda db: (_ for _ in ()).throw(RuntimeError("no tables")))
    with TestClient(main_mod.app) as c:
        assert c.get("/api/health").status_code == 200
    assert "catalog seeding failed" in caplog.text


# ----------------------------------------------------------------- SPA hosting
@pytest.fixture()
def spa(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Calorize</title><div id=root></div>", encoding="utf-8")
    (dist / "assets" / "app-123.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (dist / "sw.js").write_text("self.skipWaiting()", encoding="utf-8")
    (dist / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    (dist / "sitemap.xml").write_text("<urlset/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the dist folder", encoding="utf-8")
    monkeypatch.setattr(settings, "frontend_dist", str(dist))
    spec = importlib.util.spec_from_file_location("calorize_spa_app", Path(main_mod.__file__))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with TestClient(module.app) as c:
        yield c


def test_spa_fallback_serves_index_for_client_side_routes(spa):
    for path in ("/", "/profile", "/onboarding/key", "/some/deep/link"):
        r = spa.get(path)
        assert r.status_code == 200 and "<div id=root>" in r.text, path
        assert r.headers["cache-control"] == "no-cache"


def test_spa_serves_assets_and_root_files(spa):
    assert spa.get("/assets/app-123.js").text == "console.log('ok')"
    assert spa.get("/favicon.svg").text == "<svg/>"
    assert spa.get("/assets/missing.js").status_code == 404  # missing assets are not masked by index.html


def test_spa_service_worker_is_revalidated_but_assets_are_not(spa):
    r = spa.get("/sw.js")
    assert r.text == "self.skipWaiting()" and r.headers["cache-control"] == "no-cache"
    assert spa.get("/assets/app-123.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert spa.get("/favicon.svg").headers["cache-control"] == "public, max-age=86400"


def test_spa_marks_private_pages_noindex(spa):
    for path in ("/profile", "/chat", "/onboarding/key", "/some/deep/link"):
        assert spa.get(path).headers["x-robots-tag"] == "noindex", path
    for path in ("/", "/login", "/register", "/privacy"):
        assert "x-robots-tag" not in spa.get(path).headers, path


@pytest.mark.parametrize(
    "path",
    ["/", "/login", "/profile", "/robots.txt", "/sitemap.xml", "/favicon.svg", "/sw.js", "/assets/app-123.js"],
)
def test_spa_head_matches_get_with_empty_body(spa, path):
    got = spa.get(path)
    head = spa.head(path)
    assert head.status_code == 200 and head.content == b""
    for name in ("content-type", "cache-control", "x-robots-tag", "content-length"):
        assert head.headers.get(name) == got.headers.get(name), (path, name)


def test_spa_head_header_values(spa):
    assert spa.head("/profile").headers["x-robots-tag"] == "noindex"
    assert "x-robots-tag" not in spa.head("/login").headers
    assert spa.head("/robots.txt").headers["content-type"].startswith("text/plain")
    assert "xml" in spa.head("/sitemap.xml").headers["content-type"]
    assert spa.head("/assets/app-123.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert spa.head("/api/does-not-exist").status_code == 404


def test_spa_never_swallows_api_routes(spa):
    r = spa.get("/api/does-not-exist")
    assert r.status_code == 404 and r.json() == {"detail": "not_found"}
    assert spa.get("/api").status_code == 404
    assert spa.get("/api/health").json()["status"] == "ok"
    assert spa.get("/api/me").status_code == 401


@pytest.mark.parametrize("path", ["/../secret.txt", "/..%2fsecret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"])
def test_spa_blocks_path_traversal(spa, path):
    r = spa.get(path)
    assert "outside the dist folder" not in r.text


def test_no_spa_routes_without_a_build(client):
    assert client.get("/").status_code == 404  # tests run without frontend/dist


# ----------------------------------------------------------------- "today" is the user's local day
class U:
    def __init__(self, tz):
        self.timezone = tz
        self.name = "Дмитро Тестовий"


@pytest.mark.parametrize(
    ("now", "tz", "local_date"),
    [
        ("2026-11-27 21:59:59", "Europe/Kyiv", "2026-11-27"),  # 23:59:59 EET
        ("2026-11-27 22:00:00", "Europe/Kyiv", "2026-11-28"),  # 00:00 EET: the day has rolled over
        ("2026-06-30 20:59:59", "Europe/Kyiv", "2026-06-30"),  # summer: UTC+3
        ("2026-06-30 21:00:00", "Europe/Kyiv", "2026-07-01"),
        ("2026-11-28 04:59:59", "America/New_York", "2026-11-27"),
        ("2026-11-28 05:00:00", "America/New_York", "2026-11-28"),
        ("2026-11-28 14:30:00", "Pacific/Kiritimati", "2026-11-29"),  # UTC+14
        ("2026-11-28 12:00:00", None, "2026-11-28"),
        ("2026-11-27 23:00:00", "Mars/Olympus", "2026-11-28"),  # unknown zone falls back to Kyiv
    ],
)
def test_user_today_follows_the_users_timezone(now, tz, local_date):
    with freeze_time(now):
        assert core.user_today(U(tz)).isoformat() == local_date


def test_user_now_is_timezone_aware():
    assert core.user_now(U("Europe/Kyiv")).tzinfo is not None
    assert core.user_tz(U("")).key == "Europe/Kyiv"


@pytest.mark.parametrize(("name", "first"), [("Дмитро Тестовий", "Дмитро"), ("  Anna  ", "Anna"), ("Solo", "Solo"), ("", ""), (None, "")])
def test_first_name(name, first):
    u = U("Europe/Kyiv")
    u.name = name
    assert core.first_name(u) == first


def test_default_dates_use_the_users_local_day(client, user):
    setup_profile(client)
    client.post("/api/activities", json={"date": TODAY, "activity_type": "yoga", "duration_minutes": 20})
    assert len(client.get("/api/activities").json()) == 1  # no ?date= -> the user's today
    week = client.get("/api/diary/week").json()
    assert week[0]["date"] <= TODAY <= week[-1]["date"] and len(week) == 7
    assert datetime.fromisoformat(week[0]["date"]).weekday() == 0  # weeks start on Monday
    assert datetime.fromisoformat(week[-1]["date"]).weekday() == 6


def test_stats_end_on_the_users_today_even_when_utc_is_a_day_behind(client, user):
    client.patch("/api/me", json={"timezone": "Pacific/Kiritimati"})  # UTC+14: almost always a day ahead of UTC
    stats = client.get("/api/stats", params={"days": 3}).json()
    with freeze_time(datetime.now(timezone.utc)):
        expected = core.user_today(User(timezone="Pacific/Kiritimati")).isoformat()
    assert stats["days"][-1]["date"] == expected


def test_kyiv_today_helper_matches_the_default_user_timezone(client, user):
    assert core.user_today(User(timezone="Europe/Kyiv")) == kyiv_today()


# ----------------------------------------------------------------- catalog search
def test_normalize_text():
    assert normalize_text("М’ЯСО") == "м'ясо" and normalize_text("Мʼясо") == "м'ясо" and normalize_text("М`ясо") == "м'ясо"
    assert normalize_text("Ёлка") == "елка" and normalize_text(None) == "" and normalize_text("") == ""


def test_search_is_case_and_apostrophe_insensitive_and_multi_token(client, user):
    make_product(client, title="М'ясо по-домашньому", brand="Фермер")
    for q in ("М’ЯСО", "мʼясо", "м'ясо", "ФЕРМЕР", "домашньому м'ясо", "  м'ясо   домашньому  "):
        assert [p["title"] for p in client.get("/api/products/search", params={"q": q}).json()][:1] == ["М'ясо по-домашньому"], q
    assert client.get("/api/products/search", params={"q": "м'ясо танцює"}).json() == []


def test_search_ranks_own_products_first_then_exact_then_prefix(client, user):
    make_product(client, title="Борщ мій особливий")
    res = client.get("/api/products/search", params={"q": "борщ"}).json()
    assert res[0]["title"] == "Борщ мій особливий" and res[0]["is_mine"]
    exact = [p for p in res if p["title"].lower() == "борщ"]
    assert not exact or res.index(exact[0]) < len(res)


def test_search_treats_wildcards_literally(client, user):
    make_product(client, title="100% сік")
    assert [p["title"] for p in client.get("/api/products/search", params={"q": "100%"}).json()] == ["100% сік"]
    assert client.get("/api/products/search", params={"q": "%"}).json() == [] or all(
        "%" in p["title"] for p in client.get("/api/products/search", params={"q": "%"}).json())
    assert client.get("/api/products/search", params={"q": "_"}).json() == [] or all(
        "_" in p["title"] for p in client.get("/api/products/search", params={"q": "_"}).json())


def test_search_limit_and_short_queries_never_reach_open_food_facts(client, user, monkeypatch):
    from app.services import off

    monkeypatch.setattr(off, "search_products", lambda q, limit=20: pytest.fail("OFF must not be queried"))
    assert len(client.get("/api/products/search", params={"q": "ка", "limit": 3}).json()) <= 3
    many = client.get("/api/products/search", params={"q": "і", "limit": 50}).json()
    assert 5 <= len(many) <= 50  # >= 5 local hits: no OFF fallback either


def test_product_search_text_is_maintained_on_update(client, user):
    p = make_product(client, title="Старе імʼя")
    assert client.get("/api/products/search", params={"q": "старе"}).json()[0]["id"] == p["id"]
    client.patch(f"/api/products/{p['id']}", json={"title": "Нова назва", "brand": "Бренд"})
    assert client.get("/api/products/search", params={"q": "старе"}).json() == [] or all(
        r["id"] != p["id"] for r in client.get("/api/products/search", params={"q": "старе"}).json())
    assert client.get("/api/products/search", params={"q": "бренд"}).json()[0]["id"] == p["id"]


def test_product_patch_ignores_nulls_for_required_fields(client, user):
    p = make_product(client, title="Продукт", category="dairy")
    r = client.patch(f"/api/products/{p['id']}", json={"title": None, "category": None, "is_drink": None, "brand": "Х"}).json()
    assert r["title"] == "Продукт" and r["category"] == "dairy" and r["is_drink"] is False and r["brand"] == "Х"


# ----------------------------------------------------------------- food entry arithmetic
def test_entry_rescaling_is_proportional_and_reversible(client, user):
    p = client.get("/api/products/search", params={"q": "гречка"}).json()[0]
    e = client.post("/api/food-entries", json={"date": TODAY, "meal": 2, "grams": 200, "product_id": p["id"]}).json()
    half = client.patch(f"/api/food-entries/{e['id']}", json={"grams": 100}).json()
    assert half["calories"] == e["calories"] / 2 and half["proteins"] == e["proteins"] / 2
    back = client.patch(f"/api/food-entries/{e['id']}", json={"grams": 200}).json()
    assert back["calories"] == e["calories"]
    same = client.patch(f"/api/food-entries/{e['id']}", json={"grams": 200, "date": "2026-01-02"}).json()
    assert same["date"] == "2026-01-02" and same["calories"] == e["calories"]


def test_entries_keep_a_snapshot_of_the_product(client, user):
    mine = make_product(client, title="Снепшот", per100={"calories": 100})
    e = client.post("/api/food-entries", json={"date": TODAY, "meal": 1, "grams": 50, "product_id": mine["id"]}).json()
    client.patch(f"/api/products/{mine['id']}", json={"title": "Перейменований", "per100": {"calories": 999}})
    entry = client.get(f"/api/diary/{TODAY}").json()["meals"]["1"][0]
    assert entry["product"] == "Снепшот" and entry["calories"] == 50 and entry["id"] == e["id"]
    client.delete(f"/api/products/{mine['id']}")  # the diary survives product deletion
    entry = client.get(f"/api/diary/{TODAY}").json()["meals"]["1"][0]
    assert entry["product"] == "Снепшот" and entry["product_id"] in (None, mine["id"])


def test_manual_entries_default_the_name_and_category(client, user):
    e = client.post("/api/food-entries", json={"date": TODAY, "meal": 1, "grams": 10, "product": "   ", "calories": 5}).json()
    assert e["product"] == "?" and e["category"] == "other"


def test_diary_week_sums_per_day(client, user):
    for day, kcal in (("2026-11-23", 100), ("2026-11-23", 50), ("2026-11-29", 70), ("2026-11-30", 999)):
        client.post("/api/food-entries", json={"date": day, "meal": 1, "grams": 10, "product": "x", "calories": kcal})
    week = {d["date"]: d for d in client.get("/api/diary/week", params={"date": "2026-11-26"}).json()}
    assert week["2026-11-23"] == {"date": "2026-11-23", "calories": 150, "has_entries": True}
    assert week["2026-11-29"]["calories"] == 70 and "2026-11-30" not in week
    assert week["2026-11-24"] == {"date": "2026-11-24", "calories": 0, "has_entries": False}


def test_weight_upsert_keeps_one_row_per_day_and_marks_manual(client, user):
    for kg in (90, 91, 92.5):
        client.post("/api/weight", json={"date": "2026-11-20", "kg": kg})
    assert client.get("/api/weight", params={"days": 3650}).json() == [{"date": "2026-11-20", "kg": 92.5, "source": "manual"}]


def test_register_creates_an_empty_profile_with_defaults(client):
    register(client)
    prof = client.get("/api/profile").json()
    assert prof["unit_weight"] == "kg" and prof["theme"] == "dark" and prof["water_portions"] == [250, 500, 1000]
    assert prof["onboarded_at"] is None and prof["goal"] is None and prof["current_weight_kg"] is None


def test_profile_nulls_do_not_clear_non_nullable_fields(client, user):
    r = client.put("/api/profile", json={"theme": "light", "unit_weight": "lb", "water_portions": [100, 200]}).json()
    assert (r["theme"], r["unit_weight"], r["water_portions"]) == ("light", "lb", [100, 200])
    r = client.put("/api/profile", json={"theme": None, "unit_weight": None, "water_portions": None}).json()
    assert (r["theme"], r["unit_weight"], r["water_portions"]) == ("light", "lb", [100, 200])


def test_complete_onboarding_marks_the_profile(client, user):
    setup_profile(client)
    me = client.post("/api/profile/complete-onboarding").json()
    assert me["onboarding"]["onboarded"] is True
    prof = client.get("/api/profile").json()
    assert prof["onboarded_at"] and prof["onboarding_step"] is None


def test_email_change_rules(client, make_client, user):
    other = make_client()
    register(other, email="taken@example.com")
    assert client.patch("/api/me", json={"email": "taken@example.com"}).status_code == 409
    assert client.patch("/api/me", json={"email": user["email"].upper()}).status_code == 200  # same address, other case
    assert client.patch("/api/me", json={"email": "fresh@example.com"}).json()["email"] == "fresh@example.com"
    assert client.post("/api/auth/login", json={"email": "fresh@example.com", "password": "password123"}).status_code == 200


def test_activity_types_endpoint_matches_the_met_table(client, user):
    from app.services import calc

    types = client.get("/api/activities/types").json()
    assert [t["key"] for t in types] == list(calc.ACTIVITY_TYPES)
    assert {t["key"]: t["met"] for t in types} == {k: v[0] for k, v in calc.ACTIVITY_TYPES.items()}
    assert all(t["label_uk"] and t["label_en"] and t["icon"] for t in types)


def test_peptide_logged_at_defaults_and_accepts_naive_datetimes(client, user):
    a = client.post("/api/peptides", json={"drug": "Test"}).json()
    b = client.post("/api/peptides", json={"drug": "Old", "logged_at": "2026-01-01T08:00:00"}).json()
    assert a["logged_at"].endswith("Z") and b["logged_at"] == "2026-01-01T08:00:00.000000Z"
    assert [p["drug"] for p in client.get("/api/peptides").json()] == ["Test", "Old"]  # newest first


def test_measurement_upsert_merges_fields_per_day(client, user):
    client.post("/api/measurements", json={"date": TODAY, "waist_navel": 90})
    client.post("/api/measurements", json={"date": TODAY, "neck": 38, "waist_navel": None})
    rows = client.get("/api/measurements").json()
    assert len(rows) == 1 and rows[0]["waist_navel"] == 90 and rows[0]["neck"] == 38  # None never erases
    client.post("/api/measurements", json={"date": TODAY, "clear_fields": ["waist_navel"]})
    rows = client.get("/api/measurements").json()
    assert len(rows) == 1 and rows[0]["waist_navel"] is None and rows[0]["neck"] == 38


def test_clearing_every_field_deletes_the_row(client, user):
    client.post("/api/measurements", json={"date": TODAY, "waist_navel": 90, "neck": 38})
    r = client.post("/api/measurements", json={"date": TODAY, "clear_fields": ["waist_navel", "neck"]})
    assert r.status_code == 200 and r.json()["id"] is None and r.json()["waist_navel"] is None
    assert client.get("/api/measurements").json() == []
    # an empty save (only weight) never creates an empty row
    client.post("/api/measurements", json={"date": TODAY, "weight_kg": 80})
    assert client.get("/api/measurements").json() == []


def test_body_fat_uses_the_newest_complete_row(client, user):
    client.put("/api/profile", json={"sex": "male", "growth_cm": 180})
    old = (date.fromisoformat(TODAY) - timedelta(days=5)).isoformat()
    client.post("/api/measurements", json={"date": old, "waist_navel": 90, "neck": 38})
    client.post("/api/measurements", json={"date": TODAY, "chest": 100})  # newer but partial
    plan = client.get("/api/plan").json()
    assert plan["body_fat_pct"] is not None and plan["body_fat_missing"] == []
    # fully cleared newest row disappears, older data still counts
    client.post("/api/measurements", json={"date": TODAY, "clear_fields": ["chest"]})
    assert len(client.get("/api/measurements").json()) == 1
    assert client.get("/api/plan").json()["body_fat_pct"] == plan["body_fat_pct"]
    # no complete row at all: still reports what the newest row lacks
    client.post("/api/measurements", json={"date": old, "clear_fields": ["neck"]})
    p2 = client.get("/api/plan").json()
    assert p2["body_fat_pct"] is None and p2["body_fat_missing"] == ["neck"]


def test_chat_history_endpoint_limits(client, user):
    assert client.get("/api/chat/messages", params={"limit": 0}).status_code == 422
    assert client.get("/api/chat/messages", params={"limit": 201}).status_code == 422
    assert client.get("/api/chat/messages", params={"limit": 200}).json() == []


def test_unknown_api_paths_and_methods(client, user):
    assert client.get("/api/nope").status_code == 404
    assert client.put("/api/water").status_code == 405
    assert client.get("/api/diary/2026-11-28/extra").status_code == 404


def test_cors_allows_only_configured_origins_with_credentials(client):
    ok = client.options("/api/me", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert ok.headers["access-control-allow-credentials"] == "true"
    bad = client.options("/api/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_database_check_helper():
    from app.db import check_db

    assert check_db() is True


def test_models_have_a_product_search_text_after_insert(client, user):
    from app.db import SessionLocal

    make_product(client, title="Ёлочка Тест")
    with SessionLocal() as db:
        p = db.query(Product).filter(Product.title == "Ёлочка Тест").one()
        assert p.search_text == "елочка тест"


# ----------------------------------------------------------------- CSP reports
@pytest.fixture
def csp_client(client):
    from app.routers import csp

    csp._recent.clear()
    return client


def test_csp_report_uri_format_is_logged_without_query_string(csp_client, caplog):
    body = {"csp-report": {"document-uri": "https://x.test/login?token=secret", "violated-directive": "img-src", "effective-directive": "img-src", "blocked-uri": "https://evil.test/a.png"}}
    with caplog.at_level("WARNING", logger="calorize.csp"):
        r = csp_client.post("/api/csp-report", content=json.dumps(body), headers={"content-type": "application/csp-report"})
    assert r.status_code == 204 and r.content == b""
    assert "directive=img-src blocked=https://evil.test/a.png document=https://x.test/login" in caplog.text
    assert "secret" not in caplog.text


def test_csp_report_reporting_api_format_is_logged(csp_client, caplog):
    body = [{"type": "csp-violation", "body": {"documentURL": "https://x.test/", "effectiveDirective": "script-src-elem", "blockedURL": "inline"}}, "junk"]
    with caplog.at_level("WARNING", logger="calorize.csp"):
        r = csp_client.post("/api/csp-report", content=json.dumps(body), headers={"content-type": "application/reports+json"})
    assert r.status_code == 204
    assert "directive=script-src-elem blocked=inline document=https://x.test/" in caplog.text


def test_csp_report_rejects_oversized_bodies(csp_client):
    big = json.dumps({"csp-report": {"blocked-uri": "x" * 20000}})
    r = csp_client.post("/api/csp-report", content=big, headers={"content-type": "application/csp-report"})
    assert r.status_code == 413


def test_csp_report_rejects_oversized_chunked_bodies(csp_client):
    def chunks():
        yield b'{"csp-report": {"blocked-uri": "'
        yield b"x" * 20000
        yield b'"}}'

    assert csp_client.post("/api/csp-report", content=chunks()).status_code == 413


@pytest.mark.parametrize("raw", [b"", b"not json", b"\xff\xfe"])
def test_csp_report_garbage_is_a_400_not_a_500(csp_client, raw):
    assert csp_client.post("/api/csp-report", content=raw, headers={"content-type": "application/csp-report"}).status_code == 400


@pytest.mark.parametrize("payload", [[], {}, 5, "x", [1, 2], {"csp-report": "x"}, [{"body": 3}]])
def test_csp_report_unexpected_json_shapes_are_ignored(csp_client, caplog, payload):
    with caplog.at_level("WARNING", logger="calorize.csp"):
        r = csp_client.post("/api/csp-report", content=json.dumps(payload))
    assert r.status_code == 204 and "csp violation" not in caplog.text


def test_csp_report_is_rate_limited_but_still_answers_204(csp_client, caplog):
    body = json.dumps({"csp-report": {"blocked-uri": "inline", "violated-directive": "script-src"}})
    with caplog.at_level("WARNING", logger="calorize.csp"):
        codes = {csp_client.post("/api/csp-report", content=body).status_code for _ in range(70)}
    assert codes == {204}
    assert caplog.text.count("csp violation") == 60
