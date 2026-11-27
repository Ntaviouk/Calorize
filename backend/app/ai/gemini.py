"""Google Gemini via the official `google-genai` SDK (per-user API key)."""
import json
import logging

from fastapi import HTTPException
from google import genai
from google.genai import errors, types

from app.ai.tools import gemini_declarations, to_gemini_schema

log = logging.getLogger("calorize.gemini")

BLOCK_FINISH = {
    "SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT",
}


def make_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=120_000))


def _is_auth_error(e: errors.APIError) -> bool:
    msg = (e.message or "").lower()
    return e.code in (401, 403) or (e.code == 400 and ("api key" in msg or "api_key" in msg))


def map_error(e: Exception) -> HTTPException:
    if isinstance(e, errors.APIError):
        if _is_auth_error(e):
            return HTTPException(400, "ai_error: invalid API key")
        if e.code == 429:
            return HTTPException(400, "ai_error: rate limit or quota reached, try again later")
        return HTTPException(400, f"ai_error: {(e.message or str(e))[:300]}")
    return HTTPException(400, "ai_error: could not reach the Gemini API")


def validate_api_key(api_key: str) -> bool:
    """List models (first page only). False if the key is rejected."""
    # Keep a reference to the client: a temporary genai.Client is garbage-collected (and closes its
    # HTTP session) before the request is sent -> "Cannot send a request, as the client has been closed".
    client = make_client(api_key)
    try:
        client.models.list(config=types.ListModelsConfig(page_size=1))
        return True
    except errors.APIError as e:
        log.warning("Gemini key validation failed: %s %s", e.code, (e.message or "")[:300])
        if e.code == 429:
            return True
        if e.code < 500:
            return False
        raise map_error(e)
    except Exception as e:  # noqa: BLE001 - network problems
        log.warning("Gemini key validation error: %r", e)
        raise map_error(e)


def list_models(api_key: str) -> list:
    """All models visible to this key (types.Model objects)."""
    client = make_client(api_key)  # see validate_api_key: must outlive the request
    try:
        return list(client.models.list(config=types.ListModelsConfig(page_size=100)))
    except Exception as e:  # noqa: BLE001
        log.warning("Gemini list models failed: %r", e)
        raise map_error(e)


def generate(client, **kwargs):
    """One generate_content call; SDK/network errors become HTTP 400 `ai_error: …`."""
    try:
        return client.models.generate_content(**kwargs)
    except Exception as e:  # noqa: BLE001
        raise map_error(e)


def chat_config(system: str) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        system_instruction=system,
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in gemini_declarations()])],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )


def blocked(resp) -> bool:
    """True when the prompt or the answer was blocked by Gemini safety systems."""
    fb = getattr(resp, "prompt_feedback", None)
    if fb and getattr(fb, "block_reason", None):
        return True
    cands = getattr(resp, "candidates", None) or []
    if not cands:
        return True
    fr = cands[0].finish_reason
    return bool(fr) and getattr(fr, "name", str(fr)) in BLOCK_FINISH


def content_to_dict(c: types.Content) -> dict:
    return c.model_dump(mode="json", exclude_none=True)


def content_from_dict(d: dict) -> types.Content:
    return types.Content.model_validate(d)


def visible_text(c: types.Content | None) -> str:
    if not c or not c.parts:
        return ""
    return "\n".join(p.text for p in c.parts if p.text and not p.thought).strip()


def product_from_photo(client, model: str, image: bytes, media_type: str, instruction: str, schema: dict) -> dict:
    resp = generate(
        client,
        model=model,
        contents=[types.Content(role="user", parts=[
            types.Part.from_bytes(data=image, mime_type=media_type), types.Part.from_text(text=instruction),
        ])],
        config=types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=types.Schema.model_validate(to_gemini_schema(schema)),
        ),
    )
    if blocked(resp):
        raise HTTPException(400, "ai_error: the image could not be processed")
    try:
        return json.loads(resp.text or "")
    except ValueError:
        raise HTTPException(400, "ai_error: unreadable response")


def gemini_product_schema(schema: dict) -> dict:
    return schema
