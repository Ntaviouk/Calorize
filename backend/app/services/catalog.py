"""Product catalog: local search + Open Food Facts fallback with caching."""
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Product, User, normalize_text
from app.services import off
from app.services.core import NUTRIENTS


def search_local(db: Session, user: User, q: str, limit: int = 20) -> list[Product]:
    tokens = [t for t in normalize_text(q).split() if t]
    stmt = select(Product).where(or_(Product.owner_user_id.is_(None), Product.owner_user_id == user.id))
    if tokens:
        stmt = stmt.where(and_(*[Product.search_text.contains(t, autoescape=True) for t in tokens]))
    rows = list(db.scalars(stmt.limit(300)))
    nq = normalize_text(q).strip()

    def rank(p: Product):
        title = normalize_text(p.title)
        return (
            0 if p.owner_user_id == user.id else 1,
            0 if title == nq else 1 if title.startswith(nq) else 2 if nq in title else 3,
            len(p.title),
        )

    rows.sort(key=rank)
    return rows[:limit]


def cache_off_product(db: Session, mapped: dict) -> Product:
    """Insert (or reuse by barcode) an OFF product as a global cached product."""
    code = mapped.get("barcode")
    if code:
        existing = db.scalar(
            select(Product).where(Product.barcode == code, Product.owner_user_id.is_(None), Product.source == "off")
        )
        if existing:
            return existing
    p = Product(
        owner_user_id=None,
        title=mapped["title"],
        title_en=mapped.get("title_en"),
        brand=mapped.get("brand"),
        barcode=code,
        category=mapped.get("category") or "other",
        is_drink=bool(mapped.get("is_drink")),
        source="off",
        **{k: mapped["per100"].get(k, 0) for k in NUTRIENTS},
    )
    db.add(p)
    db.flush()
    return p


def search(db: Session, user: User, q: str, limit: int = 20) -> list[Product]:
    local = search_local(db, user, q, limit)
    if len(local) >= 5 or len(q.strip()) < 3:
        return local
    seen = {p.id for p in local}
    for m in off.search_products(q, limit):
        p = cache_off_product(db, m)
        if p.id not in seen:
            local.append(p)
            seen.add(p.id)
    db.commit()
    return local[:limit]


def by_barcode_local(db: Session, user: User, code: str) -> Product | None:
    """The user's own product with this barcode first, then global ones (verified before AI estimates)."""
    rows = list(
        db.scalars(
            select(Product).where(
                Product.barcode == code, or_(Product.owner_user_id.is_(None), Product.owner_user_id == user.id)
            )
        )
    )
    if not rows:
        return None
    rows.sort(key=lambda p: (0 if p.owner_user_id == user.id else 1, 1 if p.estimated else 0, p.id))
    return rows[0]