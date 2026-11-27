"""Open Food Facts client. Fails soft: any network/parse problem returns None / []."""
import logging

import requests

log = logging.getLogger("calorize.off")

UA = {"User-Agent": "Calorize/1.0 (+https://github.com/Ntaviouk/Calorize)"}
FIELDS = "code,product_name,product_name_uk,product_name_en,brands,nutriments,categories_tags,quantity,serving_size"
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


def _num(n: dict, key: str) -> float:
    try:
        return float(n.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def map_product(raw: dict) -> dict | None:
    """Map an OFF product to our Product fields (per 100 g). None if unusable."""
    n = raw.get("nutriments") or {}
    title = (raw.get("product_name_uk") or raw.get("product_name") or raw.get("product_name_en") or "").strip()
    if not title:
        return None
    kcal = _num(n, "energy-kcal_100g")
    if not kcal and n.get("energy_100g"):
        kcal = _num(n, "energy_100g") / 4.184
    sugars = _num(n, "sugars_100g")
    category, is_drink = _category(raw.get("categories_tags"))
    en = (raw.get("product_name_en") or "").strip() or None
    return {
        "title": title,
        "title_en": en if en and en != title else None,
        "brand": ((raw.get("brands") or "").split(",")[0].strip() or None),
        "barcode": str(raw.get("code") or "") or None,
        "category": category,
        "is_drink": is_drink,
        "per100": {
            "calories": round(kcal, 1),
            "proteins": round(_num(n, "proteins_100g"), 1),
            "fats": round(_num(n, "fat_100g"), 1),
            "carbohydrates": round(_num(n, "carbohydrates_100g"), 1),
            "fiber": round(_num(n, "fiber_100g"), 1),
            "sugar": round(sugars, 1),
            "added_sugar": 0.0,
            "sodium": round(_num(n, "sodium_100g") * 1000, 1),  # g -> mg
            "saturated_fat": round(_num(n, "saturated-fat_100g"), 1),
        },
    }


def fetch_barcode(code: str) -> dict | None:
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
        return map_product(prod)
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
