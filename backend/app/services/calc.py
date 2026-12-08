"""Single source of truth for all nutrition / plan calculations."""
import math
from datetime import date, timedelta

PACE_KCAL = {"calm": 300, "confident": 400, "fast": 550}
MUSCLE_SURPLUS = 250
KCAL_PER_KG = 7700

# key -> (MET, label_uk, label_en, lucide icon)
ACTIVITY_TYPES: dict[str, tuple[float, str, str, str]] = {
    "walking": (3.5, "Ходьба", "Walking", "footprints"),
    "running": (9.8, "Біг", "Running", "person-standing"),
    "gym": (5.0, "Тренажерний зал", "Gym", "dumbbell"),
    "hiit": (8.0, "HIIT", "HIIT", "zap"),
    "basketball": (6.5, "Баскетбол", "Basketball", "dribbble"),
    "cycling": (7.5, "Велосипед", "Cycling", "bike"),
    "stationary_bike": (6.8, "Велотренажер", "Stationary bike", "bike"),
    "yoga": (2.5, "Йога", "Yoga", "flower-2"),
    "skiing": (7.0, "Лижі", "Skiing", "mountain-snow"),
    "swimming": (7.0, "Плавання", "Swimming", "waves"),
    "stretching": (2.3, "Розтяжка", "Stretching", "move-horizontal"),
    "jump_rope": (11.0, "Скакалка", "Jump rope", "activity"),
    "dancing": (5.0, "Танці", "Dancing", "music"),
    "tennis": (7.3, "Теніс", "Tennis", "trophy"),
    "football": (7.0, "Футбол", "Football", "goal"),
    "health_workout": (5.0, "Оздоровче тренування", "Health workout", "heart-pulse"),
}


def r(x: float) -> int:
    """Round half up."""
    return int(math.floor(x + 0.5))


def age_years(birthday: date, today: date) -> int:
    return today.year - birthday.year - ((today.month, today.day) < (birthday.month, birthday.day))


def bmr(sex: str, kg: float, cm: float, age: int) -> int:
    base = 10 * kg + 6.25 * cm - 5 * age
    return r(base + (5 if sex == "male" else -161))


def tdee(bmr_value: int, coefficient: float) -> int:
    return r(bmr_value * coefficient)


def adjustment_for(goal: str | None, pace: str | None) -> int:
    if goal == "muscle":
        return MUSCLE_SURPLUS
    return PACE_KCAL.get(pace or "confident", 400)


def kcal_target(tdee_value: int, goal: str | None, pace: str | None) -> int:
    adj = adjustment_for(goal, pace)
    if goal == "maintain":
        return tdee_value
    if goal == "gain" or goal == "muscle":
        return tdee_value + adj
    return tdee_value - adj  # lose (default)


def macros(kcal: int, kg: float, goal: str | None, custom=(None, None, None)) -> tuple[int, int, int]:
    cp, cf, cc = custom
    protein = cp if cp is not None else r(kg * (1.6 if goal == "maintain" else 2.0))
    fat = cf if cf is not None else r(kg * 0.75)
    if cc is not None:
        carb = cc
    else:
        carb = max(0, r((kcal - 4 * protein - 9 * fat) / 4))
    return int(protein), int(fat), int(carb)


def kg_per_month(adj: int) -> float:
    return round(adj * 30 / KCAL_PER_KG + 1e-9, 1)


def weeks_to_goal(current: float, target: float, adj: int) -> int | None:
    diff = abs(current - target)
    if diff == 0 or adj <= 0:
        return None
    return math.ceil(diff * KCAL_PER_KG / (adj * 7))


def goal_date(today: date, weeks: int | None) -> date | None:
    return today + timedelta(weeks=weeks) if weeks is not None else None


def bmi(kg: float, cm: float) -> float:
    m = cm / 100
    return round(kg / (m * m), 1)


def bmi_category(value: float) -> str:
    if value < 18.5:
        return "under"
    if value < 25:
        return "normal"
    if value < 30:
        return "over"
    return "obese"


def body_fat_pct(sex: str | None, cm: float | None, waist: float | None, neck: float | None, hips: float | None):
    """US Navy method. Returns (pct|None, missing[])."""
    missing = []
    if not waist:
        missing.append("waist_navel")
    if not neck:
        missing.append("neck")
    if sex == "female" and not hips:
        missing.append("hips")
    if not cm:
        missing.append("growth_cm")
    if not sex:
        missing.append("sex")
    if missing:
        return None, missing
    # Hodgdon & Beckett (NHRC 84-11 / 84-29): body density from circumferences and height in CENTIMETRES,
    # then Siri's equation. (The 86.010 / 163.205 constants belong to the inch-based table, not to cm input.)
    try:
        if sex == "male":
            density = 1.0324 - 0.19077 * math.log10(waist - neck) + 0.15456 * math.log10(cm)
        else:
            density = 1.29579 - 0.35004 * math.log10(waist + hips - neck) + 0.22100 * math.log10(cm)
        v = 495 / density - 450
    except (ValueError, ZeroDivisionError):
        return None, []
    return round(max(v, 0), 1), []


def workout_kcal(activity_type: str, kg: float, minutes: int) -> int:
    met = ACTIVITY_TYPES[activity_type][0]
    return r(met * kg * 3.5 / 200 * minutes)


def default_water_goal(kg: float) -> int:
    return int(r(30 * kg / 50) * 50)
