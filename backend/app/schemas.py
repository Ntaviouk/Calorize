import re
import datetime as dt
from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.services.calc import ACTIVITY_TYPES

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str) -> str:
    v = v.strip().lower()
    if not _EMAIL.match(v) or len(v) > 255:
        raise ValueError("invalid email")
    return v


Email = Annotated[str, AfterValidator(_email)]
Pos = Annotated[float, Field(ge=0, le=100000)]


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: Email
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=200)


class GoogleIn(BaseModel):
    credential: str = Field(min_length=10)


class MePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    email: Optional[Email] = None
    locale: Optional[Literal["uk", "en"]] = None
    timezone: Optional[str] = None
    ai_provider: Optional[Literal["anthropic", "gemini"]] = None
    ai_model: Optional[str] = Field(default=None, max_length=64)


class ApiKeyIn(BaseModel):
    provider: Literal["anthropic", "gemini"]
    api_key: str = Field(min_length=10, max_length=300)


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sex: Optional[Literal["male", "female"]] = None
    growth_cm: Optional[float] = Field(default=None, gt=50, lt=260)
    birthday_date: Optional[dt.date] = None
    activity_coefficient: Optional[float] = Field(default=None, ge=1.0, le=2.5)
    goal: Optional[Literal["lose", "maintain", "gain", "muscle"]] = None
    pace: Optional[Literal["calm", "confident", "fast"]] = None
    target_kg: Optional[float] = Field(default=None, gt=20, lt=400)
    custom_kcal_per_day: Optional[int] = Field(default=None, ge=800, le=10000)
    custom_protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    custom_fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    custom_carb_g: Optional[float] = Field(default=None, ge=0, le=2000)
    water_goal_ml: Optional[int] = Field(default=None, ge=0, le=20000)
    water_portions: Optional[list[int]] = None
    unit_weight: Optional[Literal["kg", "lb"]] = None
    unit_portion: Optional[Literal["g", "oz"]] = None
    unit_length: Optional[Literal["cm", "in"]] = None
    unit_volume: Optional[Literal["ml", "oz"]] = None
    unit_energy: Optional[Literal["kcal", "kj"]] = None
    units_confirmed_at: Optional[dt.datetime] = None
    food_noise_index: Optional[int] = Field(default=None, ge=0, le=100)
    food_noise_tested_at: Optional[dt.datetime] = None
    onboarding_step: Optional[str] = Field(default=None, max_length=32)
    theme: Optional[Literal["dark", "light"]] = None
    current_weight_kg: Optional[float] = Field(default=None, gt=20, lt=400)

    @field_validator("water_portions")
    @classmethod
    def _portions(cls, v):
        if v is not None and (len(v) > 8 or any(p <= 0 or p > 5000 for p in v)):
            raise ValueError("invalid water_portions")
        return v


class Per100(BaseModel):
    calories: Pos
    proteins: Pos = 0
    fats: Pos = 0
    carbohydrates: Pos = 0
    fiber: Pos = 0
    sugar: Pos = 0
    added_sugar: Pos = 0
    sodium: Pos = 0
    saturated_fat: Pos = 0


class ProductIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    title_en: Optional[str] = Field(default=None, max_length=255)
    barcode: Optional[str] = Field(default=None, max_length=32)
    brand: Optional[str] = Field(default=None, max_length=255)
    category: str = "other"
    is_drink: bool = False
    default_portion_g: Optional[float] = Field(default=None, gt=0, le=5000)
    per100: Per100


class ProductPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    title_en: Optional[str] = Field(default=None, max_length=255)
    barcode: Optional[str] = Field(default=None, max_length=32)
    brand: Optional[str] = Field(default=None, max_length=255)
    category: Optional[str] = None
    is_drink: Optional[bool] = None
    default_portion_g: Optional[float] = Field(default=None, gt=0, le=5000)
    per100: Optional[Per100] = None


class FoodEntryIn(BaseModel):
    date: dt.date
    meal: int = Field(ge=1, le=4)
    grams: float = Field(gt=0, le=20000)
    product_id: Optional[int] = None
    product: Optional[str] = Field(default=None, max_length=255)
    is_drink: bool = False
    approximate: bool = False
    category: Optional[str] = None
    calories: Optional[Pos] = None
    proteins: Optional[Pos] = None
    fats: Optional[Pos] = None
    carbohydrates: Optional[Pos] = None
    fiber: Optional[Pos] = None
    sugar: Optional[Pos] = None
    added_sugar: Optional[Pos] = None
    sodium: Optional[Pos] = None
    saturated_fat: Optional[Pos] = None


class FoodEntryPatch(BaseModel):
    grams: Optional[float] = Field(default=None, gt=0, le=20000)
    meal: Optional[int] = Field(default=None, ge=1, le=4)
    date: Optional[dt.date] = None


class WaterIn(BaseModel):
    date: dt.date
    ml: int = Field(gt=0, le=10000)


class WeightIn(BaseModel):
    date: dt.date
    kg: float = Field(gt=20, lt=400)


class MeasurementIn(BaseModel):
    date: dt.date
    chest: Optional[float] = Field(default=None, gt=0, lt=400)
    waist_narrowest: Optional[float] = Field(default=None, gt=0, lt=400)
    waist_navel: Optional[float] = Field(default=None, gt=0, lt=400)
    belly_widest: Optional[float] = Field(default=None, gt=0, lt=400)
    hips: Optional[float] = Field(default=None, gt=0, lt=400)
    right_thigh: Optional[float] = Field(default=None, gt=0, lt=400)
    left_thigh: Optional[float] = Field(default=None, gt=0, lt=400)
    wrist: Optional[float] = Field(default=None, gt=0, lt=400)
    neck: Optional[float] = Field(default=None, gt=0, lt=400)
    biceps: Optional[float] = Field(default=None, gt=0, lt=400)
    weight_kg: Optional[float] = Field(default=None, gt=20, lt=400)
    clear_fields: list[
        Literal[
            "chest", "waist_narrowest", "waist_navel", "belly_widest", "hips",
            "right_thigh", "left_thigh", "wrist", "neck", "biceps",
        ]
    ] = Field(default_factory=list, max_length=10)


class ActivityIn(BaseModel):
    date: dt.date
    activity_type: str
    duration_minutes: int = Field(gt=0, le=1440)
    kcal_burned: Optional[int] = Field(default=None, ge=0, le=20000)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("activity_type")
    @classmethod
    def _type(cls, v):
        if v not in ACTIVITY_TYPES:
            raise ValueError("unknown activity_type")
        return v


class PeptideIn(BaseModel):
    drug: str = Field(min_length=1, max_length=120)
    dose_mg: Optional[float] = Field(default=None, ge=0, le=100000)
    notes: Optional[str] = Field(default=None, max_length=1000)
    logged_at: Optional[dt.datetime] = None


class MemoryIn(BaseModel):
    fact: str = Field(min_length=1, max_length=500)


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class SubscribeIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1024)
    keys: PushKeys


class UnsubscribeIn(BaseModel):
    endpoint: str


class PrefsIn(BaseModel):
    water_enabled: bool
    interval_minutes: int = Field(ge=15, le=720)
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=1, le=24)

