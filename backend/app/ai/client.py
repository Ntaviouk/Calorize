"""Thin wrapper around the official Anthropic SDK (per-user API key)."""
import anthropic
from fastapi import HTTPException

# Server-side refusal fallbacks: on a policy decline the API re-runs the request on a fallback
# model inside the same call. "default" routes by refusal category (no model list to maintain).
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Thinking-block signatures are bound to the exact conversation prefix. With this beta a block whose
# prefix changed (old rows, photo placeholder, sliding history window) is dropped instead of a 400.
THINKING_BINDING_BETA = "thinking-binding-controls-2026-08-01"
THINKING_DROP_BLOCKS = {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}


def make_client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120.0)


def validate_api_key(api_key: str) -> bool:
    """Cheap validation: list models. False if the key is rejected."""
    client = make_client(api_key)  # keep a reference for the duration of the request
    try:
        client.models.list(limit=1)
        return True
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return False
    except anthropic.RateLimitError:
        return True  # key is valid, merely throttled
    except anthropic.APIStatusError:
        return False
    except anthropic.APIConnectionError:
        raise HTTPException(400, "ai_error: could not reach the Anthropic API")


def create_message(client, **params):
    """Single Messages API call with refusal fallbacks enabled."""
    return client.beta.messages.create(betas=[FALLBACK_BETA, THINKING_BINDING_BETA], fallbacks="default", **params)


def _api_message(e: anthropic.APIStatusError) -> str:
    """The API's own error message when the body has one, not the SDK's "Error code: 503 - {...}" wrapper."""
    body = getattr(e, "body", None)
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        if isinstance(inner.get("message"), str) and inner["message"].strip():
            return inner["message"].strip()
    return str(getattr(e, "message", None) or e)


def map_error(e: Exception) -> HTTPException:
    if isinstance(e, anthropic.AuthenticationError):
        return HTTPException(400, "ai_error: invalid API key")
    if isinstance(e, anthropic.RateLimitError):
        return HTTPException(400, "ai_error: rate limit reached, try again in a minute")
    if isinstance(e, anthropic.APIStatusError):
        return HTTPException(400, f"ai_error: {_api_message(e)[:300]}")
    if isinstance(e, anthropic.APIConnectionError):
        return HTTPException(400, "ai_error: could not reach the Anthropic API")
    return HTTPException(400, f"ai_error: {e}")


API_ERRORS = (anthropic.APIStatusError, anthropic.APIConnectionError)