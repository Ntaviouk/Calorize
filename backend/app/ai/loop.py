"""Antonia chat: manual tool-use loop on the Anthropic Messages API or Gemini generateContent."""
import base64
import json
import logging
import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai import client as ai_client
from app.ai import gemini, providers
from app.ai.prompt import SYSTEM_PROMPT, build_context
from app.ai.tools import TOOLS, Ctx, execute_tool
from app.config import settings
from app.models import ChatMessage, User
from app.services import core

log = logging.getLogger(__name__)

MAX_ITERATIONS = 8
MAX_TOKENS = 16000
HISTORY_ROWS = 20

SYSTEM = [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]

SNIFF = [
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
]


def sniff_image(data: bytes) -> tuple[str, str] | None:
    for magic, mt, ext in SNIFF:
        if data.startswith(magic):
            return mt, ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def images_dir():
    d = settings.data_path / "chat_images"
    d.mkdir(parents=True, exist_ok=True)
    return d


def block_to_dict(b) -> dict:
    if isinstance(b, dict):
        return b
    return b.model_dump(mode="json", exclude_none=True)


def message_dict(m: ChatMessage) -> dict:
    images: list[str] = []
    if m.role == "user" and isinstance(m.content, list):
        for b in m.content:
            if isinstance(b, dict) and b.get("type") == "image_ref":
                images.append(f"/api/chat/images/{b['name']}")
    return {
        "id": m.id,
        "role": m.role,
        "text": m.display_text or "",
        "image_url": images[0] if images else None,
        "image_urls": images,
        "actions": m.actions or [],
        "created_at": core.iso_z(m.created_at),
    }


# ----------------------------------------------------------------- history
def history_rows(db: Session, user: User) -> list[ChatMessage]:
    rows = list(
        db.scalars(
            select(ChatMessage).where(ChatMessage.user_id == user.id).order_by(ChatMessage.id.desc()).limit(HISTORY_ROWS)
        )
    )[::-1]
    # never start mid-turn: the first replayed row must be a real user message
    while rows and not (rows[0].role == "user" and rows[0].display_text is not None):
        rows.pop(0)
    return rows


def _plain_text(r: ChatMessage) -> str:
    """Display text of a visible row; a past photo becomes a short note."""
    has_photo = isinstance(r.content, list) and any(
        isinstance(b, dict) and b.get("type") == "image_ref" for b in r.content
    )
    text = r.display_text or ""
    return f"[photo sent earlier] {text}".strip() if has_photo else text


def anthropic_history(rows: list[ChatMessage]) -> list[dict]:
    out = []
    for r in rows:
        if (r.provider or "anthropic") != "anthropic":
            if r.display_text is not None:  # other provider: plain text turns only
                out.append({"role": r.role, "content": _plain_text(r)})
            continue
        content = r.content
        if r.role == "user" and isinstance(content, list):
            content = [
                {"type": "text", "text": "[photo sent earlier]"} if b.get("type") == "image_ref" else b
                for b in content
            ]
        out.append({"role": r.role, "content": content})
    return out


def gemini_history(rows: list[ChatMessage]):
    from google.genai import types

    out = []
    for r in rows:
        if r.provider == "gemini" and isinstance(r.content, dict) and "parts" in r.content:
            out.append(gemini.content_from_dict(r.content))  # native Content, thought signatures intact
        elif r.display_text is not None:
            role = "model" if r.role == "assistant" else "user"
            out.append(types.Content(role=role, parts=[types.Part.from_text(text=_plain_text(r))]))
    return out


def _refusal_text(user: User) -> str:
    return (
        "Sorry, I can't help with that request."
        if user.locale == "en"
        else "Вибач, з цим запитом я допомогти не можу."
    )


def _done_text(user: User) -> str:
    return "Done." if user.locale == "en" else "Готово."


def _gave_up_text(user: User) -> str:
    return (
        "I could not finish that, please try again." if user.locale == "en"
        else "Не вдалося завершити це, спробуй ще раз."
    )


def sent_text(ctx_text: str, text: str) -> str:
    """The user's text exactly as the model receives it (per-day context + message)."""
    return f"{ctx_text}\n\n{text or '(photo, no caption)'}"


# ----------------------------------------------------------------- Anthropic turn
Turn = tuple[list[tuple[str, object]], str | None, HTTPException | None]  # new_rows, final_text, error


def _turn_anthropic(client, model, rows, user, images, text, ctx_text, ctx: Ctx) -> Turn:
    api_content: list[dict] = []
    for data, media_type, _ in images:
        api_content.append(
            {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                         "data": base64.standard_b64encode(data).decode()}}
        )
    api_content.append({"type": "text", "text": sent_text(ctx_text, text)})
    messages = anthropic_history(rows) + [{"role": "user", "content": api_content}]

    new_rows: list[tuple[str, object]] = []  # consistent assistant/user(tool_result) rows
    final_text: str | None = None
    error: HTTPException | None = None

    for _ in range(MAX_ITERATIONS):
        try:
            resp = ai_client.create_message(
                client,
                model=model,
                max_tokens=MAX_TOKENS,
                system=SYSTEM,
                tools=TOOLS,
                output_config={"effort": "low"},
                # adaptive thinking; a thinking block whose conversation prefix changed is dropped, not a 400
                thinking=ai_client.THINKING_DROP_BLOCKS,
                messages=messages,
            )
        except ai_client.API_ERRORS as e:
            error = ai_client.map_error(e)
            break

        dropped = getattr(resp, "input_transformations", None)
        if dropped:
            log.info("anthropic input_transformations: %s", [block_to_dict(t) for t in dropped])
        content = [block_to_dict(b) for b in resp.content]
        stop = resp.stop_reason

        if stop == "refusal":
            final_text = _refusal_text(user)
            new_rows.append(("assistant", [{"type": "text", "text": final_text}]))
            break

        messages.append({"role": "assistant", "content": content})
        if stop == "pause_turn":
            continue
        if stop == "tool_use":
            results = []
            for b in content:  # all parallel results go back in ONE user message
                if b.get("type") != "tool_use":
                    continue
                result, is_err = execute_tool(ctx, b["name"], b.get("input") or {})
                item = {
                    "type": "tool_result",
                    "tool_use_id": b["id"],
                    "content": result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str),
                }
                if is_err:
                    item["is_error"] = True
                results.append(item)
            messages.append({"role": "user", "content": results})
            new_rows.append(("assistant", content))
            new_rows.append(("user", results))
            continue

        # end_turn / max_tokens / stop_sequence: final answer
        final_text = "\n".join(b["text"] for b in content if b.get("type") == "text" and b.get("text")).strip()
        if not final_text:
            final_text = _done_text(user)
        new_rows.append(("assistant", content))
        break
    else:
        final_text = _gave_up_text(user)
        new_rows.append(("assistant", [{"type": "text", "text": final_text}]))
    return new_rows, final_text, error


# ----------------------------------------------------------------- Gemini turn
def _turn_gemini(client, model, rows, user, images, text, ctx_text, ctx: Ctx) -> Turn:
    from google.genai import types

    parts = []
    for data, media_type, _ in images:
        parts.append(types.Part.from_bytes(data=data, mime_type=media_type))
    parts.append(types.Part.from_text(text=f"{ctx_text}\n\n{text or '(photo, no caption)'}"))
    contents = gemini_history(rows) + [types.Content(role="user", parts=parts)]
    config = gemini.chat_config(SYSTEM_PROMPT)

    new_rows: list[tuple[str, object]] = []
    final_text: str | None = None
    error: HTTPException | None = None

    for _ in range(MAX_ITERATIONS):
        try:
            resp = gemini.generate(client, model=model, contents=contents, config=config)
        except HTTPException as e:
            error = e
            break

        if gemini.blocked(resp):
            final_text = _refusal_text(user)
            new_rows.append(("assistant", {"role": "model", "parts": [{"text": final_text}]}))
            break

        content = resp.candidates[0].content
        calls = [p.function_call for p in (content.parts or [])] if content else []
        calls = [c for c in calls if c is not None]
        if calls:
            contents.append(content)  # unchanged: keeps thought signatures valid
            result_parts = []
            for call in calls:  # all parallel results go back in ONE user turn
                result, is_err = execute_tool(ctx, call.name, dict(call.args or {}))
                payload = json.loads(json.dumps(result, ensure_ascii=False, default=str))
                result_parts.append(types.Part(function_response=types.FunctionResponse(
                    id=call.id, name=call.name, response={"error": payload} if is_err else {"output": payload},
                )))
            reply = types.Content(role="user", parts=result_parts)
            contents.append(reply)
            new_rows.append(("assistant", gemini.content_to_dict(content)))
            new_rows.append(("user", gemini.content_to_dict(reply)))
            continue

        final_text = gemini.visible_text(content) or _done_text(user)
        if content and content.parts and gemini.visible_text(content):
            new_rows.append(("assistant", gemini.content_to_dict(content)))
        else:
            new_rows.append(("assistant", {"role": "model", "parts": [{"text": final_text}]}))
        break
    else:
        final_text = _gave_up_text(user)
        new_rows.append(("assistant", {"role": "model", "parts": [{"text": final_text}]}))
    return new_rows, final_text, error


# ----------------------------------------------------------------- entry point
def run_chat(
    db: Session,
    user: User,
    text: str,
    images: list[tuple[bytes, str, str]],  # (data, media_type, ext) each
    day: date,
    meal: int | None,
) -> dict:
    provider, model, client = providers.active(user)  # 402 no_api_key / no_model

    rows = history_rows(db, user)
    image_names: list[str] = []
    stored_user: list[dict] = []
    for data, media_type, ext in images:
        name = f"u{user.id}_{uuid.uuid4().hex}.{ext}"
        (images_dir() / name).write_bytes(data)
        image_names.append(name)
        stored_user.append({"type": "image_ref", "name": name, "media_type": media_type})
    ctx_text = build_context(db, user, day, meal)
    # Anthropic binds thinking signatures to the exact prefix, so the row stores the text as sent
    # (context included); display_text stays the plain message the UI shows.
    stored_user.append({"type": "text", "text": sent_text(ctx_text, text) if provider == "anthropic" else text})
    user_row = ChatMessage(
        user_id=user.id, role="user", provider=provider, content=stored_user, display_text=text, actions=[]
    )
    db.add(user_row)
    db.commit()  # tools commit their own work; keep the user's message regardless

    ctx = Ctx(db, user)
    turn = _turn_anthropic if provider == "anthropic" else _turn_gemini
    new_rows, final_text, error = turn(client, model, rows, user, images, text, ctx_text, ctx)

    if error and not new_rows:
        # nothing happened: drop the user's message (and photo) so history stays clean
        db.execute(delete(ChatMessage).where(ChatMessage.id == user_row.id))
        db.commit()
        for name in image_names:
            (images_dir() / name).unlink(missing_ok=True)
        raise error

    assistant_row = None
    for i, (role, content) in enumerate(new_rows):
        is_final = final_text is not None and i == len(new_rows) - 1
        row = ChatMessage(
            user_id=user.id,
            role=role,
            provider=provider,
            content=content,
            display_text=final_text if is_final else None,
            actions=ctx.actions if is_final else [],
        )
        db.add(row)
        if is_final:
            assistant_row = row
    db.commit()
    if error:
        raise error  # partial work (tools already ran) is kept; surface the API error

    return {
        "messages": [message_dict(user_row), message_dict(assistant_row)],
        "changed": sorted(ctx.changed),
    }
