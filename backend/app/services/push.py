"""Web Push (VAPID) + water reminder job."""
import base64
import json
import logging
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import NotificationPreference, PushSubscription, User
from app.services import core

log = logging.getLogger("calorize.push")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _generate() -> dict:
    v = Vapid()
    v.generate_keys()
    priv = v.private_key.private_numbers().private_value.to_bytes(32, "big")
    pub = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"private_key": _b64(priv), "public_key": _b64(pub)}


def get_vapid() -> dict:
    """VAPID keys from env, else data/vapid.json (auto-generated on first use)."""
    if settings.vapid_private_key and settings.vapid_public_key:
        return {"private_key": settings.vapid_private_key, "public_key": settings.vapid_public_key}
    path = settings.data_path / "vapid.json"
    if path.exists():
        try:
            data = json.loads(path.read_text())
            if data.get("private_key") and data.get("public_key"):
                return data
        except ValueError:
            pass
    data = _generate()
    path.write_text(json.dumps(data))
    return data


def public_key() -> str:
    return get_vapid()["public_key"]


def _send(sub: PushSubscription, payload: dict) -> bool | None:
    """True sent, False dead subscription (404/410), None transient failure."""
    keys = get_vapid()
    vapid = Vapid.from_raw(keys["private_key"].encode())
    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=vapid,
            vapid_claims={"sub": settings.vapid_subject},
            timeout=10,
        )
        return True
    except WebPushException as e:
        status = getattr(e.response, "status_code", None)
        if status in (404, 410):
            return False
        log.warning("push failed: %s", e)
        return None
    except Exception as e:  # noqa: BLE001
        log.warning("push error: %s", e)
        return None


def send_to_user(db: Session, user: User, payload: dict) -> int:
    sent = 0
    for sub in list(db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id))):
        res = _send(sub, payload)
        if res is True:
            sent += 1
        elif res is False:
            db.delete(sub)
    db.commit()
    return sent


def reminder_payload(user: User, remaining_ml: int) -> dict:
    if user.locale == "en":
        body = f"Time to drink some water 💧 {remaining_ml} ml left to your goal"
    else:
        body = f"Час випити води 💧 Ще {remaining_ml} мл до цілі"
    return {"title": "Calorize", "body": body, "url": "/"}


def send_water_reminders(db: Session, now_utc: datetime | None = None) -> int:
    now_utc = now_utc or datetime.now(timezone.utc)
    naive_now = now_utc.replace(tzinfo=None)
    sent_total = 0
    prefs = db.scalars(select(NotificationPreference).where(NotificationPreference.water_enabled.is_(True)))
    for pref in list(prefs):
        user = db.get(User, pref.user_id)
        if not user:
            continue
        local = now_utc.astimezone(core.user_tz(user))
        if not (pref.start_hour <= local.hour < pref.end_hour):
            continue
        if pref.last_sent_at and naive_now - pref.last_sent_at < timedelta(minutes=pref.interval_minutes):
            continue
        w = core.water_summary(db, user, local.date())
        remaining = w["goal_ml"] - w["total_ml"]
        if remaining <= 0:
            continue
        if send_to_user(db, user, reminder_payload(user, remaining)):
            pref.last_sent_at = naive_now
            db.commit()
            sent_total += 1
    return sent_total


def scheduled_job():
    from app.db import SessionLocal

    with SessionLocal() as db:
        try:
            send_water_reminders(db)
        except Exception:  # noqa: BLE001
            log.exception("water reminder job failed")
