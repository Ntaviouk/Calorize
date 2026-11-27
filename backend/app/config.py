import os
import sys
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _prepare_libpq(libpq_dir: str) -> None:
    """Windows dev only: make libpq.dll findable for psycopg's pure-python mode."""
    if sys.platform != "win32" or not libpq_dir or not os.path.isdir(libpq_dir):
        return
    if libpq_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = libpq_dir + os.pathsep + os.environ.get("PATH", "")
    try:
        os.add_dll_directory(libpq_dir)
    except (OSError, AttributeError):
        pass


class Settings(BaseSettings):
    secret_key: str = "dev-secret-change-me"
    database_url: str  # required, postgresql only, e.g. postgresql+psycopg://user:pass@host:5432/calorize
    libpq_dir: str = ""  # Windows dev only: folder containing libpq.dll
    data_dir: str = "data"
    google_client_id: str = ""
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_subject: str = "mailto:admin@localhost"
    cookie_secure: bool = False
    frontend_dist: str = "../frontend/dist"
    disable_scheduler: bool = False
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url")
    @classmethod
    def _postgres_only(cls, v: str) -> str:
        v = (v or "").strip()
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if not v.startswith("postgresql"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL (postgresql+psycopg://user:pass@host:5432/dbname)")
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


def load_settings() -> Settings:
    from pydantic import ValidationError

    # libpq must be on PATH before psycopg is imported; read the value from the env or .env
    libpq = os.environ.get("LIBPQ_DIR", "")
    if not libpq:
        try:
            from dotenv import dotenv_values

            libpq = dotenv_values(".env").get("LIBPQ_DIR") or ""
        except Exception:  # noqa: BLE001
            libpq = ""
    _prepare_libpq(libpq)
    try:
        return Settings()
    except ValidationError as e:
        missing = any(err["loc"] == ("database_url",) for err in e.errors())
        msg = (
            "DATABASE_URL is required and must be a PostgreSQL URL, e.g. "
            "postgresql+psycopg://user:password@localhost:5432/calorize"
            if missing
            else str(e)
        )
        raise SystemExit(f"Configuration error: {msg}") from None


settings = load_settings()
