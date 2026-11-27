from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import NotificationPreference, PushSubscription, User
from app.schemas import PrefsIn, SubscribeIn, UnsubscribeIn
from app.services import push

router = APIRouter(prefix="/api/notifications")


def _prefs(db: Session, user: User) -> NotificationPreference:
    p = db.get(NotificationPreference, user.id)
    if not p:
        p = NotificationPreference(
            user_id=user.id, water_enabled=False, interval_minutes=90, start_hour=9, end_hour=21
        )
        db.add(p)
        db.flush()
    return p


def _prefs_dict(p: NotificationPreference) -> dict:
    return {
        "water_enabled": p.water_enabled,
        "interval_minutes": p.interval_minutes,
        "start_hour": p.start_hour,
        "end_hour": p.end_hour,
    }


@router.get("/vapid-public-key")
def vapid_key(user: User = Depends(get_current_user)):
    return {"key": push.public_key()}


@router.post("/subscribe", status_code=204)
def subscribe(body: SubscribeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # an endpoint belongs to whoever subscribed last (e.g. a different account logged in on the same browser)
    stmt = pg_insert(PushSubscription).values(
        user_id=user.id, endpoint=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth
    )
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[PushSubscription.endpoint],
            set_={"user_id": stmt.excluded.user_id, "p256dh": stmt.excluded.p256dh, "auth": stmt.excluded.auth},
        )
    )
    db.commit()
    return Response(status_code=204)


@router.post("/unsubscribe", status_code=204)
def unsubscribe(body: UnsubscribeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sub = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id)
    )
    if sub:
        db.delete(sub)
        db.commit()
    return Response(status_code=204)


@router.get("/preferences")
def get_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _prefs(db, user)
    db.commit()
    return _prefs_dict(p)


@router.put("/preferences")
def put_prefs(body: PrefsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.end_hour <= body.start_hour:
        raise HTTPException(422, "end_hour must be after start_hour")
    p = _prefs(db, user)
    p.water_enabled = body.water_enabled
    p.interval_minutes = body.interval_minutes
    p.start_hour = body.start_hour
    p.end_hour = body.end_hour
    db.commit()
    return _prefs_dict(p)


@router.post("/test")
def test_push(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.scalar(select(PushSubscription.id).where(PushSubscription.user_id == user.id).limit(1)):
        raise HTTPException(400, "no_subscription")
    body = "Тестове сповіщення 💧" if user.locale != "en" else "Test notification 💧"
    sent = push.send_to_user(db, user, {"title": "Calorize", "body": body, "url": "/"})
    return {"sent": sent}
