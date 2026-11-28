import datetime as dt
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy import false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow() -> dt.datetime:
    """Timezone-aware UTC timestamp (stored in timestamptz columns)."""
    return dt.datetime.now(dt.timezone.utc)


def normalize_text(s: str | None) -> str:
    if not s:
        return ""
    return s.lower().replace("’", "'").replace("ʼ", "'").replace("`", "'").replace("ё", "е")


TSTZ = DateTime(timezone=True)


def UID():
    return ForeignKey("users.id", ondelete="CASCADE")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255))
    google_sub: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    locale: Mapped[str] = mapped_column(String(5), default="uk")
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Kyiv")
    anthropic_key_enc: Mapped[Optional[str]] = mapped_column(Text)
    anthropic_key_hint: Mapped[Optional[str]] = mapped_column(String(32))
    gemini_key_enc: Mapped[Optional[str]] = mapped_column(Text)
    gemini_key_hint: Mapped[Optional[str]] = mapped_column(String(32))
    ai_provider: Mapped[Optional[str]] = mapped_column(String(16))  # "anthropic" | "gemini"
    ai_model: Mapped[Optional[str]] = mapped_column(String(64))  # chosen explicitly by the user
    registered_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[int] = mapped_column(Integer, UID(), primary_key=True)
    sex: Mapped[Optional[str]] = mapped_column(String(10))
    growth_cm: Mapped[Optional[float]] = mapped_column(Float)
    birthday_date: Mapped[Optional[dt.date]] = mapped_column(Date)
    activity_coefficient: Mapped[Optional[float]] = mapped_column(Float)
    goal: Mapped[Optional[str]] = mapped_column(String(16))
    pace: Mapped[Optional[str]] = mapped_column(String(16))
    kcal_adjustment: Mapped[Optional[int]] = mapped_column(Integer)
    kcal_per_day: Mapped[Optional[int]] = mapped_column(Integer)
    custom_kcal_per_day: Mapped[Optional[int]] = mapped_column(Integer)
    target_kg: Mapped[Optional[float]] = mapped_column(Float)
    is_maintaining: Mapped[bool] = mapped_column(Boolean, default=False)
    is_recomposing: Mapped[bool] = mapped_column(Boolean, default=False)
    custom_protein_g: Mapped[Optional[float]] = mapped_column(Float)
    custom_fat_g: Mapped[Optional[float]] = mapped_column(Float)
    custom_carb_g: Mapped[Optional[float]] = mapped_column(Float)
    water_goal_ml: Mapped[Optional[int]] = mapped_column(Integer)
    water_portions: Mapped[Any] = mapped_column(JSONB, default=lambda: [250, 500, 1000])
    unit_weight: Mapped[str] = mapped_column(String(8), default="kg")
    unit_portion: Mapped[str] = mapped_column(String(8), default="g")
    unit_length: Mapped[str] = mapped_column(String(8), default="cm")
    unit_volume: Mapped[str] = mapped_column(String(8), default="ml")
    unit_energy: Mapped[str] = mapped_column(String(8), default="kcal")
    units_confirmed_at: Mapped[Optional[dt.datetime]] = mapped_column(TSTZ)
    food_noise_index: Mapped[Optional[int]] = mapped_column(Integer)
    food_noise_tested_at: Mapped[Optional[dt.datetime]] = mapped_column(TSTZ)
    onboarded_at: Mapped[Optional[dt.datetime]] = mapped_column(TSTZ)
    onboarding_step: Mapped[Optional[str]] = mapped_column(String(32))
    theme: Mapped[str] = mapped_column(String(8), default="dark")
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow, onupdate=utcnow)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        Index(
            "ix_products_search_text_trgm", "search_text",
            postgresql_using="gin", postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(Integer, UID(), index=True)
    title: Mapped[str] = mapped_column(String(255))
    title_en: Mapped[Optional[str]] = mapped_column(String(255))
    brand: Mapped[Optional[str]] = mapped_column(String(255))
    barcode: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    category: Mapped[str] = mapped_column(String(32), default="other")
    is_drink: Mapped[bool] = mapped_column(Boolean, default=False)
    calories: Mapped[float] = mapped_column(Float, default=0)
    proteins: Mapped[float] = mapped_column(Float, default=0)
    fats: Mapped[float] = mapped_column(Float, default=0)
    carbohydrates: Mapped[float] = mapped_column(Float, default=0)
    fiber: Mapped[float] = mapped_column(Float, default=0)
    sugar: Mapped[float] = mapped_column(Float, default=0)
    added_sugar: Mapped[float] = mapped_column(Float, default=0)
    sodium: Mapped[float] = mapped_column(Float, default=0)
    saturated_fat: Mapped[float] = mapped_column(Float, default=0)
    default_portion_g: Mapped[Optional[float]] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8), default="user")
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    source_url: Mapped[Optional[str]] = mapped_column(String(1024))
    search_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


@event.listens_for(Product, "before_insert")
@event.listens_for(Product, "before_update")
def _product_search_text(mapper, connection, target: Product):
    target.search_text = " ".join(
        normalize_text(x) for x in (target.title, target.title_en, target.brand) if x
    )


class FoodIntake(Base):
    __tablename__ = "food_intake"
    __table_args__ = (Index("ix_food_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID())
    date: Mapped[dt.date] = mapped_column(Date)
    meal: Mapped[int] = mapped_column(Integer)
    product_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("products.id", ondelete="SET NULL"))
    product: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(32), default="other")
    approximate: Mapped[bool] = mapped_column(Boolean, default=False)
    is_drink: Mapped[bool] = mapped_column(Boolean, default=False)
    grams: Mapped[float] = mapped_column(Float, default=0)
    calories: Mapped[float] = mapped_column(Float, default=0)
    proteins: Mapped[float] = mapped_column(Float, default=0)
    fats: Mapped[float] = mapped_column(Float, default=0)
    carbohydrates: Mapped[float] = mapped_column(Float, default=0)
    fiber: Mapped[float] = mapped_column(Float, default=0)
    sugar: Mapped[float] = mapped_column(Float, default=0)
    added_sugar: Mapped[float] = mapped_column(Float, default=0)
    sodium: Mapped[float] = mapped_column(Float, default=0)
    saturated_fat: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


class WeightLog(Base):
    __tablename__ = "weight_logs"
    __table_args__ = (UniqueConstraint("user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID(), index=True)
    date: Mapped[dt.date] = mapped_column(Date)
    kg: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8), default="manual")


class WaterLog(Base):
    __tablename__ = "water_logs"
    __table_args__ = (Index("ix_water_logs_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID())
    date: Mapped[dt.date] = mapped_column(Date)
    logged_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)
    ml: Mapped[int] = mapped_column(Integer)


MEASUREMENT_FIELDS = [
    "chest",
    "waist_narrowest",
    "waist_navel",
    "belly_widest",
    "hips",
    "right_thigh",
    "left_thigh",
    "wrist",
    "neck",
    "biceps",
]


class BodyMeasurement(Base):
    __tablename__ = "body_measurements"
    __table_args__ = (Index("ix_body_measurements_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID())
    date: Mapped[dt.date] = mapped_column(Date)
    chest: Mapped[Optional[float]] = mapped_column(Float)
    waist_narrowest: Mapped[Optional[float]] = mapped_column(Float)
    waist_navel: Mapped[Optional[float]] = mapped_column(Float)
    belly_widest: Mapped[Optional[float]] = mapped_column(Float)
    hips: Mapped[Optional[float]] = mapped_column(Float)
    right_thigh: Mapped[Optional[float]] = mapped_column(Float)
    left_thigh: Mapped[Optional[float]] = mapped_column(Float)
    wrist: Mapped[Optional[float]] = mapped_column(Float)
    neck: Mapped[Optional[float]] = mapped_column(Float)
    biceps: Mapped[Optional[float]] = mapped_column(Float)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    __table_args__ = (Index("ix_activity_logs_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID())
    date: Mapped[dt.date] = mapped_column(Date)
    logged_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)
    activity_type: Mapped[str] = mapped_column(String(32))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    kcal_burned: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(12), default="calculated")
    notes: Mapped[Optional[str]] = mapped_column(Text)


class PeptideLog(Base):
    __tablename__ = "peptide_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID(), index=True)
    logged_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)
    drug: Mapped[str] = mapped_column(String(120))
    dose_mg: Mapped[Optional[float]] = mapped_column(Float)
    notes: Mapped[Optional[str]] = mapped_column(Text)


class MemoryFact(Base):
    __tablename__ = "memory_facts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID(), index=True)
    fact: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID(), index=True)
    role: Mapped[str] = mapped_column(String(10))
    provider: Mapped[Optional[str]] = mapped_column(String(16))  # null = legacy anthropic
    content: Mapped[Any] = mapped_column(JSONB)
    display_text: Mapped[Optional[str]] = mapped_column(Text)
    actions: Mapped[Any] = mapped_column(JSONB, default=list)
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, UID(), index=True)
    endpoint: Mapped[str] = mapped_column(String(1024), unique=True)
    p256dh: Mapped[str] = mapped_column(String(255))
    auth: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(TSTZ, default=utcnow)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    user_id: Mapped[int] = mapped_column(Integer, UID(), primary_key=True)
    water_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=90)
    start_hour: Mapped[int] = mapped_column(Integer, default=9)
    end_hour: Mapped[int] = mapped_column(Integer, default=21)
    last_sent_at: Mapped[Optional[dt.datetime]] = mapped_column(TSTZ)


