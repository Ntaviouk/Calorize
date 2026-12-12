"""Every Antonia tool: result, user-visible Action, `changed` tag, error handling, tenant isolation."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.ai.tools import HANDLERS, STRICT_UNION_LIMIT, TOOL_DEFS, TOOLS, Ctx, ToolError, execute_tool, gemini_declarations, to_gemini_schema, union_params
from app.db import SessionLocal
from app.models import FoodIntake, MemoryFact, User
from tests.conftest import register, setup_profile
from tests.factories import TODAY, make_entry, make_memory

TOMORROW = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()


@pytest.fixture()
def ctx(client, user):
    setup_profile(client)
    with SessionLocal() as db:
        yield Ctx(db, db.get(User, user["id"]))


def run(ctx, name, **args):
    return execute_tool(ctx, name, args)


def entry_args(**over):
    base = {"date": TODAY, "meal": 2, "product_id": None, "product": None, "grams": 100, "approximate": False,
            "calories": None, "proteins": None, "fats": None, "carbohydrates": None, "is_drink": None, "category": None}
    base.update(over)
    return base


# ----------------------------------------------------------------- definitions
def test_every_definition_has_exactly_one_handler():
    assert [t["name"] for t in TOOL_DEFS] == list(HANDLERS) and len(TOOL_DEFS) == 14
    assert [t["name"] for t in TOOLS] == [t["name"] for t in TOOL_DEFS]


def test_strict_schemas_require_every_property_and_forbid_extras():
    # numeric/string/array constraints are rejected by strict tool use ("properties ... not supported")
    unsupported = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
                   "minLength", "maxLength", "minItems", "maxItems"}

    def check(schema, where):
        assert not unsupported & set(schema), where
        if schema.get("type") == "object":
            assert schema["additionalProperties"] is False, where
            assert set(schema["required"]) == set(schema["properties"]), where
            for k, v in schema["properties"].items():
                check(v, f"{where}.{k}")
        if "items" in schema:
            check(schema["items"], f"{where}[]")
        for alt in schema.get("anyOf", []):
            check(alt, f"{where}|")

    for t in TOOL_DEFS:
        check(t["schema"], t["name"])


def test_strict_tools_stay_under_the_union_parameter_limit():
    # the API rejects the request when strict tools have more union-typed params than this in total
    assert sum(union_params(t["schema"]) for t in TOOL_DEFS if t["strict"]) <= STRICT_UNION_LIMIT


def test_only_the_last_tool_carries_the_cache_breakpoint():
    assert TOOLS[-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in t for t in TOOLS[:-1])


def test_to_gemini_schema_translations():
    s = {"type": "object", "additionalProperties": False, "required": ["a", "b"],
         "properties": {"a": {"anyOf": [{"type": "integer"}, {"type": "null"}], "description": "d"},
                        "b": {"type": "integer", "enum": [1, 2]}}}
    out = to_gemini_schema(s)
    assert out["properties"]["a"] == {"type": "integer", "nullable": True, "description": "d"}
    assert "enum" not in out["properties"]["b"] and out["required"] == ["b"]
    assert len(gemini_declarations()) == 14


# ----------------------------------------------------------------- search / create product
def test_search_products_by_name_and_barcode(ctx, client):
    res, err = run(ctx, "search_products", query="гречка")
    assert not err and res[0]["title"] == "Гречка варена" and set(res[0]["per100"]) == {"calories", "proteins", "fats", "carbohydrates"}
    assert len(res) <= 8
    own = client.post("/api/products", json={"title": "Тест-бар", "barcode": "4820123456789", "per100": {"calories": 400}}).json()
    res, err = run(ctx, "search_products", query="4820123456789")
    assert not err and [p["id"] for p in res] == [own["id"]]
    assert run(ctx, "search_products", query="4820123450000") == ([], False)
    assert ctx.actions == [] and ctx.changed == set()  # searching changes nothing


@pytest.mark.parametrize("query", ["", "   "])
def test_search_products_rejects_empty_queries(ctx, query):
    assert run(ctx, "search_products", query=query) == ("empty query", True)


def test_create_product_adds_card_and_tag(ctx, client):
    res, err = run(ctx, "create_product", title="Суп вершковий", category="prepared_meals", is_drink=False,
                   default_portion_g=300, calories=73, proteins=2.1, fats=3.3, carbohydrates=8.9, fiber=None,
                   sugar=None, sodium=None, saturated_fat=None)
    assert not err and res["title"] == "Суп вершковий" and res["per100"]["calories"] == 73
    assert ctx.actions == [{"type": "product_created", "label": "Суп вершковий"}] and ctx.changed == {"products"}
    mine = client.get("/api/products/mine").json()
    assert mine[0]["source"] == "ai" and mine[0]["is_mine"] and mine[0]["default_portion_g"] == 300


# ----------------------------------------------------------------- food entries
def test_add_food_entries_by_catalog_product(ctx, client):
    buck = client.get("/api/products/search", params={"q": "гречка"}).json()[0]
    res, err = run(ctx, "add_food_entries", entries=[entry_args(product_id=buck["id"], grams=200, approximate=True)])
    assert not err and res["added"][0]["calories"] == 220 and res["added"][0]["product"] == "Гречка варена"
    assert ctx.actions == [{"type": "food_added", "label": "Обід +1", "date": TODAY, "meal": 2, "count": 1}]
    assert ctx.changed == {"diary"}
    assert client.get(f"/api/diary/{TODAY}").json()["meals"]["2"][0]["approximate"] is True


def test_add_food_entries_manual_and_grouped_cards(ctx, client):
    items = [
        entry_args(product="Кава", calories=5, meal=1, is_drink=True, grams=200),
        entry_args(product="Круасан", calories=300, meal=1, grams=80),
        entry_args(product="Яблуко", calories=60, meal=4, grams=150, date=TOMORROW),
    ]
    res, err = run(ctx, "add_food_entries", entries=items)
    assert not err and len(res["added"]) == 3
    assert [(a["label"], a["count"], a["date"]) for a in ctx.actions] == [
        ("Сніданок +2", 2, TODAY), ("Перекус +1", 1, TOMORROW)]
    assert client.get(f"/api/diary/{TODAY}").json()["water"]["drinks_ml"] == 200


def test_cards_are_localized(ctx, client):
    ctx.locale = "en"
    run(ctx, "add_food_entries", entries=[entry_args(product="Tea", calories=1, meal=3)])
    run(ctx, "log_water", date=TODAY, ml=100)
    run(ctx, "log_weight", date=TODAY, kg=90.5)
    run(ctx, "log_activity", date=TODAY, activity_type="yoga", duration_minutes=30, kcal_burned=None)
    run(ctx, "log_measurements", date=TODAY, chest=100, weight_kg=None, **{f: None for f in (
        "waist_narrowest", "waist_navel", "belly_widest", "hips", "right_thigh", "left_thigh", "wrist", "neck", "biceps")})
    assert [a["label"] for a in ctx.actions] == ["Dinner +1", "+100 ml water", "90.5 kg", "Yoga · 30 min", "Measurements saved"]


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ([], "no entries"),
        ([entry_args(grams=0, product="x", calories=1)], "grams must be positive"),
        ([entry_args(grams=-5, product="x", calories=1)], "grams must be positive"),
        ([entry_args(product_id=99999999)], "not found"),
        ([entry_args(product=None, calories=10)], "both product name and calories are required"),
        ([entry_args(product="x", calories=None)], "both product name and calories are required"),
        ([entry_args(product="x", calories=1, date="28/11/2026")], "invalid date"),
        ([entry_args(product="x", calories=1, date=None)], "invalid date"),
    ],
)
def test_add_food_entries_errors_roll_back_everything(ctx, client, entries, message):
    good = entry_args(product="Добре", calories=10)
    res, err = run(ctx, "add_food_entries", entries=[good, *entries] if entries else entries)
    assert err and message in res
    assert ctx.actions == [] and ctx.changed == set()
    assert client.get(f"/api/diary/{TODAY}").json()["totals"]["calories"] == 0  # the valid first item was rolled back too


def test_add_food_entries_cannot_use_another_users_private_product(ctx, client, make_client):
    other = make_client()
    register(other, email="o@example.com")
    private = other.post("/api/products", json={"title": "Чужий", "per100": {"calories": 100}}).json()
    res, err = run(ctx, "add_food_entries", entries=[entry_args(product_id=private["id"])])
    assert err and "not found" in res


def test_update_food_entry_rescales_and_reports(ctx, client):
    e = make_entry(client, grams=100, calories=200, proteins=10)
    res, err = run(ctx, "update_food_entry", id=e["id"], grams=50, meal=3)
    assert not err and res["calories"] == 100 and res["proteins"] == 5 and res["meal"] == 3
    assert ctx.actions == [{"type": "food_updated", "label": "Яблуко", "date": TODAY, "meal": 3}]
    assert ctx.changed == {"diary"}
    res, err = run(ctx, "update_food_entry", id=e["id"], grams=None, meal=None)  # no-op update is fine
    assert not err and res["grams"] == 50


def test_delete_food_entry_and_missing_entry(ctx, client):
    e = make_entry(client)
    res, err = run(ctx, "delete_food_entry", id=e["id"])
    assert (res, err) == ({"deleted": e["id"]}, False)
    assert ctx.actions[0]["type"] == "food_deleted" and ctx.actions[0]["label"] == "Яблуко"
    assert client.get(f"/api/diary/{TODAY}").json()["meals"]["1"] == []
    for name, args in (("delete_food_entry", {"id": e["id"]}), ("update_food_entry", {"id": e["id"], "grams": 5, "meal": None})):
        res, err = run(ctx, name, **args)
        assert err and res == "entry not found"
    assert len(ctx.actions) == 1  # failures add no card


def test_entries_of_other_users_are_not_reachable(ctx, make_client):
    other = make_client()
    register(other, email="o2@example.com")
    foreign = make_entry(other, product="Чуже")
    for name, args in (("delete_food_entry", {"id": foreign["id"]}),
                       ("update_food_entry", {"id": foreign["id"], "grams": 1, "meal": None})):
        assert run(ctx, name, **args) == ("entry not found", True)
    assert other.get(f"/api/diary/{TODAY}").json()["meals"]["1"][0]["grams"] == 100


# ----------------------------------------------------------------- read tools
def test_get_diary_is_compact_and_has_no_side_effects(ctx, client):
    make_entry(client, calories=111, product="Груша")
    res, err = run(ctx, "get_diary", date=TODAY)
    assert not err and res["totals"]["calories"] == 111 and res["goal"]["kcal"] == 2362
    entry = res["meals"]["1"][0]
    assert entry["product"] == "Груша" and "category" not in entry and "sodium" not in entry
    assert ctx.actions == [] and ctx.changed == set()
    assert run(ctx, "get_diary", date="tomorrow")[1] is True


@pytest.mark.parametrize(("days", "length"), [(1, 1), (7, 7), (90, 90), (500, 90), (0, 1), (-3, 1)])
def test_get_stats_clamps_the_range(ctx, days, length):
    res, err = run(ctx, "get_stats", days=days)
    assert not err and len(res["days"]) == length


def test_get_profile_and_plan(ctx):
    res, err = run(ctx, "get_profile_and_plan")
    assert not err and res["profile"]["sex"] == "male" and res["profile"]["current_weight_kg"] == 94
    assert isinstance(res["profile"]["birthday_date"], str)
    assert res["plan"]["kcal_per_day"] == 2362 and res["plan"]["bmi_category"] == "over"
    assert ctx.actions == []


# ----------------------------------------------------------------- water / weight / activity / measurements / memory
@pytest.mark.parametrize("ml", [0, -1, 10001])
def test_log_water_range(ctx, ml):
    assert run(ctx, "log_water", date=TODAY, ml=ml) == ("ml out of range", True)
    assert ctx.actions == []


def test_log_water_ok(ctx, client):
    res, err = run(ctx, "log_water", date=TODAY, ml=10000)
    assert not err and res["water_ml"] == 10000 and ctx.changed == {"water"}
    assert ctx.actions == [{"type": "water_added", "label": "+10000 мл води", "date": TODAY}]


@pytest.mark.parametrize("kg", [20, 400, 5, -80])
def test_log_weight_range(ctx, kg):
    assert run(ctx, "log_weight", date=TODAY, kg=kg) == ("kg out of range", True)


def test_log_weight_marks_source_ai_and_recomputes_the_plan(ctx, client):
    before = client.get("/api/plan").json()["kcal_per_day"]
    res, err = run(ctx, "log_weight", date=TODAY, kg=80)
    assert not err and ctx.changed == {"weight", "profile"} and ctx.actions[0]["label"] == "80 кг"
    assert client.get("/api/weight").json()[-1] == {"date": TODAY, "kg": 80, "source": "ai"}
    assert client.get("/api/plan").json()["kcal_per_day"] < before


def test_log_activity_calculated_manual_and_invalid(ctx, client):
    res, err = run(ctx, "log_activity", date=TODAY, activity_type="running", duration_minutes=30, kcal_burned=None)
    assert not err and res["kcal_burned"] == 484 and res["source"] == "ai"  # source "ai", kcal computed from weight
    res, err = run(ctx, "log_activity", date=TODAY, activity_type="yoga", duration_minutes=10, kcal_burned=33)
    assert res["kcal_burned"] == 33
    assert ctx.changed == {"activities"} and ctx.actions[0]["label"] == "Біг · 30 хв"
    assert run(ctx, "log_activity", date=TODAY, activity_type="running", duration_minutes=0, kcal_burned=None) == ("duration out of range", True)
    assert run(ctx, "log_activity", date=TODAY, activity_type="running", duration_minutes=1441, kcal_burned=None)[1] is True
    res, err = run(ctx, "log_activity", date=TODAY, activity_type="chess", duration_minutes=5, kcal_burned=None)
    assert err and "unknown_activity_type" in str(res) or err
    assert len(ctx.actions) == 2


def test_log_measurements(ctx, client):
    nones = {f: None for f in ("chest", "waist_narrowest", "waist_navel", "belly_widest", "hips", "right_thigh",
                               "left_thigh", "wrist", "neck", "biceps")}
    assert run(ctx, "log_measurements", date=TODAY, weight_kg=None, **nones) == ("no values given", True)
    res, err = run(ctx, "log_measurements", date=TODAY, weight_kg=None, **{**nones, "waist_navel": 88})
    assert not err and res["waist_navel"] == 88 and ctx.changed == {"profile"}
    res, err = run(ctx, "log_measurements", date=TODAY, weight_kg=91, **nones)  # weight alone is enough
    assert not err and ctx.changed == {"profile", "weight"}
    assert client.get("/api/weight").json()[-1]["kg"] == 91


def test_memory_tools(ctx, client):
    res, err = run(ctx, "save_memory_fact", fact="  Не їсть глютен  ")
    assert not err and res["fact"] == "Не їсть глютен" and ctx.changed == {"memory"}
    assert ctx.actions == [{"type": "memory_saved", "label": "Не їсть глютен"}]
    assert run(ctx, "save_memory_fact", fact="   ") == ("empty fact", True)
    long, _ = run(ctx, "save_memory_fact", fact="я" * 900)
    assert len(long["fact"]) == 500
    res, err = run(ctx, "delete_memory_fact", id=res["id"])
    assert (res, err) == ({"deleted": 1}, False) and len(ctx.actions) == 2  # deleting shows no card
    assert run(ctx, "delete_memory_fact", id=1) == ("fact not found", True)


def test_memory_of_other_users_is_not_reachable(ctx, make_client):
    other = make_client()
    register(other, email="o3@example.com")
    fact = make_memory(other, "секрет")
    assert run(ctx, "delete_memory_fact", id=fact["id"]) == ("fact not found", True)
    assert other.get("/api/memory").json()[0]["fact"] == "секрет"


# ----------------------------------------------------------------- executor
def test_unknown_tool(ctx):
    assert run(ctx, "drop_database") == ("unknown tool drop_database", True)


def test_unexpected_exceptions_are_reported_not_raised(ctx):
    res, err = execute_tool(ctx, "log_water", {"date": TODAY})  # "ml" missing -> KeyError inside the handler
    assert err is True and "KeyError" in res
    res, err = execute_tool(ctx, "get_stats", {"days": "many"})
    assert err is True and "ValueError" in res
    assert ctx.actions == [] and ctx.changed == set()


def test_failed_tool_discards_only_its_own_card(ctx):
    run(ctx, "log_water", date=TODAY, ml=100)
    run(ctx, "log_water", date=TODAY, ml=-1)
    assert [a["type"] for a in ctx.actions] == ["water_added"]


def test_tool_error_class_is_the_documented_failure_channel():
    assert issubclass(ToolError, Exception)
    with SessionLocal() as db, pytest.raises(ToolError):
        HANDLERS["search_products"](Ctx(db, User(name="x", email="x@x.x")), {"query": ""})


def test_nothing_is_written_for_a_user_without_rows(ctx):
    with SessionLocal() as db:
        assert db.scalars(select(FoodIntake)).first() is None and db.scalars(select(MemoryFact)).first() is None
