import re
from datetime import date as date_t

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai import loop
from app.db import get_db
from app.deps import get_current_user
from app.models import ChatMessage, User
from app.services import core

router = APIRouter(prefix="/api/chat")

MAX_IMAGE = 8 * 1024 * 1024
MAX_IMAGES = 5
IMAGE_NAME = re.compile(r"^u(\d+)_[0-9a-f]{32}\.(jpg|png|webp)$")


@router.get("/messages")
def list_messages(
    limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.user_id == user.id, ChatMessage.display_text.is_not(None))
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
    )[::-1]
    return [loop.message_dict(m) for m in rows]


@router.post("")
async def chat(
    text: str = Form(default=""),
    image: UploadFile | None = File(default=None),  # legacy single photo
    images: list[UploadFile] = File(default=[]),
    date: date_t | None = Form(default=None),
    meal: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    text = (text or "").strip()
    if len(text) > 4000:
        raise HTTPException(422, "text_too_long")
    if meal is not None and meal not in (1, 2, 3, 4):
        raise HTTPException(422, "invalid_meal")
    uploads = [f for f in [image, *images] if f is not None and f.filename]
    if len(uploads) > MAX_IMAGES:
        raise HTTPException(422, "too_many_images")
    imgs = []
    for f in uploads:
        data = await f.read()
        if len(data) > MAX_IMAGE:
            raise HTTPException(413, "image_too_large")
        sniffed = loop.sniff_image(data)
        if not sniffed:
            raise HTTPException(415, "unsupported_image_type")
        imgs.append((data, sniffed[0], sniffed[1]))
    if not text and not imgs:
        raise HTTPException(422, "empty_message")
    # the model call is blocking; run in a worker thread so the event loop stays free
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(loop.run_chat, db, user, text, imgs, date or core.user_today(user), meal)


@router.delete("/messages", status_code=204)
def clear(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for m in db.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.role == "user")):
        if isinstance(m.content, list):
            for b in m.content:
                if isinstance(b, dict) and b.get("type") == "image_ref" and IMAGE_NAME.match(b.get("name", "")):
                    (loop.images_dir() / b["name"]).unlink(missing_ok=True)
    db.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))
    db.commit()
    return Response(status_code=204)


@router.get("/images/{name}")
def image(name: str, user: User = Depends(get_current_user)):
    m = IMAGE_NAME.match(name)
    if not m or int(m.group(1)) != user.id:
        raise HTTPException(404, "not_found")
    path = loop.images_dir() / name
    if not path.is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})
