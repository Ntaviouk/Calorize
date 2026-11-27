from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import client as ai_client
from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import ApiKeyIn, GoogleIn, LoginIn, MePatch, RegisterIn
from app.security import (
    COOKIE_NAME,
    SESSION_DAYS,
    create_session_token,
    encrypt_secret,
    hash_password,
    verify_password,
)
from app.services import core, google_auth

router = APIRouter(prefix="/api")


def me_dict(db: Session, user: User) -> dict:
    p = core.get_profile(db, user)
    has_profile = bool(p.sex and p.growth_cm and p.birthday_date and p.activity_coefficient
                       and core.current_weight(db, user.id))
    has_key = bool(user.anthropic_key_enc)
    has_goal = bool(p.goal)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "locale": user.locale,
        "timezone": user.timezone,
        "registered_at": core.iso_z(user.registered_at),
        "has_api_key": has_key,
        "api_key_hint": user.anthropic_key_hint,
        "ai_model": user.ai_model,
        "onboarding": {
            "has_api_key": has_key,
            "has_profile": has_profile,
            "has_goal": has_goal,
            "onboarded": p.onboarded_at is not None,
        },
    }


def _set_cookie(resp: Response, user: User):
    resp.set_cookie(
        COOKIE_NAME,
        create_session_token(user.id),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def _new_user(db: Session, **kw) -> User:
    user = User(ai_model=settings.default_ai_model, **kw)
    db.add(user)
    db.flush()
    core.get_profile(db, user)
    return user


@router.get("/auth/config")
def auth_config():
    return {"google_client_id": settings.google_client_id or None}


@router.post("/auth/register")
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "email_taken")
    user = _new_user(db, name=body.name.strip(), email=body.email, password_hash=hash_password(body.password))
    db.commit()
    _set_cookie(response, user)
    return me_dict(db, user)


@router.post("/auth/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "invalid_credentials")
    _set_cookie(response, user)
    return me_dict(db, user)


@router.post("/auth/google")
def google_login(body: GoogleIn, response: Response, db: Session = Depends(get_db)):
    if not settings.google_client_id:
        raise HTTPException(400, "google_not_configured")
    try:
        claims = google_auth.verify_google_credential(body.credential)
    except Exception:
        raise HTTPException(401, "invalid_google_token")
    sub, email = claims.get("sub"), (claims.get("email") or "").lower()
    if not sub or not email or claims.get("email_verified") is False:
        raise HTTPException(401, "invalid_google_token")
    user = db.scalar(select(User).where(User.google_sub == sub)) or db.scalar(select(User).where(User.email == email))
    if user:
        if not user.google_sub:
            user.google_sub = sub
    else:
        user = _new_user(db, name=claims.get("name") or email.split("@")[0], email=email, google_sub=sub)
    db.commit()
    _set_cookie(response, user)
    return me_dict(db, user)


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    response.status_code = 204
    return response


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return me_dict(db, user)


@router.patch("/me")
def patch_me(body: MePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    if "email" in data and data["email"] != user.email:
        if db.scalar(select(User).where(User.email == data["email"])):
            raise HTTPException(409, "email_taken")
    if "timezone" in data:
        try:
            from zoneinfo import ZoneInfo

            ZoneInfo(data["timezone"])
        except Exception:
            raise HTTPException(422, "invalid_timezone")
    for k, v in data.items():
        setattr(user, k, v)
    db.commit()
    return me_dict(db, user)


@router.delete("/me", status_code=204)
def delete_me(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(user)  # FK ON DELETE CASCADE removes everything user-owned
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


@router.put("/me/api-key")
def put_api_key(body: ApiKeyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = body.api_key.strip()
    if not ai_client.validate_api_key(key):
        raise HTTPException(400, "invalid_api_key")
    user.anthropic_key_enc = encrypt_secret(key)
    user.anthropic_key_hint = f"{key[:7]}…{key[-4:]}"
    db.commit()
    return me_dict(db, user)


@router.delete("/me/api-key")
def delete_api_key(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.anthropic_key_enc = None
    user.anthropic_key_hint = None
    db.commit()
    return me_dict(db, user)
