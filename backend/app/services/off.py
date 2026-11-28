"""Open Food Facts client. Fails soft: any network/parse problem returns None / []."""
import logging

import requests

log = logging.getLogger("calorize.off")

UA = {"User-Agent": "Calorize/1.0 (+https://github.com/Ntaviouk/Calorize)"}
FIELDS = (
    "code,product_name,product_name_uk,product_name_en,product_name_ru,generic_name,generic_name_uk,brands,"
    "quantity,categories_tags,nutriments,serving_size,countries_tags"
)
BASE = "https://world.openfoodfacts.org"
TIMEOUT = 6

CATEGORY_MAP = [
    ("beverage", "beverages"), ("drink", "beverages"), ("water", "beverages"), ("juice", "beverages"),
    ("dairies", "dairy"), ("milk", "dairy"), ("cheese", "dairy"), ("yogurt", "dairy"),
    ("chocolate", "sweets"), ("candies", "sweets"), ("confectioner", "sweets"), ("biscuit", "sweets"),
    ("sweet", "sweets"), ("sauce", "sauces_condiments"), ("condiment", "sauces_condiments"),
    ("poultry", "poultry"), ("chicken", "poultry"), ("meat", "meat"), ("sausage", "meat"), ("fish", "fish"),
    ("seafood", "fish"), ("cereal", "grains"), ("pasta", "grains"), ("rice", "grains"), ("bread", "bakery"),
    ("bakery", "bakery"), ("vegetable", "vegetables"), ("fruit", "fruits"), ("nut", "nuts_seeds"),
    ("egg", "eggs"), ("snack", "snacks"), ("chips", "snacks"), ("meal", "prepared_meals"),
]


def _category(tags: list[str] | None) -> tuple[str, bool]:
    joined = " ".join(tags or [])
    is_drink = any(w in joined for w in ("beverage", "drinks", "waters", "juices"))
    for needle, cat in CATEGORY_MAP:
        if needle in joined:
            return cat, is_drink
    return ("beverages" if is_drink else "other"), is_drink


# Human (Ukrainian) names for specific OFF categories, most specific first. Used for hints and the last-resort title.
CATEGORY_LABELS = [
    ("mineral-waters", "Мінеральна вода"), ("spring-waters", "Джерельна вода"), ("drinking-waters", "Питна вода"),
    ("bottled-waters", "Питна вода"), ("carbonated-waters", "Газована вода"), ("waters", "Вода"),
    ("energy-drinks", "Енергетичний напій"), ("sodas", "Солодка газована вода"), ("juices", "Сік"),
    ("nectars", "Нектар"), ("teas", "Чай"), ("coffees", "Кава"), ("milks", "Молоко"), ("yogurts", "Йогурт"),
    ("cheeses", "Сир"), ("butters", "Масло вершкове"), ("chocolates", "Шоколад"), ("biscuits", "Печиво"),
    ("candies", "Цукерки"), ("breads", "Хліб"), ("sausages", "Ковбаса"), ("pasta", "Макаронні вироби"),
    ("breakfast-cereals", "Сухий сніданок"), ("chips", "Чіпси"), ("mayonnaises", "Майонез"), ("ketchups", "Кетчуп"),
]

# Categories where "no nutrition data" legitimately means zero calories.
ZERO_CAL_TAGS = {
    "en:waters", "en:mineral-waters", "en:spring-waters", "en:drinking-waters", "en:bottled-waters",
    "en:carbonated-waters", "en:sparkling-waters", "en:natural-mineral-waters", "en:unsweetened-beverages",
    "en:unsweetened-teas", "en:unsweetened-coffees", "en:teas", "en:coffees", "en:herbal-teas", "en:green-teas",
    "en:black-teas", "en:instant-coffees",
}
NOT_ZERO_CAL_TAGS = {
    "en:sweetened-beverages", "en:sodas", "en:juices", "en:dairies", "en:milks", "en:iced-teas", "en:energy-drinks",
    "en:lemonades", "en:fruit-based-beverages", "en:nectars", "en:flavoured-waters", "en:flavored-waters",
}


def _tags(raw: dict) -> list[str]:
    return [str(t).lower() for t in (raw.get("categories_tags") or [])]


def category_label(tags: list[str]) -> str | None:
    for needle, label in CATEGORY_LABELS:
        if any(t.split(":", 1)[-1] == needle or needle in t for t in tags):
            return label
    return None


def is_zero_calorie(tags: list[str]) -> bool:
    if not any(t in ZERO_CAL_TAGS for t in tags):
        return False
    for t in tags:
        if t in NOT_ZERO_CAL_TAGS or "milk" in t or "flavou" in t or "juice" in t:
            return False
        if "sweetened" in t and "unsweetened" not in t:
            return False
    return True


def _num(n: dict, key: str) -> float:
    try:
        return float(n.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def _has(n: dict, key: str) -> bool:
    v = n.get(key)
    return v is not None and v != ""


def _real_name(raw: dict) -> str:
    for key in (
        "product_name_uk", "product_name", "product_name_en", "product_name_ru", "generic_name_uk", "generic_name",
    ):
        v = (raw.get(key) or "").strip()
        if v:
            return v
    return ""


def _brand(raw: dict) -> str | None:
    return (raw.get("brands") or "").split(",")[0].strip() or None


def map_record(raw: dict) -> dict | None:
    """Map an OFF record to our fields (per 100 g) plus completeness flags. None if there is nothing usable."""
    n = raw.get("nutriments") or {}
    tags = _tags(raw)
    brand = _brand(raw)
    label = category_label(tags)
    real = _real_name(raw)
    title = real
    if not title and (brand or label):
        title = " ".join(x for x in (label, brand) if x)
    if not title:
        return None
    kcal = _num(n, "energy-kcal_100g")
    if not kcal and n.get("energy_100g"):
        kcal = _num(n, "energy_100g") / 4.184
    if not kcal and n.get("energy-kj_100g"):
        kcal = _num(n, "energy-kj_100g") / 4.184
    has_energy = any(_has(n, k) for k in ("energy-kcal_100g", "energy_100g", "energy-kj_100g"))
    category, is_drink = _category(raw.get("categories_tags"))
    en = (raw.get("product_name_en") or "").strip() or None
    return {
        "title": title,
        "title_en": en if en and en != title else None,
        "brand": brand,
        "barcode": str(raw.get("code") or "") or None,
        "category": category,
        "is_drink": is_drink,
        "quantity": (raw.get("quantity") or "").strip() or None,
        "name_is_fallback": not real,
        "nutrition_complete": bool(real) and (has_energy or is_zero_calorie(tags)),
        "per100": {
            "calories": round(kcal, 1),
            "proteins": round(_num(n, "proteins_100g"), 1),
            "fats": round(_num(n, "fat_100g"), 1),
            "carbohydrates": round(_num(n, "carbohydrates_100g"), 1),
            "fiber": round(_num(n, "fiber_100g"), 1),
            "sugar": round(_num(n, "sugars_100g"), 1),
            "added_sugar": 0.0,
            "sodium": round(_num(n, "sodium_100g") * 1000, 1),  # g -> mg
            "saturated_fat": round(_num(n, "saturated-fat_100g"), 1),
        },
    }


def map_product(raw: dict) -> dict | None:
    """Map an OFF product to our Product fields (per 100 g). None if unusable (used by search)."""
    return map_record(raw)


def fetch_barcode(code: str) -> dict | None:
    """OFF record for a barcode (mapped, with `nutrition_complete`), or None. Fails soft."""
    try:
        r = requests.get(
            f"{BASE}/api/v2/product/{code}.json", params={"fields": FIELDS}, headers=UA, timeout=TIMEOUT
        )
        if r.status_code != 200:
            return None
        data = r.json()
        if data.get("status") != 1 or not data.get("product"):
            return None
        prod = data["product"]
        prod.setdefault("code", code)
        return map_record(prod)
    except Exception as e:  # noqa: BLE001 - fail soft
        log.warning("OFF barcode lookup failed: %s", e)
        return None

def search_products(query: str, limit: int = 20) -> list[dict]:
    try:
        r = requests.get(
            f"{BASE}/cgi/search.pl",
            params={
                "search_terms": query,
                "tagtype_0": "countries",
                "tag_contains_0": "contains",
                "tag_0": "ukraine",
                "json": 1,
                "page_size": limit,
                "fields": FIELDS,
            },
            headers=UA,
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            return []
        out = []
        for raw in r.json().get("products", []):
            m = map_product(raw)
            if m and m["per100"]["calories"] > 0:
                out.append(m)
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("OFF search failed: %s", e)
        return []
