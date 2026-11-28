"""Small API-level factories so tests state intent instead of repeating payloads."""
from tests.conftest import kyiv_today

TODAY = kyiv_today().isoformat()


def per100(calories=100, proteins=5, fats=3, carbohydrates=10, **extra):
    return {"calories": calories, "proteins": proteins, "fats": fats, "carbohydrates": carbohydrates, **extra}


def make_product(client, title="Мій продукт", **kw):
    body = {"title": title, "per100": per100(), **kw}
    r = client.post("/api/products", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def make_entry(client, day=TODAY, meal=1, grams=100, product="Яблуко", calories=50, **kw):
    r = client.post(
        "/api/food-entries",
        json={"date": day, "meal": meal, "grams": grams, "product": product, "calories": calories, **kw},
    )
    assert r.status_code == 200, r.text
    return r.json()


def make_water(client, day=TODAY, ml=250):
    r = client.post("/api/water", json={"date": day, "ml": ml})
    assert r.status_code == 200, r.text
    return r.json()


def make_weight(client, day=TODAY, kg=80.0):
    r = client.post("/api/weight", json={"date": day, "kg": kg})
    assert r.status_code == 200, r.text
    return r.json()


def make_measurement(client, day=TODAY, **kw):
    r = client.post("/api/measurements", json={"date": day, "waist_navel": 90, "neck": 38, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def make_activity(client, day=TODAY, activity_type="gym", minutes=30, **kw):
    r = client.post(
        "/api/activities", json={"date": day, "activity_type": activity_type, "duration_minutes": minutes, **kw}
    )
    assert r.status_code == 200, r.text
    return r.json()


def make_peptide(client, drug="Semaglutide", dose_mg=0.25):
    r = client.post("/api/peptides", json={"drug": drug, "dose_mg": dose_mg})
    assert r.status_code == 200, r.text
    return r.json()


def make_memory(client, fact="Не їм горіхи"):
    r = client.post("/api/memory", json={"fact": fact})
    assert r.status_code == 200, r.text
    return r.json()


def populate(client) -> dict:
    """One of everything; returns the created rows (each has an `id`, weight has a `date`)."""
    return {
        "entry": make_entry(client),
        "water": make_water(client),
        "weight": make_weight(client),
        "measurement": make_measurement(client),
        "activity": make_activity(client),
        "product": make_product(client),
        "peptide": make_peptide(client),
        "memory": make_memory(client),
    }
