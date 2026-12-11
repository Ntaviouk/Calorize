"""Domain operations shared by REST routers and Antonia's tools. Everything is user-scoped."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import (
    MEASUREMENT_FIELDS,
    ActivityLog,
    BodyMeasurement,
    FoodIntake,
    Product,
    Profile,
    User,
    WaterLog,
    WeightLog,
    utcnow,
)
from app.services import calc

NUTRIENTS = [
    "calories",
    "proteins",
    "fats",
    "carbohydrates",
    "fiber",
    "sugar",
    "added_sugar",
    "sodium",
    "saturated_fat",
]
CATEGORIES = [
    "dairy", "sweets", "beverages", "sauces_condiments", "prepared_meals", "fast_food", "poultry", "meat",
    "fish", "grains", "bakery", "vegetables", "fruits", "nuts_seeds", "eggs", "snacks", "other",
]


# ---------------------------------------------------------------- time
def user_tz(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "Europe/Kyiv")
    except Exception:
        return ZoneInfo("Europe/Kyiv")


def user_now(user: User) -> datetime:
    return datetime.now(timezone.utc).astimezone(user_tz(user))


def user_today(user: User) -> date:
    return user_now(user).date()


def first_name(user: User) -> str:
    return (user.name or "").strip().split(" ")[0] if user.name else ""


# ---------------------------------------------------------------- rounding / nutrients
def rnd(v: float | None, nd: int = 1) -> float:
    return round(float(v or 0), nd)


def scale_nutrients(src: dict, factor: float) -> dict:
    out = {k: rnd((src.get(k) or 0) * factor) for k in NUTRIENTS}
    out["calories"] = float(round(out["calories"]))
    return out


# ---------------------------------------------------------------- profile
def get_profile(db: Session, user: User) -> Profile:
    p = db.get(Profile, user.id)
    if not p:
        p = Profile(user_id=user.id)
        db.add(p)
        db.flush()
    return p


def current_weight(db: Session, user_id: int, on: date | None = None) -> float | None:
    q = select(WeightLog.kg).where(WeightLog.user_id == user_id)
    if on:
        q = q.where(WeightLog.date <= on)
    kg = db.scalar(q.order_by(WeightLog.date.desc()).limit(1))
    if kg is None and on:
        kg = db.scalar(select(WeightLog.kg).where(WeightLog.user_id == user_id).order_by(WeightLog.date.asc()).limit(1))
    return kg


def recompute_profile(db: Session, user: User) -> Profile:
    """Recompute kcal_adjustment/kcal_per_day from profile + latest weight."""
    p = get_profile(db, user)
    kg = current_weight(db, user.id)
    p.is_maintaining = p.goal == "maintain"
    p.is_recomposing = p.goal == "muscle"
    if p.goal:
        p.kcal_adjustment = 0 if p.goal == "maintain" else calc.adjustment_for(p.goal, p.pace)
    if p.sex and p.growth_cm and p.birthday_date and p.activity_coefficient and kg and p.goal:
        age = calc.age_years(p.birthday_date, user_today(user))
        b = calc.bmr(p.sex, kg, p.growth_cm, age)
        t = calc.tdee(b, p.activity_coefficient)
        p.kcal_per_day = calc.kcal_target(t, p.goal, p.pace)
    if p.custom_kcal_per_day:
        p.kcal_per_day = p.custom_kcal_per_day
    db.flush()
    return p


def profile_dict(db: Session, user: User) -> dict:
    p = get_profile(db, user)
    d = {c.name: getattr(p, c.name) for c in Profile.__table__.columns}
    d["current_weight_kg"] = current_weight(db, user.id)
    return d


def latest_measurement(db: Session, user_id: int) -> BodyMeasurement | None:
    return db.scalar(
        select(BodyMeasurement)
        .where(BodyMeasurement.user_id == user_id)
        .order_by(BodyMeasurement.date.desc(), BodyMeasurement.id.desc())
        .limit(1)
    )


def latest_body_fat_measurement(db: Session, user_id: int, sex: str | None) -> BodyMeasurement | None:
    """Newest row that has every field the US Navy formula needs (never mixes fields across dates)."""
    q = select(BodyMeasurement).where(
        BodyMeasurement.user_id == user_id, BodyMeasurement.waist_navel.is_not(None), BodyMeasurement.neck.is_not(None)
    )
    if sex == "female":
        q = q.where(BodyMeasurement.hips.is_not(None))
    return db.scalar(q.order_by(BodyMeasurement.date.desc(), BodyMeasurement.id.desc()).limit(1))


def water_goal(db: Session, user: User) -> int:
    p = get_profile(db, user)
    if p.water_goal_ml:
        return p.water_goal_ml
    kg = current_weight(db, user.id)
    return calc.default_water_goal(kg) if kg else 2000


def build_plan(db: Session, user: User) -> dict:
    p = get_profile(db, user)
    today = user_today(user)
    kg = current_weight(db, user.id)
    out: dict = dict.fromkeys(
        ["bmr", "tdee", "kcal_per_day", "protein_g", "fat_g", "carb_g", "bmi", "bmi_category", "body_fat_pct",
         "weeks_to_goal", "goal_date"], None)
    complete = bool(p.sex and p.growth_cm and p.birthday_date and p.activity_coefficient and kg)
    if complete:
        age = calc.age_years(p.birthday_date, today)
        out["bmr"] = calc.bmr(p.sex, kg, p.growth_cm, age)
        out["tdee"] = calc.tdee(out["bmr"], p.activity_coefficient)
    if p.growth_cm and kg:
        out["bmi"] = calc.bmi(kg, p.growth_cm)
        out["bmi_category"] = calc.bmi_category(out["bmi"])
    out["kcal_is_custom"] = bool(p.custom_kcal_per_day)
    if p.custom_kcal_per_day:
        out["kcal_per_day"] = p.custom_kcal_per_day
    elif p.goal and out["tdee"]:
        out["kcal_per_day"] = calc.kcal_target(out["tdee"], p.goal, p.pace)
    elif p.kcal_per_day:
        out["kcal_per_day"] = p.kcal_per_day
    if out["kcal_per_day"] and kg:
        out["protein_g"], out["fat_g"], out["carb_g"] = calc.macros(
            out["kcal_per_day"], kg, p.goal, (p.custom_protein_g, p.custom_fat_g, p.custom_carb_g)
        )
    m = latest_measurement(db, user.id)
    bf = latest_body_fat_measurement(db, user.id, p.sex) or m
    out["body_fat_pct"], missing = calc.body_fat_pct(
        p.sex, p.growth_cm, bf.waist_navel if bf else None, bf.neck if bf else None, bf.hips if bf else None
    )
    if p.goal in ("lose", "gain") and kg and p.target_kg:
        w = calc.weeks_to_goal(kg, p.target_kg, calc.adjustment_for(p.goal, p.pace))
        out["weeks_to_goal"] = w
        gd = calc.goal_date(today, w)
        out["goal_date"] = gd.isoformat() if gd else None
    filled = [
        p.sex, p.growth_cm, p.birthday_date, kg, p.target_kg, p.activity_coefficient,
        m, p.water_goal_ml,
    ]
    out.update(
        body_fat_missing=missing,
        current_weight_kg=kg,
        target_kg=p.target_kg,
        goal=p.goal,
        pace=p.pace,
        pace_options=[
            {"key": k, "kcal": v, "kg_per_month": calc.kg_per_month(v)} for k, v in calc.PACE_KCAL.items()
        ],
        water_goal_ml=water_goal(db, user),
        profile_completeness_pct=round(sum(1 for f in filled if f not in (None, "", 0)) / len(filled) * 100),
    )
    return out


# ---------------------------------------------------------------- products
def product_dict(p: Product, user_id: int | None = None) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "title_en": p.title_en,
        "brand": p.brand,
        "barcode": p.barcode,
        "category": p.category,
        "is_drink": p.is_drink,
        "default_portion_g": p.default_portion_g,
        "source": p.source,
        "estimated": bool(p.estimated),
        "source_url": p.source_url,
        "is_mine": user_id is not None and p.owner_user_id == user_id,
        "per100": {k: getattr(p, k) for k in NUTRIENTS},
    }


def accessible_product(db: Session, user: User, product_id: int) -> Product | None:
    p = db.get(Product, product_id)
    if p and (p.owner_user_id is None or p.owner_user_id == user.id):
        return p
    return None


def create_product(db: Session, user: User, *, title: str, per100: dict, source: str = "user", **kw) -> Product:
    p = Product(
        owner_user_id=None if kw.get("global_") else user.id,
        title=title.strip(),
        title_en=kw.get("title_en"),
        brand=kw.get("brand"),
        barcode=kw.get("barcode") or None,
        category=kw.get("category") or "other",
        is_drink=bool(kw.get("is_drink")),
        default_portion_g=kw.get("default_portion_g"),
        source=source,
        **{k: rnd(per100.get(k), 2) for k in NUTRIENTS},
    )
    db.add(p)
    db.flush()
    return p


# ---------------------------------------------------------------- food entries
def entry_dict(e: FoodIntake) -> dict:
    d = {
        "id": e.id,
        "date": e.date.isoformat(),
        "meal": e.meal,
        "product_id": e.product_id,
        "product": e.product,
        "category": e.category,
        "approximate": e.approximate,
        "is_drink": e.is_drink,
        "grams": e.grams,
    }
    d.update({k: getattr(e, k) for k in NUTRIENTS})
    return d


def add_food_entry(
    db: Session,
    user: User,
    *,
    day: date,
    meal: int,
    grams: float,
    product: Product | None = None,
    manual: dict | None = None,
    approximate: bool = False,
) -> FoodIntake:
    if product is not None:
        n = scale_nutrients({k: getattr(product, k) for k in NUTRIENTS}, grams / 100)
        e = FoodIntake(
            user_id=user.id, date=day, meal=meal, product_id=product.id, product=product.title,
            category=product.category, approximate=approximate, is_drink=product.is_drink, grams=grams, **n,
        )
    else:
        manual = manual or {}
        n = {k: rnd(manual.get(k)) for k in NUTRIENTS}
        n["calories"] = float(round(n["calories"]))
        e = FoodIntake(
            user_id=user.id, date=day, meal=meal, product=(manual.get("product") or "").strip() or "?",
            category=manual.get("category") or "other", approximate=approximate,
            is_drink=bool(manual.get("is_drink")), grams=grams, **n,
        )
    db.add(e)
    db.flush()
    return e


def get_entry(db: Session, user: User, entry_id: int) -> FoodIntake:
    e = db.get(FoodIntake, entry_id)
    if not e or e.user_id != user.id:
        raise HTTPException(404, "not_found")
    return e


def update_food_entry(db: Session, e: FoodIntake, grams: float | None, meal: int | None, day: date | None):
    if grams is not None and grams != e.grams:
        if e.grams:
            f = grams / e.grams
            for k, v in scale_nutrients({k: getattr(e, k) for k in NUTRIENTS}, f).items():
                setattr(e, k, v)
        elif e.product_id:
            prod = db.get(Product, e.product_id)
            if prod:
                for k, v in scale_nutrients({k: getattr(prod, k) for k in NUTRIENTS}, grams / 100).items():
                    setattr(e, k, v)
        e.grams = grams
    if meal is not None:
        e.meal = meal
    if day is not None:
        e.date = day
    db.flush()
    return e


# ---------------------------------------------------------------- water
def water_summary(db: Session, user: User, day: date) -> dict:
    water_ml = db.scalar(
        select(func.coalesce(func.sum(WaterLog.ml), 0)).where(WaterLog.user_id == user.id, WaterLog.date == day)
    )
    drinks_ml = db.scalar(
        select(func.coalesce(func.sum(FoodIntake.grams), 0)).where(
            FoodIntake.user_id == user.id, FoodIntake.date == day, FoodIntake.is_drink.is_(True)
        )
    )
    water_ml, drinks_ml = int(water_ml), int(round(drinks_ml))
    return {"water_ml": water_ml, "drinks_ml": drinks_ml, "total_ml": water_ml + drinks_ml, "goal_ml": water_goal(db, user)}


def water_dict(w: WaterLog) -> dict:
    return {"id": w.id, "date": w.date.isoformat(), "logged_at": iso_z(w.logged_at), "ml": w.ml}


def add_water(db: Session, user: User, day: date, ml: int) -> WaterLog:
    w = WaterLog(user_id=user.id, date=day, ml=ml, logged_at=utcnow())
    db.add(w)
    db.flush()
    return w


# ---------------------------------------------------------------- weight
def set_weight(db: Session, user: User, day: date, kg: float, source: str = "manual") -> WeightLog:
    stmt = pg_insert(WeightLog).values(user_id=user.id, date=day, kg=kg, source=source)
    stmt = stmt.on_conflict_do_update(
        index_elements=[WeightLog.user_id, WeightLog.date], set_={"kg": stmt.excluded.kg, "source": stmt.excluded.source}
    ).returning(WeightLog.id)
    wid = db.execute(stmt).scalar_one()
    w = db.scalar(select(WeightLog).where(WeightLog.id == wid).execution_options(populate_existing=True))
    recompute_profile(db, user)
    return w


# ---------------------------------------------------------------- measurements
def measurement_dict(m: BodyMeasurement) -> dict:
    d = {"id": m.id, "date": m.date.isoformat()}
    d.update({f: getattr(m, f) for f in MEASUREMENT_FIELDS})
    return d


def save_measurement(
    db: Session, user: User, day: date, values: dict, weight_kg: float | None = None,
    clear_fields: list[str] | None = None,
):
    """Upsert the row for `day`. A row left with every field empty is deleted (it would hide older data);
    then an unsaved, empty BodyMeasurement (id None) is returned."""
    m = db.scalar(select(BodyMeasurement).where(BodyMeasurement.user_id == user.id, BodyMeasurement.date == day))
    existing = m is not None
    if not existing:
        m = BodyMeasurement(user_id=user.id, date=day)
    clear_fields = set(clear_fields or [])
    for f in MEASUREMENT_FIELDS:
        if f in clear_fields:
            setattr(m, f, None)
        elif values.get(f) is not None:
            setattr(m, f, values[f])
    if all(getattr(m, f) is None for f in MEASUREMENT_FIELDS):
        if existing:
            db.delete(m)
            m = BodyMeasurement(user_id=user.id, date=day)
    elif not existing:
        db.add(m)
    db.flush()
    if weight_kg:
        set_weight(db, user, day, weight_kg)
    return m


# ---------------------------------------------------------------- activities
def activity_dict(a: ActivityLog) -> dict:
    return {
        "id": a.id,
        "date": a.date.isoformat(),
        "logged_at": iso_z(a.logged_at),
        "activity_type": a.activity_type,
        "duration_minutes": a.duration_minutes,
        "kcal_burned": a.kcal_burned,
        "source": a.source,
        "notes": a.notes,
        "met": calc.ACTIVITY_TYPES.get(a.activity_type, (None,))[0],
    }


def add_activity(
    db: Session, user: User, day: date, activity_type: str, minutes: int, kcal: int | None = None,
    notes: str | None = None, source: str | None = None,
) -> ActivityLog:
    if activity_type not in calc.ACTIVITY_TYPES:
        raise HTTPException(422, "unknown_activity_type")
    if kcal is None:
        kg = current_weight(db, user.id, day) or 70.0
        kcal, src = calc.workout_kcal(activity_type, kg, minutes), "calculated"
    else:
        src = "manual"
    a = ActivityLog(
        user_id=user.id, date=day, activity_type=activity_type, duration_minutes=minutes,
        kcal_burned=int(kcal), source=source or src, notes=notes, logged_at=utcnow(),
    )
    db.add(a)
    db.flush()
    return a


# ---------------------------------------------------------------- diary & stats
def iso_z(dt: datetime | None) -> str | None:
    if not dt:
        return None
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000000Z")


def day_entries(db: Session, user: User, day: date) -> list[FoodIntake]:
    return list(
        db.scalars(
            select(FoodIntake).where(FoodIntake.user_id == user.id, FoodIntake.date == day).order_by(FoodIntake.id)
        )
    )


def sum_nutrients(entries) -> dict:
    t = {k: rnd(sum(getattr(e, k) or 0 for e in entries)) for k in NUTRIENTS}
    t["calories"] = int(round(t["calories"]))
    return t


def day_activities(db: Session, user: User, day: date) -> list[ActivityLog]:
    return list(
        db.scalars(
            select(ActivityLog).where(ActivityLog.user_id == user.id, ActivityLog.date == day).order_by(ActivityLog.id)
        )
    )


def diary_payload(db: Session, user: User, day: date) -> dict:
    entries = day_entries(db, user, day)
    meals: dict[str, list] = {"1": [], "2": [], "3": [], "4": []}
    for e in entries:
        meals.setdefault(str(e.meal), []).append(entry_dict(e))
    plan = build_plan(db, user)
    acts = day_activities(db, user, day)
    w = db.scalar(select(WeightLog.kg).where(WeightLog.user_id == user.id, WeightLog.date == day))
    water = water_summary(db, user, day)
    water["portions"] = get_profile(db, user).water_portions or [250, 500, 1000]
    return {
        "date": day.isoformat(),
        "goal": {
            "kcal": plan["kcal_per_day"],
            "protein": plan["protein_g"],
            "fat": plan["fat_g"],
            "carb": plan["carb_g"],
        },
        "totals": sum_nutrients(entries),
        "meals": meals,
        "water": water,
        "activities": [activity_dict(a) for a in acts],
        "burned_kcal": sum(a.kcal_burned for a in acts),
        "weight_kg": w,
    }


def week_payload(db: Session, user: User, day: date) -> list[dict]:
    monday = day - timedelta(days=day.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    rows = db.execute(
        select(FoodIntake.date, func.sum(FoodIntake.calories), func.count(FoodIntake.id))
        .where(FoodIntake.user_id == user.id, FoodIntake.date.between(days[0], days[-1]))
        .group_by(FoodIntake.date)
    ).all()
    by = {d: (c or 0, n) for d, c, n in rows}
    return [
        {"date": d.isoformat(), "calories": int(round(by.get(d, (0, 0))[0])), "has_entries": d in by} for d in days
    ]


def stats_payload(db: Session, user: User, days: int) -> dict:
    today = user_today(user)
    start = today - timedelta(days=days - 1)
    rng = [start + timedelta(days=i) for i in range(days)]
    food = db.execute(
        select(
            FoodIntake.date, func.sum(FoodIntake.calories), func.sum(FoodIntake.proteins),
            func.sum(FoodIntake.fats), func.sum(FoodIntake.carbohydrates),
            func.sum(case((FoodIntake.is_drink.is_(True), FoodIntake.grams), else_=0.0)),
        )
        .where(FoodIntake.user_id == user.id, FoodIntake.date >= start)
        .group_by(FoodIntake.date)
    ).all()
    f = {row[0]: row[1:] for row in food}
    water = dict(
        db.execute(
            select(WaterLog.date, func.sum(WaterLog.ml))
            .where(WaterLog.user_id == user.id, WaterLog.date >= start)
            .group_by(WaterLog.date)
        ).all()
    )
    burned = dict(
        db.execute(
            select(ActivityLog.date, func.sum(ActivityLog.kcal_burned))
            .where(ActivityLog.user_id == user.id, ActivityLog.date >= start)
            .group_by(ActivityLog.date)
        ).all()
    )
    out, logged = [], []
    for d in rng:
        c, p, fa, ca, dr = (f.get(d) or (0, 0, 0, 0, 0))
        row = {
            "date": d.isoformat(),
            "calories": int(round(c or 0)),
            "proteins": rnd(p),
            "fats": rnd(fa),
            "carbohydrates": rnd(ca),
            "water_ml": int((water.get(d) or 0) + (dr or 0)),
            "burned_kcal": int(burned.get(d) or 0),
        }
        out.append(row)
        if d in f:
            logged.append(row)
    n = len(logged) or 1
    avg = {k: round(sum(r_[k] for r_ in logged) / n, 1) if logged else 0 for k in
           ("calories", "proteins", "fats", "carbohydrates")}
    avg["calories"] = int(round(avg["calories"]))
    weights = db.execute(
        select(WeightLog.date, WeightLog.kg)
        .where(WeightLog.user_id == user.id, WeightLog.date >= start)
        .order_by(WeightLog.date)
    ).all()
    return {
        "days": out,
        "weight": [{"date": d.isoformat(), "kg": kg} for d, kg in weights],
        "averages": avg,
        "goal_kcal": get_profile(db, user).kcal_per_day,
    }
