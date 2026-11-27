"""Thin wrapper around the official Anthropic SDK (per-user API key)."""
import anthropic
from fastapi import HTTPException

# Server-side refusal fallbacks: on a policy decline the API re-runs the request on a fallback
# model inside the same call. "default" routes by refusal category (no model list to maintain).
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def make_client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120.0)


def client_for(user):
    """Anthropic client for this user's own (decrypted) key; 402 no_api_key if absent."""
    from app.security import decrypt_secret

    key = decrypt_secret(user.anthropic_key_enc)
    if not key:
        raise HTTPException(402, "no_api_key")
    return make_client(key)


def validate_api_key(api_key: str) -> bool:
    """Cheap validation: list models. False if the key is rejected."""
    try:
        make_client(api_key).models.list(limit=1)
        return True
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return False
    except anthropic.RateLimitError:
        return True  # key is valid, merely throttled
    except anthropic.APIStatusError:
        return False
    except anthropic.APIConnectionError:
        raise HTTPException(400, "anthropic_error: could not reach the Anthropic API")


def create_message(client, **params):
    """Single Messages API call with refusal fallbacks enabled."""
    return client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **params)


def map_error(e: Exception) -> HTTPException:
    if isinstance(e, anthropic.AuthenticationError):
        return HTTPException(400, "anthropic_error: invalid API key")
    if isinstance(e, anthropic.RateLimitError):
        return HTTPException(400, "anthropic_error: rate limit reached, try again in a minute")
    if isinstance(e, anthropic.APIStatusError):
        return HTTPException(400, f"anthropic_error: {getattr(e, 'message', str(e))}")
    if isinstance(e, anthropic.APIConnectionError):
        return HTTPException(400, "anthropic_error: could not reach the Anthropic API")
    return HTTPException(400, f"anthropic_error: {e}")


API_ERRORS = (anthropic.APIStatusError, anthropic.APIConnectionError)
