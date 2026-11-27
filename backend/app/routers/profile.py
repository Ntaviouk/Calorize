from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import User, utcnow
from app.routers.auth import me_dict
from app.schemas import ProfilePatch
from app.services import core

router = APIRouter(prefix="/api")

NON_NULLABLE = {
    "unit_weight", "unit_portion", "unit_length", "unit_volume", "unit_energy", "theme", "water_portions",
}


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = core.profile_dict(db, user)
    db.commit()
    return data


@router.put("/profile")
def put_profile(body: ProfilePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = core.get_profile(db, user)
    data = body.model_dump(exclude_unset=True)
    weight = data.pop("current_weight_kg", None)
    for k, v in data.items():
        if v is None and k in NON_NULLABLE:
            continue
        setattr(p, k, v)
    if p.goal and not p.pace:
        p.pace = "confident"
    if weight:
        core.set_weight(db, user, core.user_today(user), weight)
    core.recompute_profile(db, user)
    db.commit()
    return core.profile_dict(db, user)


@router.post("/profile/complete-onboarding")
def complete_onboarding(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = core.get_profile(db, user)
    core.recompute_profile(db, user)
    p.onboarded_at = utcnow()
    p.onboarding_step = None
    db.commit()
    return me_dict(db, user)


@router.get("/plan")
def get_plan(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return core.build_plan(db, user)
