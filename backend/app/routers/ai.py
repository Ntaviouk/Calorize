from typing import Literal

from fastapi import APIRouter, Depends
from app.ai import providers
from app.deps import get_current_user
from app.models import User

router = APIRouter(prefix="/api/ai")


@router.get("/models")
def list_models(provider: Literal["anthropic", "gemini"], user: User = Depends(get_current_user)):
    """Models the user may choose from: static for Anthropic, fetched live (cached 1 h) for Gemini."""
    return providers.list_models(user, provider)  # 402 no_api_key without a key for that provider
