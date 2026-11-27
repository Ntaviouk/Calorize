from datetime import date

from app.services import calc


def test_reference_plan_numbers():
    age = calc.age_years(date(2005, 11, 8), date(2026, 11, 27))
    assert age == 21
    bmr = calc.bmr("male", 94, 187, age)
    assert bmr == 2009
    tdee = calc.tdee(bmr, 1.375)
    assert tdee == 2762
    kcal = calc.kcal_target(tdee, "lose", "confident")
    assert kcal == 2362
    protein, fat, carb = calc.macros(kcal, 94, "lose")
    assert protein == 188  # 2 g/kg
    assert fat in (70, 71)  # 0.75 g/kg
    assert carb == round((kcal - 4 * protein - 9 * fat) / 4)


def test_female_bmr_and_goals():
    assert calc.bmr("female", 60, 165, 30) == round(10 * 60 + 6.25 * 165 - 150 - 161)
    assert calc.kcal_target(2000, "maintain", "calm") == 2000
    assert calc.kcal_target(2000, "gain", "fast") == 2550
    assert calc.kcal_target(2000, "muscle", "calm") == 2250
    assert calc.macros(2000, 70, "maintain")[0] == 112  # 1.6 g/kg


def test_workout_kcal():
    assert calc.workout_kcal("gym", 94, 60) == 494
    assert calc.workout_kcal("running", 70, 30) == round(9.8 * 70 * 3.5 / 200 * 30)


def test_pace_and_eta():
    assert [calc.kg_per_month(a) for a in (300, 400, 550)] == [1.2, 1.6, 2.1]
    assert calc.weeks_to_goal(94, 85, 400) == 25  # 9 * 7700 / 2800 = 24.75
    assert calc.weeks_to_goal(85, 85, 400) is None


def test_bmi_and_body_fat():
    assert calc.bmi(94, 187) == 26.9
    assert calc.bmi_category(26.9) == "over"
    assert calc.bmi_category(17) == "under" and calc.bmi_category(22) == "normal" and calc.bmi_category(31) == "obese"
    pct, missing = calc.body_fat_pct("male", 187, None, None, None)
    assert pct is None and missing == ["waist_navel", "neck"]
    pct, missing = calc.body_fat_pct("male", 180, 90, 38, None)
    assert missing == [] and 10 < pct < 35
    _, missing = calc.body_fat_pct("female", 165, 80, 32, None)
    assert "hips" in missing


def test_water_goal_default():
    assert calc.default_water_goal(94) == 2800
