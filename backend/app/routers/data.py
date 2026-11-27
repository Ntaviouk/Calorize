import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.services import export

router = APIRouter(prefix="/api")

MAX_IMPORT_BYTES = 20 * 1024 * 1024


@router.get("/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    body = json.dumps(export.build_export(db, user), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="calorize-data.json"'},
    )


@router.post("/import")
async def import_data(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Accepts the export file either as a raw JSON body or as multipart (`file` field)."""
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/"):
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(422, "file field is required")
        raw = await upload.read()
    else:
        raw = await request.body()
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(413, "file_too_large")
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(422, "invalid_json")
    if not isinstance(data, dict) or "food_intake" not in data and "account" not in data:
        raise HTTPException(422, "not_a_calorize_export")
    return export.import_data(db, user, data)
