import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import SessionLocal, check_db
from app.routers import ai, auth, chat, csp, data, diary, notifications, products, profile, tracking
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

for module in (auth, ai, profile, diary, products, tracking, notifications, data, chat, csp):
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
# the only routes meant for search engines; every other page is behind a login (or is an API/redirect) and gets noindex
_PUBLIC_PAGES = {"login", "register", "privacy"}
_IMMUTABLE = "public, max-age=31536000, immutable"
_STATIC = "public, max-age=86400"


class HashedAssets(StaticFiles):
    """Vite names everything in /assets after a content hash, so browsers may cache it forever."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = _IMMUTABLE
        return response


if (_dist / "index.html").is_file():
    if (_dist / "assets").is_dir():
        app.mount("/assets", HashedAssets(directory=_dist / "assets"), name="assets")

    # HEAD is answered too (uptime monitors, crawlers); FileResponse sends the headers without a body
    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(404, "not_found")
        candidate = (_dist / full_path).resolve()
        if full_path and candidate.is_file() and _dist in candidate.parents:
            # the service worker and its registration must be revalidated so a deploy reaches installed PWAs
            if full_path in _REVALIDATE:
                return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
            return FileResponse(candidate, headers={"Cache-Control": _STATIC})
        headers = {"Cache-Control": "no-cache"}
        if full_path.strip("/") not in _PUBLIC_PAGES | {""}:
            headers["X-Robots-Tag"] = "noindex"
        return FileResponse(_dist / "index.html", headers=headers)
