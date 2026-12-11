from datetime import date as date_t
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import (
    ActivityLog,
    BodyMeasurement,
    MemoryFact,
    PeptideLog,
    User,
    WaterLog,
    WeightLog,
    utcnow,
)
from app.schemas import ActivityIn, MeasurementIn, MemoryIn, PeptideIn, WaterIn, WeightIn
from app.services import calc, core

router = APIRouter(prefix="/api")


def _owned(db: Session, model, user: User, oid: int):
    obj = db.get(model, oid)
    if not obj or obj.user_id != user.id:
        raise HTTPException(404, "not_found")
    return obj


# ---------------------------------------------------------------- water
@router.post("/water")
def add_water(body: WaterIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = core.add_water(db, user, body.date, body.ml)
    db.commit()
    return core.water_dict(w)


@router.get("/water/{day}")
def get_water(day: date_t, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logs = db.scalars(
        select(WaterLog).where(WaterLog.user_id == user.id, WaterLog.date == day).order_by(WaterLog.id)
    )
    return {"logs": [core.water_dict(w) for w in logs], **core.water_summary(db, user, day)}


@router.delete("/water/{wid}", status_code=204)
def delete_water(wid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, WaterLog, user, wid))
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- weight
def _weight(w: WeightLog) -> dict:
    return {"date": w.date.isoformat(), "kg": w.kg, "source": w.source}


@router.get("/weight")
def list_weight(
    days: int = Query(90, ge=1, le=3650), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    start = core.user_today(user) - timedelta(days=days - 1)
    rows = db.scalars(
        select(WeightLog).where(WeightLog.user_id == user.id, WeightLog.date >= start).order_by(WeightLog.date)
    )
    return [_weight(w) for w in rows]


@router.post("/weight")
def post_weight(body: WeightIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = core.set_weight(db, user, body.date, body.kg)
    db.commit()
    return _weight(w)


@router.delete("/weight/{day}", status_code=204)
def delete_weight(day: date_t, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.scalar(select(WeightLog).where(WeightLog.user_id == user.id, WeightLog.date == day))
    if not w:
        raise HTTPException(404, "not_found")
    db.delete(w)
    db.flush()
    core.recompute_profile(db, user)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- measurements
@router.get("/measurements")
def list_measurements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(BodyMeasurement)
        .where(BodyMeasurement.user_id == user.id)
        .order_by(BodyMeasurement.date.desc(), BodyMeasurement.id.desc())
    )
    return [core.measurement_dict(m) for m in rows]


@router.post("/measurements")
def post_measurement(body: MeasurementIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"date", "weight_kg", "clear_fields"})
    m = core.save_measurement(db, user, body.date, data, body.weight_kg, body.clear_fields)
    db.commit()
    return core.measurement_dict(m)


@router.delete("/measurements/{mid}", status_code=204)
def delete_measurement(mid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, BodyMeasurement, user, mid))
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- activities
@router.get("/activities/types")
def activity_types(user: User = Depends(get_current_user)):
    return [
        {"key": k, "met": met, "label_uk": uk, "label_en": en, "icon": icon}
        for k, (met, uk, en, icon) in calc.ACTIVITY_TYPES.items()
    ]


@router.get("/activities")
def list_activities(
    date: date_t | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    day = date or core.user_today(user)
    return [core.activity_dict(a) for a in core.day_activities(db, user, day)]


@router.post("/activities")
def post_activity(body: ActivityIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = core.add_activity(
        db, user, body.date, body.activity_type, body.duration_minutes, body.kcal_burned, body.notes
    )
    db.commit()
    return core.activity_dict(a)


@router.delete("/activities/{aid}", status_code=204)
def delete_activity(aid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, ActivityLog, user, aid))
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- peptides
def _peptide(p: PeptideLog) -> dict:
    return {
        "id": p.id, "logged_at": core.iso_z(p.logged_at), "drug": p.drug, "dose_mg": p.dose_mg, "notes": p.notes,
    }


@router.get("/peptides")
def list_peptides(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PeptideLog).where(PeptideLog.user_id == user.id).order_by(PeptideLog.logged_at.desc()))
    return [_peptide(p) for p in rows]


@router.post("/peptides")
def post_peptide(body: PeptideIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logged = body.logged_at
    if logged and logged.tzinfo is None:
        from datetime import timezone

        logged = logged.replace(tzinfo=timezone.utc)
    p = PeptideLog(
        user_id=user.id, drug=body.drug.strip(), dose_mg=body.dose_mg, notes=body.notes, logged_at=logged or utcnow()
    )
    db.add(p)
    db.commit()
    return _peptide(p)


@router.delete("/peptides/{pid}", status_code=204)
def delete_peptide(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, PeptideLog, user, pid))
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- stats
@router.get("/stats")
def stats(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return core.stats_payload(db, user, days)


# ---------------------------------------------------------------- memory
def _fact(f: MemoryFact) -> dict:
    return {"id": f.id, "fact": f.fact, "created_at": core.iso_z(f.created_at)}


@router.get("/memory")
def list_memory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MemoryFact).where(MemoryFact.user_id == user.id).order_by(MemoryFact.id))
    return [_fact(f) for f in rows]


@router.post("/memory")
def add_memory(body: MemoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = MemoryFact(user_id=user.id, fact=body.fact.strip())
    db.add(f)
    db.commit()
    return _fact(f)


@router.delete("/memory/{fid}", status_code=204)
def delete_memory(fid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, MemoryFact, user, fid))
    db.commit()
    return Response(status_code=204)
