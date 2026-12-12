"""Antonia's tools: strict JSON-schema definitions + executors that act on the user's own data."""
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.ai.prompt import meal_name
from app.models import MEASUREMENT_FIELDS, FoodIntake, MemoryFact, User
from app.services import calc, catalog, core
from app.services.core import CATEGORIES

# ----------------------------------------------------------------- schema helpers
STR = {"type": "string"}
NUM = {"type": "number"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
MEAL = {"type": "integer", "enum": [1, 2, 3, 4], "description": "1 breakfast, 2 lunch, 3 dinner, 4 snack"}
DATE = {"type": "string", "description": "Local date YYYY-MM-DD"}


def nullable(s: dict) -> dict:
    return {"anyOf": [s, {"type": "null"}]}


def obj(props: dict) -> dict:
    # strict tools: every property is required (optional ones are nullable), no extras
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


# Anthropic strict tool use allows at most this many union-typed (nullable) parameters across all strict tools
STRICT_UNION_LIMIT = 16


def tool(name: str, description: str, props: dict, strict: bool = True) -> dict:
    """Provider-neutral tool definition: name, description, JSON schema (converted per provider).

    strict=False for tools whose executors tolerate missing fields, to stay under STRICT_UNION_LIMIT."""
    return {"name": name, "description": description, "schema": obj(props), "strict": strict}


def union_params(schema: dict) -> int:
    """Count parameters typed as a union (anyOf or a type array), as Anthropic's strict-mode limit does."""
    n = 1 if "anyOf" in schema or isinstance(schema.get("type"), list) else 0
    n += sum(union_params(v) for v in schema.get("properties", {}).values())
    return n + (union_params(schema["items"]) if "items" in schema else 0)


ENTRY = obj(
    {
        "date": DATE,
        "meal": MEAL,
        "product_id": nullable({**INT, "description": "Catalog product id from search_products/create_product"}),
        "product": nullable({**STR, "description": "Dish name, only when there is no product_id"}),
        "grams": {**NUM, "description": "Portion weight in grams (millilitres for drinks)"},
        "approximate": {**BOOL, "description": "true if the portion/nutrition is estimated"},
        "calories": nullable({**NUM, "description": "kcal for the whole portion, only without product_id"}),
        "proteins": nullable({**NUM, "description": "g for the whole portion, only without product_id"}),
        "fats": nullable({**NUM, "description": "g for the whole portion, only without product_id"}),
        "carbohydrates": nullable({**NUM, "description": "g for the whole portion, only without product_id"}),
        "is_drink": nullable(BOOL),
        "category": nullable({"type": "string", "enum": CATEGORIES}),
    }
)

TOOL_DEFS: list[dict] = [
    tool(
        "search_products",
        "Search the food catalog (Ukrainian products first) by name or barcode. Call this before logging food "
        "or creating a product. Returns up to 8 matches with per-100 g nutrition.",
        {"query": STR},
    ),
    tool(
        "create_product",
        "Create a new catalog product when search_products found nothing suitable. Values are per 100 g "
        "(per 100 ml for drinks). Call this only after searching.",
        {
            "title": STR,
            "category": {"type": "string", "enum": CATEGORIES},
            "is_drink": BOOL,
            "default_portion_g": nullable(NUM),
            "calories": NUM,
            "proteins": NUM,
            "fats": NUM,
            "carbohydrates": NUM,
            "fiber": nullable(NUM),
            "sugar": nullable(NUM),
            "sodium": nullable({**NUM, "description": "mg per 100 g"}),
            "saturated_fat": nullable(NUM),
        },
    ),
    tool(
        "add_food_entries",
        "Log one or more eaten items to the diary. Use product_id when a catalog product exists; otherwise give "
        "product name and nutrition for the whole portion.",
        {"entries": {"type": "array", "items": ENTRY}},
    ),
    tool(
        "update_food_entry",
        "Change the grams (nutrients rescale) and/or meal of an existing entry by id.",
        {"id": INT, "grams": nullable(NUM), "meal": nullable(MEAL)},
    ),
    tool("delete_food_entry", "Delete a diary entry by id.", {"id": INT}),
    tool(
        "get_diary",
        "Get the diary for a date: goal, totals, entries per meal, water, workouts.",
        {"date": DATE},
    ),
    tool(
        "get_stats",
        "Get daily calories/macros/water/burned kcal, weight points and averages for the last N days.",
        {"days": {"type": "integer", "description": "Number of days, 1-90."}},
    ),
    tool("log_water", "Log drunk plain water in millilitres.", {"date": DATE, "ml": INT}),
    tool("log_weight", "Log body weight in kg for a date.", {"date": DATE, "kg": NUM}),
    tool(
        "log_activity",
        "Log a workout. Leave kcal_burned null to have the app calculate it.",
        {
            "date": DATE,
            "activity_type": {"type": "string", "enum": list(calc.ACTIVITY_TYPES)},
            "duration_minutes": INT,
            "kcal_burned": nullable(INT),
        },
        strict=False,
    ),
    tool(
        "log_measurements",
        "Log body measurements in cm (null for those not given) and optionally weight.",
        {"date": DATE, **{f: nullable(NUM) for f in MEASUREMENT_FIELDS}, "weight_kg": nullable(NUM)},
        strict=False,
    ),
    tool("get_profile_and_plan", "Get the user's profile and calculated plan (kcal, macros, BMI, goal date).", {}),
    tool("save_memory_fact", "Remember a durable fact about the user.", {"fact": STR}),
    tool("delete_memory_fact", "Forget a remembered fact by id.", {"id": INT}),
]


def anthropic_tools() -> list[dict]:
    """Anthropic tool definitions (strict where marked); cache the static tools block (tools -> system -> messages)."""
    out = [
        {"name": t["name"], "description": t["description"], "strict": t["strict"], "input_schema": t["schema"]}
        for t in TOOL_DEFS
    ]
    out[-1] = {**out[-1], "cache_control": {"type": "ephemeral"}}
    return out


TOOLS: list[dict] = anthropic_tools()


def to_gemini_schema(s: dict) -> dict:
    """JSON schema -> Gemini OpenAPI-style schema: anyOf[x, null] -> nullable, no integer enums/additionalProperties."""
    if "anyOf" in s:
        non_null = [x for x in s["anyOf"] if x.get("type") != "null"]
        out = to_gemini_schema(non_null[0])
        out["nullable"] = True
        if "description" in s and "description" not in out:
            out["description"] = s["description"]
        return out
    out = {k: v for k, v in s.items() if k not in ("additionalProperties", "required", "properties", "items")}
    if out.get("type") == "integer" and "enum" in out:
        del out["enum"]  # Gemini enums are strings only; the description already lists the values
    if s.get("type") == "object":
        props = s.get("properties", {})
        out["properties"] = {k: to_gemini_schema(v) for k, v in props.items()}
        out["required"] = [k for k in s.get("required", []) if "anyOf" not in props[k]]
    if "items" in s:
        out["items"] = to_gemini_schema(s["items"])
    return out


def gemini_declarations() -> list[dict]:
    """FunctionDeclaration kwargs (name, description, parameters) for the Gemini SDK."""
    out = []
    for t in TOOL_DEFS:
        d = {"name": t["name"], "description": t["description"]}
        if t["schema"]["properties"]:
            d["parameters"] = to_gemini_schema(t["schema"])
        out.append(d)
    return out


# ----------------------------------------------------------------- executor
class ToolError(Exception):
    pass


class Ctx:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        self.actions: list[dict] = []
        self.changed: set[str] = set()
        self.locale = user.locale or "uk"

    def t(self, uk: str, en: str) -> str:
        return en if self.locale == "en" else uk


def _date(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise ToolError(f"invalid date {s!r}, expected YYYY-MM-DD")


def _product_brief(p) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "brand": p.brand,
        "category": p.category,
        "is_drink": p.is_drink,
        "default_portion_g": p.default_portion_g,
        "per100": {k: getattr(p, k) for k in ("calories", "proteins", "fats", "carbohydrates")},
    }


def t_search_products(c: Ctx, a: dict):
    q = (a.get("query") or "").strip()
    if not q:
        raise ToolError("empty query")
    if q.isdigit() and 6 <= len(q) <= 14:
        p = catalog.by_barcode_local(c.db, c.user, q)
        return [_product_brief(p)] if p else []
    return [_product_brief(p) for p in catalog.search(c.db, c.user, q, 8)]


def t_create_product(c: Ctx, a: dict):
    per100 = {k: a.get(k) or 0 for k in ("calories", "proteins", "fats", "carbohydrates", "fiber", "sugar", "sodium", "saturated_fat")}
    p = core.create_product(
        c.db, c.user, title=a["title"], per100=per100, source="ai", category=a.get("category"),
        is_drink=a.get("is_drink"), default_portion_g=a.get("default_portion_g"),
    )
    c.changed.add("products")
    c.actions.append({"type": "product_created", "label": p.title})
    return _product_brief(p)


def t_add_food_entries(c: Ctx, a: dict):
    entries = a.get("entries") or []
    if not entries:
        raise ToolError("no entries")
    out, groups = [], defaultdict(int)
    for item in entries:
        day, meal = _date(item["date"]), item["meal"]
        grams = float(item["grams"])
        if grams <= 0:
            raise ToolError("grams must be positive")
        if item.get("product_id") is not None:
            prod = core.accessible_product(c.db, c.user, item["product_id"])
            if not prod:
                raise ToolError(f"product {item['product_id']} not found; search again")
            e = core.add_food_entry(c.db, c.user, day=day, meal=meal, grams=grams, product=prod,
                                    approximate=bool(item.get("approximate")))
        else:
            if not item.get("product") or item.get("calories") is None:
                raise ToolError("without product_id both product name and calories are required")
            e = core.add_food_entry(c.db, c.user, day=day, meal=meal, grams=grams, manual=item,
                                    approximate=bool(item.get("approximate")))
        groups[(day, meal)] += 1
        out.append(core.entry_dict(e))
    for (day, meal), n in groups.items():
        c.actions.append({
            "type": "food_added", "label": f"{meal_name(c.locale, meal)} +{n}",
            "date": day.isoformat(), "meal": meal, "count": n,
        })
    c.changed.add("diary")
    return {"added": [{k: e[k] for k in ("id", "date", "meal", "product", "grams", "calories")} for e in out]}


def t_update_food_entry(c: Ctx, a: dict):
    e = c.db.get(FoodIntake, a["id"])
    if not e or e.user_id != c.user.id:
        raise ToolError("entry not found")
    core.update_food_entry(c.db, e, a.get("grams"), a.get("meal"), None)
    c.changed.add("diary")
    c.actions.append({"type": "food_updated", "label": e.product, "date": e.date.isoformat(), "meal": e.meal})
    return core.entry_dict(e)


def t_delete_food_entry(c: Ctx, a: dict):
    e = c.db.get(FoodIntake, a["id"])
    if not e or e.user_id != c.user.id:
        raise ToolError("entry not found")
    label, day, meal = e.product, e.date.isoformat(), e.meal
    c.db.delete(e)
    c.changed.add("diary")
    c.actions.append({"type": "food_deleted", "label": label, "date": day, "meal": meal})
    return {"deleted": a["id"]}


def t_get_diary(c: Ctx, a: dict):
    d = core.diary_payload(c.db, c.user, _date(a["date"]))
    for m in d["meals"].values():  # keep the payload compact
        for e in m:
            for k in ("category", "approximate", "is_drink", "product_id", "date", "added_sugar", "saturated_fat", "sodium"):
                e.pop(k, None)
    return d


def t_get_stats(c: Ctx, a: dict):
    return core.stats_payload(c.db, c.user, max(1, min(int(a["days"]), 90)))


def t_log_water(c: Ctx, a: dict):
    ml = int(a["ml"])
    if not 0 < ml <= 10000:
        raise ToolError("ml out of range")
    d = _date(a["date"])
    core.add_water(c.db, c.user, d, ml)
    c.changed.add("water")
    c.actions.append({"type": "water_added", "label": f"+{ml} {c.t('мл води', 'ml water')}", "date": d.isoformat()})
    return core.water_summary(c.db, c.user, d)


def t_log_weight(c: Ctx, a: dict):
    kg = float(a["kg"])
    if not 20 < kg < 400:
        raise ToolError("kg out of range")
    d = _date(a["date"])
    core.set_weight(c.db, c.user, d, kg, source="ai")
    c.changed.update({"weight", "profile"})
    c.actions.append({"type": "weight_logged", "label": f"{kg:g} {c.t('кг', 'kg')}", "date": d.isoformat()})
    return {"date": d.isoformat(), "kg": kg}


def t_log_activity(c: Ctx, a: dict):
    d = _date(a["date"])
    minutes = int(a["duration_minutes"])
    if not 0 < minutes <= 1440:
        raise ToolError("duration out of range")
    act = core.add_activity(c.db, c.user, d, a["activity_type"], minutes, a.get("kcal_burned"), source="ai")
    c.changed.add("activities")
    name = calc.ACTIVITY_TYPES[act.activity_type][2 if c.locale == "en" else 1]
    c.actions.append({
        "type": "activity_added", "label": f"{name} · {minutes} {c.t('хв', 'min')}", "date": d.isoformat(),
    })
    return core.activity_dict(act)


def t_log_measurements(c: Ctx, a: dict):
    d = _date(a["date"])
    values = {f: a.get(f) for f in MEASUREMENT_FIELDS}
    if not any(v is not None for v in values.values()) and not a.get("weight_kg"):
        raise ToolError("no values given")
    m = core.save_measurement(c.db, c.user, d, values, a.get("weight_kg"))
    c.changed.update({"profile", "weight"} if a.get("weight_kg") else {"profile"})
    c.actions.append({"type": "profile_updated", "label": c.t("Заміри збережено", "Measurements saved"), "date": d.isoformat()})
    return core.measurement_dict(m)


def t_get_profile_and_plan(c: Ctx, a: dict):
    prof = core.profile_dict(c.db, c.user)
    keep = ("sex", "growth_cm", "birthday_date", "activity_coefficient", "goal", "pace", "target_kg", "current_weight_kg")
    return {"profile": {k: (str(prof[k]) if k == "birthday_date" and prof[k] else prof[k]) for k in keep},
            "plan": core.build_plan(c.db, c.user)}


def t_save_memory_fact(c: Ctx, a: dict):
    fact = (a.get("fact") or "").strip()[:500]
    if not fact:
        raise ToolError("empty fact")
    f = MemoryFact(user_id=c.user.id, fact=fact)
    c.db.add(f)
    c.db.flush()
    c.changed.add("memory")
    c.actions.append({"type": "memory_saved", "label": fact})
    return {"id": f.id, "fact": f.fact}


def t_delete_memory_fact(c: Ctx, a: dict):
    f = c.db.get(MemoryFact, a["id"])
    if not f or f.user_id != c.user.id:
        raise ToolError("fact not found")
    c.db.delete(f)
    c.changed.add("memory")
    return {"deleted": a["id"]}


HANDLERS = {
    "search_products": t_search_products,
    "create_product": t_create_product,
    "add_food_entries": t_add_food_entries,
    "update_food_entry": t_update_food_entry,
    "delete_food_entry": t_delete_food_entry,
    "get_diary": t_get_diary,
    "get_stats": t_get_stats,
    "log_water": t_log_water,
    "log_weight": t_log_weight,
    "log_activity": t_log_activity,
    "log_measurements": t_log_measurements,
    "get_profile_and_plan": t_get_profile_and_plan,
    "save_memory_fact": t_save_memory_fact,
    "delete_memory_fact": t_delete_memory_fact,
}


def execute_tool(ctx: Ctx, name: str, args: dict) -> tuple[object, bool]:
    """Run one tool. Returns (result, is_error). Never raises."""
    handler = HANDLERS.get(name)
    if not handler:
        return f"unknown tool {name}", True
    n_actions = len(ctx.actions)
    try:
        result = handler(ctx, args or {})
        ctx.db.commit()
        return result, False
    except ToolError as e:
        ctx.db.rollback()
        del ctx.actions[n_actions:]
        return str(e), True
    except Exception as e:  # noqa: BLE001 - report to the model, keep the chat alive
        ctx.db.rollback()
        del ctx.actions[n_actions:]
        return f"{type(e).__name__}: {e}", True
