"""calorize-data.json export / import (same shape as the reference export)."""
from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    MEASUREMENT_FIELDS,
    ActivityLog,
    BodyMeasurement,
    FoodIntake,
    MemoryFact,
    PeptideLog,
    Product,
    User,
    WaterLog,
    WeightLog,
    utcnow,
)
from app.services import calc, core
from app.services.core import NUTRIENTS

TOP_KEYS = [
    "exported_at", "account", "profile", "health_settings", "subscription", "notification_preferences",
    "food_intake", "weight_logs", "water_logs", "daily_water", "body_measurements", "activity_logs",
    "health_daily_metrics", "peptide_logs", "memory_facts", "products_created", "reviews",
]

PROFILE_KEYS = [
    "user_id", "sex", "growth_cm", "birthday_date", "activity_coefficient", "kcal_adjustment", "kcal_per_day",
    "custom_kcal_per_day", "target_kg", "is_maintaining", "is_recomposing", "custom_protein_g", "custom_fat_g", "custom_carb_g",
    "water_goal_ml", "water_portions", "unit_weight", "unit_portion", "unit_length", "unit_volume",
    "unit_energy", "units_confirmed_at", "food_noise_index", "food_noise_tested_at", "onboarded_at",
    "onboarding_step", "mira_intro_seen_at", "glp_worry", "glp_goal", "glp_app_context", "glp_health",
    "created_at", "updated_at",
]
SUBSCRIPTION_NULL_KEYS = [
    "premium_until", "reward_max_until", "subscription_plan", "subscription_period", "monobank_billing_locale",
    "subscription_provider", "auto_renew_status", "paused_until", "apple_original_transaction_id",
    "apple_product_id", "apple_environment", "apple_in_app_ownership_type", "google_purchase_token",
    "google_product_id", "google_base_plan_id", "google_order_id", "google_environment", "monobank_invoice_id",
    "card_token", "wallet_id",
]


def _num(x):
    if x is None:
        return None
    return int(x) if float(x) == int(x) else round(float(x), 2)


def _z(dt: datetime | None) -> str | None:
    return core.iso_z(dt)


def _plus(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def build_export(db: Session, user: User) -> dict:
    p = core.get_profile(db, user)
    prof = {}
    for k in PROFILE_KEYS:
        v = getattr(p, k, None) if hasattr(p, k) else None
        if k == "birthday_date" and v:
            v = f"{v.isoformat()}T00:00:00.000000Z"
        elif isinstance(v, datetime):
            v = _z(v)
        elif k in ("growth_cm", "target_kg", "custom_protein_g", "custom_fat_g", "custom_carb_g") and v is not None:
            v = _num(v)
        prof[k] = v
    prof.update(goal=p.goal, pace=p.pace, theme=p.theme)

    food = list(db.scalars(select(FoodIntake).where(FoodIntake.user_id == user.id).order_by(FoodIntake.date, FoodIntake.id)))
    water = list(db.scalars(select(WaterLog).where(WaterLog.user_id == user.id).order_by(WaterLog.id)))
    drinks: dict[date, float] = defaultdict(float)
    for f in food:
        if f.is_drink:
            drinks[f.date] += f.grams
    water_by: dict[date, int] = defaultdict(int)
    for w in water:
        water_by[w.date] += w.ml
    daily = []
    for d in sorted(set(water_by) | set(drinks)):
        wm, dm = int(water_by.get(d, 0)), int(round(drinks.get(d, 0)))
        daily.append({"date": d.isoformat(), "water_ml": wm, "drinks_ml": dm, "total_ml": wm + dm})

    sub = {"user_id": user.id}
    sub.update(dict.fromkeys(SUBSCRIPTION_NULL_KEYS))
    sub.update(
        renewal_failures=0, diary_agent_free_quota_used=0, created_at=_z(user.registered_at),
        updated_at=_z(user.registered_at), glp_arm=None, trial_started_at=None, trial_ends_at=None,
        trial_invoice_id=None, trial_charged_at=None, trial_charge_amount=None,
    )

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "account": {
            "id": user.id, "name": user.name, "email": user.email, "locale": user.locale,
            "timezone": user.timezone, "registered_at": _plus(user.registered_at),
        },
        "profile": prof,
        "health_settings": None,
        "subscription": sub,
        "notification_preferences": [],
        "food_intake": [
            {
                "date": f.date.isoformat(), "meal": f.meal, "product": f.product, "category": f.category,
                "approximate": f.approximate, "is_drink": f.is_drink, "grams": _num(f.grams),
                **{k: _num(getattr(f, k)) for k in NUTRIENTS},
            }
            for f in food
        ],
        "weight_logs": [
            {"date": w.date.isoformat(), "kg": _num(w.kg), "source": w.source}
            for w in db.scalars(select(WeightLog).where(WeightLog.user_id == user.id).order_by(WeightLog.date))
        ],
        # `date` is our own addition (the reference export only has logged_at): without it a backdated log
        # would land on the day it was entered after a restore
        "water_logs": [{"logged_at": _z(w.logged_at), "ml": w.ml, "date": w.date.isoformat()} for w in water],
        "daily_water": daily,
        "body_measurements": [
            {"date": m.date.isoformat(), **{f: _num(getattr(m, f)) for f in MEASUREMENT_FIELDS}}
            for m in db.scalars(select(BodyMeasurement).where(BodyMeasurement.user_id == user.id).order_by(BodyMeasurement.date))
        ],
        "activity_logs": [
            {
                "logged_at": _z(a.logged_at), "activity_type": a.activity_type,
                "duration_minutes": a.duration_minutes, "kcal_burned": a.kcal_burned, "source": a.source,
                "notes": a.notes, "date": a.date.isoformat(),
            }
            for a in db.scalars(select(ActivityLog).where(ActivityLog.user_id == user.id).order_by(ActivityLog.id))
        ],
        "health_daily_metrics": [],
        "peptide_logs": [
            {"logged_at": _z(x.logged_at), "drug": x.drug, "dose_mg": _num(x.dose_mg), "notes": x.notes}
            for x in db.scalars(select(PeptideLog).where(PeptideLog.user_id == user.id).order_by(PeptideLog.id))
        ],
        "memory_facts": [
            {"fact": m.fact, "created_at": _z(m.created_at)}
            for m in db.scalars(select(MemoryFact).where(MemoryFact.user_id == user.id).order_by(MemoryFact.id))
        ],
        "products_created": [
            {
                "title": x.title, "calories": _num(x.calories), "proteins": _num(x.proteins),
                "fats": _num(x.fats), "carbohydrates": _num(x.carbohydrates), "created_at": _z(x.created_at),
            }
            for x in db.scalars(select(Product).where(Product.owner_user_id == user.id).order_by(Product.id))
        ],
        "reviews": [],
    }


# ------------------------------------------------------------------ import
def _dt(s) -> datetime | None:
    if not s or not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def _d(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _f(x, default=0.0) -> float:
    try:
        return float(x) if x is not None else default
    except (TypeError, ValueError):
        return default


def _local_date(user: User, at: datetime) -> date:
    return at.astimezone(core.user_tz(user)).date()


def import_data(db: Session, user: User, data: dict) -> dict:
    counts: dict[str, int] = defaultdict(int)
    skipped = 0

    # profile: fill only fields that are still empty
    prof = data.get("profile")
    p = core.get_profile(db, user)
    if isinstance(prof, dict):
        for k in ("sex", "growth_cm", "activity_coefficient", "target_kg", "custom_protein_g", "custom_fat_g",
                  "custom_carb_g", "water_goal_ml", "food_noise_index", "goal", "pace", "theme"):
            if getattr(p, k) is None and prof.get(k) is not None:
                setattr(p, k, prof[k])
        if p.theme == "dark" and prof.get("theme") == "light":  # "dark" is the default, so it never counts as a choice
            p.theme = "light"
        if p.birthday_date is None and _d(prof.get("birthday_date")):
            p.birthday_date = _d(prof["birthday_date"])
        if not p.onboarded_at and _dt(prof.get("onboarded_at")):
            p.onboarded_at = _dt(prof["onboarded_at"])

    existing_food = {
        (f.date, f.meal, f.product, round(f.grams, 1), round(f.calories))
        for f in db.scalars(select(FoodIntake).where(FoodIntake.user_id == user.id))
    }
    for row in data.get("food_intake") or []:
        d = _d(row.get("date"))
        if not d or not isinstance(row.get("product"), str) or int(_f(row.get("meal"), 0)) not in (1, 2, 3, 4):
            skipped += 1
            continue
        meal, grams = int(row["meal"]), _f(row.get("grams"))
        key = (d, meal, row["product"], round(grams, 1), round(_f(row.get("calories"))))
        if key in existing_food:
            skipped += 1
            continue
        existing_food.add(key)
        db.add(
            FoodIntake(
                user_id=user.id, date=d, meal=meal, product=row["product"][:255],
                category=row.get("category") or "other", approximate=bool(row.get("approximate")),
                is_drink=bool(row.get("is_drink")), grams=grams, **{k: _f(row.get(k)) for k in NUTRIENTS},
            )
        )
        counts["food_intake"] += 1

    have_w = {w.date for w in db.scalars(select(WeightLog).where(WeightLog.user_id == user.id))}
    for row in data.get("weight_logs") or []:
        d, kg = _d(row.get("date")), _f(row.get("kg"))
        if not d or not (20 < kg < 400) or d in have_w:
            skipped += 1
            continue
        have_w.add(d)
        db.add(WeightLog(user_id=user.id, date=d, kg=kg, source="import"))
        counts["weight_logs"] += 1

    have_water = {(w.logged_at, w.ml) for w in db.scalars(select(WaterLog).where(WaterLog.user_id == user.id))}
    for row in data.get("water_logs") or []:
        at, ml = _dt(row.get("logged_at")), int(_f(row.get("ml")))
        if not at or ml <= 0 or (at, ml) in have_water:
            skipped += 1
            continue
        have_water.add((at, ml))
        db.add(WaterLog(user_id=user.id, date=_d(row.get("date")) or _local_date(user, at), logged_at=at, ml=ml))
        counts["water_logs"] += 1

    have_m = {m.date for m in db.scalars(select(BodyMeasurement).where(BodyMeasurement.user_id == user.id))}
    for row in data.get("body_measurements") or []:
        d = _d(row.get("date"))
        if not d or d in have_m:
            skipped += 1
            continue
        have_m.add(d)
        db.add(BodyMeasurement(user_id=user.id, date=d, **{f: row.get(f) for f in MEASUREMENT_FIELDS}))
        counts["body_measurements"] += 1

    have_a = {(a.logged_at, a.activity_type) for a in db.scalars(select(ActivityLog).where(ActivityLog.user_id == user.id))}
    for row in data.get("activity_logs") or []:
        at, typ = _dt(row.get("logged_at")), row.get("activity_type")
        if not at or typ not in calc.ACTIVITY_TYPES or (at, typ) in have_a:
            skipped += 1
            continue
        have_a.add((at, typ))
        db.add(
            ActivityLog(
                user_id=user.id, date=_d(row.get("date")) or _local_date(user, at), logged_at=at, activity_type=typ,
                duration_minutes=int(_f(row.get("duration_minutes"))), kcal_burned=int(_f(row.get("kcal_burned"))),
                source=row.get("source") if row.get("source") in ("calculated", "manual", "ai") else "manual",
                notes=row.get("notes"),
            )
        )
        counts["activity_logs"] += 1

    have_p = {(x.logged_at, x.drug) for x in db.scalars(select(PeptideLog).where(PeptideLog.user_id == user.id))}
    for row in data.get("peptide_logs") or []:
        at, drug = _dt(row.get("logged_at")), row.get("drug")
        if not at or not isinstance(drug, str) or (at, drug) in have_p:
            skipped += 1
            continue
        have_p.add((at, drug))
        db.add(PeptideLog(user_id=user.id, logged_at=at, drug=drug[:120], dose_mg=row.get("dose_mg"), notes=row.get("notes")))
        counts["peptide_logs"] += 1

    have_f = {m.fact for m in db.scalars(select(MemoryFact).where(MemoryFact.user_id == user.id))}
    for row in data.get("memory_facts") or []:
        fact = row.get("fact")
        if not isinstance(fact, str) or not fact.strip() or fact in have_f:
            skipped += 1
            continue
        have_f.add(fact)
        db.add(MemoryFact(user_id=user.id, fact=fact[:500], created_at=_dt(row.get("created_at")) or utcnow()))
        counts["memory_facts"] += 1

    have_prod = {
        (x.title, round(x.calories))
        for x in db.scalars(select(Product).where(Product.owner_user_id == user.id))
    }
    for row in data.get("products_created") or []:
        title = row.get("title")
        if not isinstance(title, str) or not title.strip() or (title, round(_f(row.get("calories")))) in have_prod:
            skipped += 1
            continue
        have_prod.add((title, round(_f(row.get("calories")))))
        db.add(
            Product(
                owner_user_id=user.id, title=title[:255], source="user", calories=_f(row.get("calories")),
                proteins=_f(row.get("proteins")), fats=_f(row.get("fats")),
                carbohydrates=_f(row.get("carbohydrates")), created_at=_dt(row.get("created_at")) or utcnow(),
            )
        )
        counts["products_created"] += 1

    db.flush()
    core.recompute_profile(db, user)
    db.commit()
    return {"imported": dict(counts), "skipped": skipped}
