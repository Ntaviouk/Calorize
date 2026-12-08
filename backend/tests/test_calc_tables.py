"""Table-driven tests for app/services/calc.py and the plan built on top of it (the single source of truth)."""
import math
from datetime import date, timedelta

import pytest

from app.services import calc
from tests.conftest import setup_profile
from tests.factories import TODAY, make_measurement, make_weight


# ----------------------------------------------------------------- rounding / age
@pytest.mark.parametrize(
    ("x", "expected"),
    [(0.49, 0), (0.5, 1), (1.5, 2), (2.5, 3), (2.4999, 2), (-0.5, 0), (-1.5, -1), (2761.5, 2762), (0, 0)],
)
def test_round_half_up(x, expected):
    assert calc.r(x) == expected


@pytest.mark.parametrize(
    ("birthday", "today", "age"),
    [
        (date(2000, 6, 15), date(2026, 6, 15), 26),  # birthday today
        (date(2000, 6, 15), date(2026, 6, 14), 25),  # birthday tomorrow
        (date(2000, 6, 15), date(2026, 6, 16), 26),
        (date(2000, 12, 31), date(2026, 1, 1), 25),
        (date(2000, 1, 1), date(2026, 12, 31), 26),
        (date(2004, 2, 29), date(2026, 2, 28), 21),  # leap-day birthday, non-leap year
        (date(2004, 2, 29), date(2026, 3, 1), 22),
        (date(2026, 11, 28), date(2026, 11, 28), 0),
    ],
)
def test_age_years(birthday, today, age):
    assert calc.age_years(birthday, today) == age


# ----------------------------------------------------------------- BMR / TDEE
@pytest.mark.parametrize(
    ("sex", "kg", "cm", "age", "expected"),
    [
        ("male", 94, 187, 21, 2009),  # reference numbers from the product owner: 2008.75
        ("male", 70, 175, 30, 1649),  # 700 + 1093.75 - 150 + 5 = 1648.75
        ("female", 60, 165, 30, 1320),  # 600 + 1031.25 - 150 - 161 = 1320.25
        ("female", 80, 170, 45, 1477),  # 1476.5 rounds half up
        ("male", 120, 200, 18, 2365),  # 1200 + 1250 - 90 + 5
        ("female", 45, 150, 60, 927),  # 926.5 rounds half up
    ],
)
def test_bmr_mifflin_st_jeor(sex, kg, cm, age, expected):
    assert calc.bmr(sex, kg, cm, age) == expected


@pytest.mark.parametrize(
    ("bmr", "coef", "expected"),
    [
        (2009, 1.2, 2411), (2009, 1.375, 2762), (2009, 1.55, 3114), (2009, 1.725, 3466), (2009, 1.9, 3817),
        (1500, 1.2, 1800), (1501, 1.375, 2064),  # 2063.875
    ],
)
def test_tdee(bmr, coef, expected):
    assert calc.tdee(bmr, coef) == expected


# ----------------------------------------------------------------- kcal target per goal + pace
@pytest.mark.parametrize(
    ("goal", "pace", "adjustment", "kcal"),
    [
        ("lose", "calm", 300, 2462), ("lose", "confident", 400, 2362), ("lose", "fast", 550, 2212),
        ("lose", None, 400, 2362),  # no pace defaults to confident
        ("gain", "calm", 300, 3062), ("gain", "confident", 400, 3162), ("gain", "fast", 550, 3312),
        ("muscle", "calm", 250, 3012), ("muscle", "confident", 250, 3012), ("muscle", "fast", 250, 3012),
        ("maintain", "fast", 550, 2762),  # the pace is irrelevant when maintaining
        ("maintain", None, 400, 2762),
        (None, "calm", 300, 2462),  # no goal behaves like "lose" (documented default)
        ("lose", "unknown", 400, 2362),
    ],
)
def test_kcal_target_for_goal_and_pace(goal, pace, adjustment, kcal):
    assert calc.adjustment_for(goal, pace) == adjustment
    assert calc.kcal_target(2762, goal, pace) == kcal


@pytest.mark.parametrize(("adj", "kg_month"), [(300, 1.2), (400, 1.6), (550, 2.1), (250, 1.0), (0, 0.0), (700, 2.7)])
def test_kg_per_month(adj, kg_month):
    assert calc.kg_per_month(adj) == kg_month


@pytest.mark.parametrize(
    ("current", "target", "adj", "weeks"),
    [
        (94, 85, 400, 25), (94, 85, 300, 33), (94, 85, 550, 18),  # ceil(9 * 7700 / (adj * 7))
        (70, 75, 250, 22),  # gaining: 5 * 7700 / 1750
        (85, 85, 400, None),  # already there
        (85.0, 85.0, 400, None),
        (90, 85, 0, None),  # no deficit, no ETA
        (85.1, 85, 400, 1),  # always rounds up
    ],
)
def test_weeks_to_goal(current, target, adj, weeks):
    assert calc.weeks_to_goal(current, target, adj) == weeks


def test_goal_date():
    assert calc.goal_date(date(2026, 11, 28), 4) == date(2026, 12, 26)
    assert calc.goal_date(date(2026, 11, 28), None) is None
    assert calc.goal_date(date(2026, 11, 28), 0) == date(2026, 11, 28)


# ----------------------------------------------------------------- macros
@pytest.mark.parametrize(
    ("kcal", "kg", "goal", "custom", "expected"),
    [
        (2362, 94, "lose", (None, None, None), (188, 71, 243)),  # fat 70.5 rounds up; carbs fill the rest
        (2000, 70, "maintain", (None, None, None), (112, 53, 269)),  # 1.6 g/kg protein when maintaining
        (2000, 70, "gain", (None, None, None), (140, 53, 241)),
        (2000, 70, "muscle", (None, None, None), (140, 53, 241)),
        (2000, 70, None, (None, None, None), (140, 53, 241)),
        (2000, 70, "lose", (150, None, None), (150, 53, 231)),  # custom protein only
        (2000, 70, "lose", (None, 60, None), (140, 60, 225)),  # custom fat only
        (2000, 70, "lose", (None, None, 100), (140, 53, 100)),  # custom carbs are used verbatim
        (2000, 70, "lose", (100, 50, 200), (100, 50, 200)),  # everything custom
        (2000, 70, "lose", (0, 0, 0), (0, 0, 0)),  # zero is a valid explicit override, not "unset"
        (800, 120, "lose", (None, None, None), (240, 90, 0)),  # protein+fat exceed kcal: carbs never negative
    ],
)
def test_macros(kcal, kg, goal, custom, expected):
    p, f, c = calc.macros(kcal, kg, goal, custom)
    assert (p, f, c) == expected
    assert all(isinstance(x, int) and x >= 0 for x in (p, f, c))


# ----------------------------------------------------------------- BMI
@pytest.mark.parametrize(
    ("kg", "cm", "bmi", "category"),
    [
        (94, 187, 26.9, "over"), (50, 180, 15.4, "under"), (60, 180, 18.5, "normal"), (59.9, 180, 18.5, "normal"),
        (59.0, 180, 18.2, "under"), (80, 180, 24.7, "normal"), (81, 180, 25.0, "over"),
        (97, 180, 29.9, "over"), (98, 180, 30.2, "obese"), (140, 175, 45.7, "obese"),
    ],
)
def test_bmi_and_category(kg, cm, bmi, category):
    assert calc.bmi(kg, cm) == bmi
    assert calc.bmi_category(calc.bmi(kg, cm)) == category


@pytest.mark.parametrize(
    ("value", "category"),
    [(0, "under"), (18.49, "under"), (18.5, "normal"), (24.99, "normal"), (25, "over"), (29.99, "over"),
     (30, "obese"), (60, "obese")],
)
def test_bmi_category_boundaries(value, category):
    assert calc.bmi_category(value) == category


# ----------------------------------------------------------------- body fat (US Navy)
def _navy(sex, cm, waist, neck, hips=None):
    if sex == "male":
        density = 1.0324 - 0.19077 * math.log10(waist - neck) + 0.15456 * math.log10(cm)
    else:
        density = 1.29579 - 0.35004 * math.log10(waist + hips - neck) + 0.22100 * math.log10(cm)
    return round(max(495 / density - 450, 0), 1)


def test_body_fat_known_values_in_centimetres():
    # Fixed reference values (the inch-based constants gave 27.5 for the male case).
    assert calc.body_fat_pct("male", 182, 92, 38, None) == (20.9, [])
    assert calc.body_fat_pct("female", 165, 80, 32, 100) == (32.4, [])


@pytest.mark.parametrize(
    ("sex", "cm", "waist", "neck", "hips"),
    [("male", 180, 90, 38, None), ("male", 187, 100, 40, None), ("female", 165, 80, 32, 100),
     ("female", 170, 70, 30, 95), ("male", 175, 80, 37, 110)],
)
def test_body_fat_navy_formula(sex, cm, waist, neck, hips):
    pct, missing = calc.body_fat_pct(sex, cm, waist, neck, hips)
    assert missing == [] and pct == _navy(sex, cm, waist, neck, hips)
    assert 3 <= pct <= 60


@pytest.mark.parametrize(
    ("args", "missing"),
    [
        (("male", 187, None, None, None), ["waist_navel", "neck"]),
        (("male", 187, 90, None, None), ["neck"]),
        (("male", 187, None, 38, None), ["waist_navel"]),
        (("female", 165, 80, 32, None), ["hips"]),
        (("female", 165, None, None, None), ["waist_navel", "neck", "hips"]),
        (("male", None, 90, 38, None), ["growth_cm"]),
        ((None, 180, 90, 38, None), ["sex"]),
        ((None, None, None, None, None), ["waist_navel", "neck", "growth_cm", "sex"]),
    ],
)
def test_body_fat_reports_missing_inputs(args, missing):
    pct, got = calc.body_fat_pct(*args)
    assert pct is None and got == missing


def test_body_fat_degenerate_measurements_do_not_crash():
    assert calc.body_fat_pct("male", 180, 38, 38, None) == (None, [])  # waist == neck -> log10(0)
    assert calc.body_fat_pct("male", 180, 30, 38, None) == (None, [])  # waist < neck
    pct, _ = calc.body_fat_pct("male", 180, 60, 30, None)  # extremely lean: clamped at 0, never negative
    assert pct >= 0


# ----------------------------------------------------------------- workouts / MET
MET = {
    "walking": 3.5, "running": 9.8, "gym": 5.0, "hiit": 8.0, "basketball": 6.5, "cycling": 7.5,
    "stationary_bike": 6.8, "yoga": 2.5, "skiing": 7.0, "swimming": 7.0, "stretching": 2.3, "jump_rope": 11.0,
    "dancing": 5.0, "tennis": 7.3, "football": 7.0, "health_workout": 5.0,
}


def test_met_table_matches_the_documented_values():
    assert {k: v[0] for k, v in calc.ACTIVITY_TYPES.items()} == MET
    for key, (_met, uk, en, icon) in calc.ACTIVITY_TYPES.items():
        assert uk and en and icon, key


@pytest.mark.parametrize("activity", sorted(MET))
@pytest.mark.parametrize(("kg", "minutes"), [(94, 60), (50, 15), (70, 1), (120, 240)])
def test_workout_kcal_all_types(activity, kg, minutes):
    assert calc.workout_kcal(activity, kg, minutes) == math.floor(MET[activity] * kg * 3.5 / 200 * minutes + 0.5)


def test_workout_kcal_scales_linearly_with_duration_and_weight():
    assert abs(calc.workout_kcal("running", 80, 60) - 2 * calc.workout_kcal("running", 80, 30)) <= 1  # rounding
    assert calc.workout_kcal("running", 80, 30) > calc.workout_kcal("running", 60, 30)


def test_workout_kcal_unknown_type_raises():
    with pytest.raises(KeyError):
        calc.workout_kcal("chess", 70, 30)


@pytest.mark.parametrize(("kg", "goal_ml"), [(94, 2800), (70, 2100), (60, 1800), (55, 1650), (47, 1400), (100, 3000), (33, 1000)])
def test_default_water_goal_rounds_to_50(kg, goal_ml):
    assert calc.default_water_goal(kg) == goal_ml
    assert calc.default_water_goal(kg) % 50 == 0


# ----------------------------------------------------------------- the plan through the API
def _put(client, **body):
    r = client.put("/api/profile", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _birthday(years, days_extra=10):
    t = date.today()
    return (date(t.year - years, min(t.month, 12), min(t.day, 28)) - timedelta(days=days_extra)).isoformat()


@pytest.mark.parametrize(
    ("goal", "pace", "kcal", "weeks"),
    [("lose", "calm", 2462, 33), ("lose", "confident", 2362, 25), ("lose", "fast", 2212, 18),
     ("gain", "calm", 3062, None), ("gain", "fast", 3312, None), ("muscle", "fast", 3012, None),
     ("maintain", "calm", 2762, None)],
)
def test_plan_for_each_goal_and_pace(client, user, goal, pace, kcal, weeks):
    setup_profile(client, goal=goal, pace=pace)
    plan = client.get("/api/plan").json()
    assert (plan["bmr"], plan["tdee"], plan["kcal_per_day"]) == (2009, 2762, kcal)
    assert plan["goal"] == goal and plan["pace"] == pace and plan["kcal_is_custom"] is False
    assert plan["protein_g"] == (150 if goal == "maintain" else 188)
    if goal == "lose":
        assert plan["weeks_to_goal"] == weeks and plan["goal_date"]
    if goal == "gain":  # target 85 kg < 94 kg: |diff| is used, so an ETA still exists
        assert plan["weeks_to_goal"] is not None
    if goal in ("maintain", "muscle"):
        assert plan["weeks_to_goal"] is None and plan["goal_date"] is None


def test_plan_of_an_empty_profile_is_all_nulls_not_an_error(client, user):
    plan = client.get("/api/plan").json()
    for key in ("bmr", "tdee", "kcal_per_day", "protein_g", "fat_g", "carb_g", "bmi", "bmi_category",
                "body_fat_pct", "weeks_to_goal", "goal_date", "current_weight_kg", "target_kg", "goal", "pace"):
        assert plan[key] is None, key
    assert plan["kcal_is_custom"] is False
    assert plan["water_goal_ml"] == 2000  # no weight yet
    assert plan["profile_completeness_pct"] == 0
    assert plan["body_fat_missing"] == ["waist_navel", "neck", "growth_cm", "sex"]
    assert [o["key"] for o in plan["pace_options"]] == ["calm", "confident", "fast"]


def test_plan_with_only_height_and_weight_has_bmi_but_no_energy_numbers(client, user):
    _put(client, growth_cm=180, current_weight_kg=80)
    plan = client.get("/api/plan").json()
    assert plan["bmi"] == 24.7 and plan["bmi_category"] == "normal"
    assert plan["bmr"] is None and plan["tdee"] is None and plan["kcal_per_day"] is None
    assert plan["protein_g"] is None and plan["water_goal_ml"] == 2400


@pytest.mark.parametrize("missing", ["sex", "growth_cm", "birthday_date", "activity_coefficient"])
def test_bmr_needs_every_profile_field(client, user, missing):
    base = {"sex": "female", "growth_cm": 165, "birthday_date": _birthday(30), "activity_coefficient": 1.55,
            "current_weight_kg": 60, "goal": "lose"}
    base.pop(missing)
    _put(client, **base)
    plan = client.get("/api/plan").json()
    assert plan["bmr"] is None and plan["tdee"] is None and plan["kcal_per_day"] is None


def test_plan_without_goal_has_energy_numbers_but_no_target(client, user):
    _put(client, sex="male", growth_cm=180, birthday_date=_birthday(30), activity_coefficient=1.2, current_weight_kg=80)
    plan = client.get("/api/plan").json()
    assert plan["bmr"] and plan["tdee"] and plan["kcal_per_day"] is None and plan["weeks_to_goal"] is None


def test_female_profile_uses_the_female_constant(client, user):
    _put(client, sex="female", growth_cm=165, birthday_date=_birthday(30, 0), activity_coefficient=1.2,
         current_weight_kg=60, goal="maintain")
    plan = client.get("/api/plan").json()
    age = calc.age_years(date.fromisoformat(_birthday(30, 0)), date.today())
    assert plan["bmr"] == calc.bmr("female", 60, 165, age)
    assert plan["kcal_per_day"] == plan["tdee"]


def test_custom_kcal_overrides_the_target_but_not_bmr_tdee_bmi(client, user):
    setup_profile(client)
    base = client.get("/api/plan").json()
    _put(client, custom_kcal_per_day=1800)
    plan = client.get("/api/plan").json()
    assert plan["kcal_per_day"] == 1800 and plan["kcal_is_custom"] is True
    assert (plan["bmr"], plan["tdee"], plan["bmi"]) == (base["bmr"], base["tdee"], base["bmi"])
    # macros derive from the effective kcal
    assert plan["carb_g"] == max(0, calc.r((1800 - 4 * plan["protein_g"] - 9 * plan["fat_g"]) / 4))
    assert plan["carb_g"] < base["carb_g"]
    assert client.get("/api/diary/" + TODAY).json()["goal"]["kcal"] == 1800
    _put(client, custom_kcal_per_day=None)
    assert client.get("/api/plan").json()["kcal_per_day"] == base["kcal_per_day"]


def test_custom_macros_override_derived_ones(client, user):
    setup_profile(client)
    _put(client, custom_protein_g=150, custom_fat_g=60, custom_carb_g=200)
    plan = client.get("/api/plan").json()
    assert (plan["protein_g"], plan["fat_g"], plan["carb_g"]) == (150, 60, 200)
    diary = client.get(f"/api/diary/{TODAY}").json()["goal"]
    assert (diary["protein"], diary["fat"], diary["carb"]) == (150, 60, 200)


def test_plan_follows_the_latest_weight_not_the_first(client, user):
    setup_profile(client)
    yesterday = (date.fromisoformat(TODAY) - timedelta(days=1)).isoformat()
    make_weight(client, day=yesterday, kg=100)
    make_weight(client, day=TODAY, kg=80)
    plan = client.get("/api/plan").json()
    assert plan["current_weight_kg"] == 80 and plan["protein_g"] == 160
    client.delete(f"/api/weight/{TODAY}")  # falls back to the previous log
    assert client.get("/api/plan").json()["current_weight_kg"] == 100


def test_plan_picks_up_body_fat_from_the_latest_measurement(client, user):
    setup_profile(client)
    make_measurement(client, waist_navel=90, neck=38)
    plan = client.get("/api/plan").json()
    assert plan["body_fat_pct"] == _navy("male", 187, 90, 38) and plan["body_fat_missing"] == []
    make_measurement(client, day=(date.fromisoformat(TODAY) + timedelta(days=1)).isoformat(), waist_navel=80, neck=38)
    assert client.get("/api/plan").json()["body_fat_pct"] == _navy("male", 187, 80, 38)


def test_profile_completeness_grows_as_fields_are_filled(client, user):
    values = []
    values.append(client.get("/api/plan").json()["profile_completeness_pct"])
    setup_profile(client)
    values.append(client.get("/api/plan").json()["profile_completeness_pct"])
    make_measurement(client)
    values.append(client.get("/api/plan").json()["profile_completeness_pct"])
    _put(client, water_goal_ml=3000)
    values.append(client.get("/api/plan").json()["profile_completeness_pct"])
    assert values == sorted(values) and values[0] == 0 and values[-1] == 100
    assert len(set(values)) == 4


def test_explicit_water_goal_overrides_the_weight_based_default(client, user):
    setup_profile(client)
    assert client.get("/api/plan").json()["water_goal_ml"] == 2800
    _put(client, water_goal_ml=3500)
    assert client.get("/api/plan").json()["water_goal_ml"] == 3500
    assert client.get(f"/api/water/{TODAY}").json()["goal_ml"] == 3500


def test_profile_pace_defaults_to_confident_when_a_goal_is_set(client, user):
    assert _put(client, goal="lose")["pace"] == "confident"
    assert _put(client, goal="lose")["kcal_adjustment"] == 400
    assert _put(client, goal="maintain")["kcal_adjustment"] == 0
    assert _put(client, goal="muscle")["kcal_adjustment"] == 250 and client.get("/api/profile").json()["is_recomposing"]
