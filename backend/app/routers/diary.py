from datetime import date as date_t

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import FoodEntryIn, FoodEntryPatch
from app.services import core

router = APIRouter(prefix="/api")


# NB: /diary/week must be declared before /diary/{day}
@router.get("/diary/week")
def diary_week(date: date_t | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return core.week_payload(db, user, date or core.user_today(user))


@router.get("/diary/{day}")
def diary_day(day: date_t, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return core.diary_payload(db, user, day)


@router.post("/food-entries")
def create_entry(body: FoodEntryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.product_id is not None:
        product = core.accessible_product(db, user, body.product_id)
        if not product:
            raise HTTPException(404, "product_not_found")
        e = core.add_food_entry(
            db, user, day=body.date, meal=body.meal, grams=body.grams, product=product,
            approximate=body.approximate,
        )
    else:
        if not body.product or body.calories is None:
            raise HTTPException(422, "product and calories are required without product_id")
        manual = body.model_dump()
        e = core.add_food_entry(
            db, user, day=body.date, meal=body.meal, grams=body.grams, manual=manual, approximate=body.approximate
        )
    db.commit()
    return core.entry_dict(e)


@router.patch("/food-entries/{entry_id}")
def patch_entry(
    entry_id: int, body: FoodEntryPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    e = core.get_entry(db, user, entry_id)
    core.update_food_entry(db, e, body.grams, body.meal, body.date)
    db.commit()
    return core.entry_dict(e)


@router.delete("/food-entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(core.get_entry(db, user, entry_id))
    db.commit()
    return Response(status_code=204)
