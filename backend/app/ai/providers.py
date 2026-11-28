"""Provider registry: per-user keys, model catalogs and key validation for Anthropic and Gemini."""
import re
import time

from fastapi import HTTPException

from app.ai import client as anthropic_client
from app.ai import gemini
from app.security import decrypt_secret

PROVIDERS = ("anthropic", "gemini")

# Static Anthropic catalog: (id, label, description uk/en, price hint, recommended)
ANTHROPIC_MODELS = [
    {
        "id": "claude-opus-5-5", "label": "Claude Opus 5.5", "recommended": False,
        "description": {"uk": "Найрозумніша модель: найточніша з фото, складними запитами й аналізом.",
                        "en": "Most capable model: most accurate with photos, complex requests and analysis."},
        "price_hint": {"uk": "$4 / $20 за 1 млн токенів · ≈ $0.03–0.05 за повідомлення",
                       "en": "$4 / $20 per 1M tokens · ≈ $0.03–0.05 per message"},
    },
    {
        "id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "recommended": False,
        "description": {"uk": "Збалансована: швидка і якісна для щоденного використання.",
                        "en": "Balanced: fast and good quality for everyday use."},
        "price_hint": {"uk": "$2 / $10 за 1 млн токенів · ≈ $0.02 за повідомлення",
                       "en": "$2 / $10 per 1M tokens · ≈ $0.02 per message"},
    },
    {
        "id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "recommended": True,
        "description": {"uk": "Найшвидша й найдешевша: добре для простих записів їжі та води.",
                        "en": "Fastest and cheapest: great for simple food and water logging."},
        "price_hint": {"uk": "$0.10 / $0.50 за 1 млн токенів · ≈ $0.001 за повідомлення",
                       "en": "$0.10 / $0.50 per 1M tokens · ≈ $0.001 per message"},
    },
]

GEMINI_PRICE_HINT = {"uk": "Безкоштовний рівень (з лімітами запитів)", "en": "Free tier (rate-limited)"}
GEMINI_EXCLUDE = (
    "embedding", "tts", "image", "live", "audio", "imagen", "veo", "robotics", "computer-use", "aqa",
    "nano-banana", "omni",
)
GEMINI_MIN_VERSION = 3  # Google returns 404 "no longer available to new users" for older generations
GEMINI_TTL = 3600
_gemini_cache: dict[tuple[int, str], tuple[float, list[dict]]] = {}


def model_provider(model_id: str | None) -> str | None:
    """Which provider a model id belongs to (by naming convention)."""
    if not model_id:
        return None
    if model_id.startswith("claude-"):
        return "anthropic"
    if model_id.startswith("gemini-"):
        return "gemini"
    return None


def key_enc(user, provider: str) -> str | None:
    return user.anthropic_key_enc if provider == "anthropic" else user.gemini_key_enc


def key_hint(user, provider: str) -> str | None:
    return user.anthropic_key_hint if provider == "anthropic" else user.gemini_key_hint


def set_key(user, provider: str, enc: str | None, hint: str | None) -> None:
    if provider == "anthropic":
        user.anthropic_key_enc, user.anthropic_key_hint = enc, hint
    else:
        user.gemini_key_enc, user.gemini_key_hint = enc, hint


def validate_key(provider: str, api_key: str) -> bool:
    if provider == "anthropic":
        return anthropic_client.validate_api_key(api_key)
    return gemini.validate_api_key(api_key)


def api_key_for(user, provider: str) -> str:
    key = decrypt_secret(key_enc(user, provider))
    if not key:
        raise HTTPException(402, "no_api_key")
    return key


def client_for(user, provider: str):
    key = api_key_for(user, provider)
    return anthropic_client.make_client(key) if provider == "anthropic" else gemini.make_client(key)


def active(user) -> tuple[str, str, object]:
    """(provider, model, client) for the user's active setup; 402 no_api_key / no_model."""
    provider = user.ai_provider
    if provider not in PROVIDERS:
        raise HTTPException(402, "no_api_key")
    client = client_for(user, provider)  # 402 no_api_key
    if not user.ai_model:
        raise HTTPException(402, "no_model")
    return provider, user.ai_model, client


# ----------------------------------------------------------------- model catalogs
def _loc(user) -> str:
    return "en" if getattr(user, "locale", "uk") == "en" else "uk"


def _version(model_id: str) -> float:
    m = re.match(r"gemini-(\d+(?:\.\d+)?)", model_id)
    return float(m.group(1)) if m else 0.0


def _gemini_models(user) -> list[dict]:
    api_key = api_key_for(user, "gemini")
    ck = (user.id, user.gemini_key_enc or "")
    hit = _gemini_cache.get(ck)
    if hit and time.time() - hit[0] < GEMINI_TTL:
        return hit[1]
    out = []
    for m in gemini.list_models(api_key):
        mid = (m.name or "").removeprefix("models/")
        if not mid.startswith("gemini-") or any(x in mid for x in GEMINI_EXCLUDE):
            continue
        if "generateContent" not in (m.supported_actions or []):
            continue
        if _version(mid) < GEMINI_MIN_VERSION:  # 2.x is retired for new users but still listed
            continue
        out.append({"id": mid, "label": m.display_name or mid, "description": (m.description or "").strip()})
    # newest first; within one generation: pro, flash, flash-lite, then the rest
    def tier(i: str) -> int:
        return 0 if "pro" in i else 1 if "lite" not in i and "flash" in i else 2 if "flash" in i else 3

    out.sort(key=lambda x: (-_version(x["id"]), tier(x["id"]), x["id"]))
    # recommended: newest stable flash-lite (fast, rarely overloaded on the free tier), else newest stable flash
    rec = None
    for pool in ([x for x in out if "flash-lite" in x["id"]], [x for x in out if "flash" in x["id"] and "lite" not in x["id"]]):
        stable = [x for x in pool if not re.search(r"preview|exp|latest", x["id"])]
        rec = max(stable, key=lambda x: _version(x["id"]), default=None)
        if rec:
            break
    for x in out:
        x["recommended"] = x is rec
    _gemini_cache[ck] = (time.time(), out)
    return out


def list_models(user, provider: str) -> list[dict]:
    loc = _loc(user)
    api_key_for(user, provider)  # 402 no_api_key
    if provider == "anthropic":
        return [
            {"id": m["id"], "label": m["label"], "description": m["description"][loc],
             "price_hint": m["price_hint"][loc], "recommended": m["recommended"]}
            for m in ANTHROPIC_MODELS
        ]
    return [
        {"id": m["id"], "label": m["label"], "description": m["description"][:200],
         "price_hint": GEMINI_PRICE_HINT[loc], "recommended": m["recommended"]}
        for m in _gemini_models(user)
    ]


def model_is_valid(user, provider: str, model_id: str) -> bool:
    if provider == "anthropic":
        return any(m["id"] == model_id for m in ANTHROPIC_MODELS)
    return any(m["id"] == model_id for m in _gemini_models(user))
