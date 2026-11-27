from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import providers
from app.ai import vision
from app.db import get_db
from app.deps import get_current_user
from app.models import Product, User
from app.schemas import ProductIn, ProductPatch
from app.services import catalog, core

router = APIRouter(prefix="/api/products")

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE = 8 * 1024 * 1024


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [core.product_dict(p, user.id) for p in catalog.search(db, user, q, limit)]


@router.get("/barcode/{code}")
def barcode(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    code = code.strip()
    if not code.isdigit() or not (6 <= len(code) <= 14):
        raise HTTPException(404, "not_found")
    p = catalog.by_barcode(db, user, code)
    if not p:
        raise HTTPException(404, "not_found")
    return core.product_dict(p, user.id)


@router.get("/mine")
def mine(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).where(Product.owner_user_id == user.id).order_by(Product.id.desc()))
    return [core.product_dict(p, user.id) for p in rows]


@router.post("")
def create(body: ProductIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = core.create_product(
        db, user, title=body.title, per100=body.per100.model_dump(),
        **body.model_dump(exclude={"title", "per100"}),
    )
    db.commit()
    return core.product_dict(p, user.id)


def _own(db: Session, user: User, pid: int) -> Product:
    p = db.get(Product, pid)
    if not p or p.owner_user_id != user.id:
        raise HTTPException(404, "not_found")
    return p


@router.patch("/{pid}")
def patch(pid: int, body: ProductPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    data = body.model_dump(exclude_unset=True)
    per100 = data.pop("per100", None)
    for k, v in data.items():
        if v is None and k in ("title", "category", "is_drink"):
            continue
        setattr(p, k, v)
    if per100:
        for k, v in per100.items():
            setattr(p, k, v)
    db.commit()
    return core.product_dict(p, user.id)


@router.delete("/{pid}", status_code=204)
def delete(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, pid))
    db.commit()
    return Response(status_code=204)


@router.post("/from-photo")
async def from_photo(
    image: UploadFile = File(...),
    barcode: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provider, model, client = providers.active(user)  # 402 no_api_key / no_model
    if image.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "unsupported_image_type")
    data = await image.read()
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "image_too_large")
    d = vision.product_from_photo(provider, client, model, data, image.content_type)
    p = core.create_product(
        db, user, title=d["title"], per100=d, source="ai", brand=d.get("brand"),
        barcode=(barcode or "").strip() or None, category=d.get("category"), is_drink=d.get("is_drink"),
        default_portion_g=d.get("default_portion_g") or None,
    )
    db.commit()
    return core.product_dict(p, user.id)
