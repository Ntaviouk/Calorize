import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import SessionLocal, check_db
from app.routers import ai, auth, chat, data, diary, notifications, products, profile, tracking
from app.seed.catalog import seed_catalog

log = logging.getLogger("calorize")


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as db:
        try:
            seed_catalog(db)
        except Exception:  # noqa: BLE001 - e.g. migrations not applied yet
            log.exception("catalog seeding failed (did you run `alembic upgrade head`?)")
    scheduler = None
    if not settings.disable_scheduler:
        from apscheduler.schedulers.background import BackgroundScheduler

        from app.services import push

        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(push.scheduled_job, "interval", minutes=5, id="water_reminders", coalesce=True)
        scheduler.start()
    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)


app = FastAPI(title="Calorize", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, ai, profile, diary, products, tracking, notifications, data, chat):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    try:
        check_db()
    except Exception:  # noqa: BLE001
        log.exception("health check: database unreachable")
        return JSONResponse({"status": "unavailable", "db": "down"}, status_code=503)
    return {"status": "ok", "db": "up"}


# ---- SPA (built frontend) -------------------------------------------------
_dist = Path(settings.frontend_dist).resolve()
_REVALIDATE = {"sw.js", "registerSW.js", "manifest.webmanifest"}
if (_dist / "index.html").is_file():
    if (_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(404, "not_found")
        candidate = (_dist / full_path).resolve()
        if full_path and candidate.is_file() and _dist in candidate.parents:
            # the service worker and its registration must be revalidated so a deploy reaches installed PWAs
            if full_path in _REVALIDATE:
                return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})
