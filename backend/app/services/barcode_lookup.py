"""Barcode lookup chain: local DB -> Open Food Facts -> AI web search -> not found (with hints)."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ai import barcode_web, providers
from app.models import Product, User
from app.services import catalog, core, off

log = logging.getLogger("calorize.barcode")

NOT_FOUND_TTL = 24 * 3600  # the web has nothing for this barcode
ERROR_TTL = 10 * 60  # provider/quota/network failure (per user)
_neg: dict[tuple, float] = {}
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="barcode-ai")


@dataclass
class Result:
    product: Product | None = None
    hint: dict | None = None


def _neg_key(user: User, code: str, error: bool) -> tuple:
    return ("err", user.id, code) if error else ("nf", code)


def _neg_hit(user: User, code: str) -> bool:
    now = time.time()
    for key in (_neg_key(user, code, False), _neg_key(user, code, True)):
        if _neg.get(key, 0) > now:
            return True
    return False


def _neg_add(user: User, code: str, error: bool) -> None:
    now = time.time()
    for k in [k for k, exp in _neg.items() if exp <= now]:
        _neg.pop(k, None)
    _neg[_neg_key(user, code, error)] = now + (ERROR_TTL if error else NOT_FOUND_TTL)


def clear_negative_cache() -> None:
    _neg.clear()


def _hint_from_off(rec: dict | None) -> dict | None:
    if not rec:
        return None
    return {
        "title": rec.get("title"), "brand": rec.get("brand"), "category": rec.get("category"),
        "is_drink": bool(rec.get("is_drink")), "quantity": rec.get("quantity"),
    }


def _ai_lookup(user: User, code: str, hint: dict | None) -> dict | None:
    try:
        provider, model, client = providers.active(user)
    except HTTPException:
        return None  # no key / no model: skip the AI step silently
    if _neg_hit(user, code):
        log.info("barcode %s: AI lookup skipped (negative cache)", code)
        return None
    fut = _pool.submit(barcode_web.lookup, provider, client, model, code, hint)
    try:
        found = fut.result(timeout=barcode_web.AI_BUDGET_S + 2)
    except FutureTimeout:
        log.warning("barcode %s: AI lookup timed out", code)
        _neg_add(user, code, True)
        return None
    except Exception as e:  # noqa: BLE001 - quota/auth/network/refusal must not fail the scan
        log.warning("barcode %s: AI lookup failed: %r", code, e)
        _neg_add(user, code, True)
        return None
    if not found:
        _neg_add(user, code, False)
    return found


def lookup(db: Session, user: User, code: str) -> Result:
    p = catalog.by_barcode_local(db, user, code)
    if p:
        return Result(product=p)

    rec = off.fetch_barcode(code)
    if rec and rec.get("nutrition_complete", True):
        p = catalog.cache_off_product(db, rec)
        db.commit()
        return Result(product=p)
    hint = _hint_from_off(rec)

    found = _ai_lookup(user, code, hint)
    if found:
        p = Product(
            owner_user_id=None, title=found["title"], brand=found["brand"] or (hint or {}).get("brand"),
            barcode=code, category=found["category"], is_drink=found["is_drink"], source="ai", estimated=True,
            source_url=found["source_url"], **{k: found["per100"].get(k, 0) for k in core.NUTRIENTS},
        )
        db.add(p)
        db.commit()
        return Result(product=p)
    return Result(hint=hint)
