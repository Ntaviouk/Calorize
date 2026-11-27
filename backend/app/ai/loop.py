"""Mira chat: manual tool-use loop on the Messages API."""
import json
import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai import client as ai_client
from app.ai.prompt import SYSTEM_PROMPT, build_context
from app.ai.tools import TOOLS, Ctx, execute_tool
from app.config import settings
from app.models import ChatMessage, User
from app.services import core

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
    image = None
    if m.role == "user" and isinstance(m.content, list):
        for b in m.content:
            if isinstance(b, dict) and b.get("type") == "image_ref":
                image = f"/api/chat/images/{b['name']}"
    return {
        "id": m.id,
        "role": m.role,
        "text": m.display_text or "",
        "image_url": image,
        "actions": m.actions or [],
        "created_at": core.iso_z(m.created_at),
    }


def history_messages(db: Session, user: User) -> list[dict]:
    rows = list(
        db.scalars(
            select(ChatMessage).where(ChatMessage.user_id == user.id).order_by(ChatMessage.id.desc()).limit(HISTORY_ROWS)
        )
    )[::-1]
    # never start mid-turn: the first replayed row must be a real user message
    while rows and not (rows[0].role == "user" and rows[0].display_text is not None):
        rows.pop(0)
    out = []
    for r in rows:
        content = r.content
        if r.role == "user" and isinstance(content, list):
            content = [
                {"type": "text", "text": "[photo sent earlier]"} if b.get("type") == "image_ref" else b
                for b in content
            ]
        out.append({"role": r.role, "content": content})
    return out


def _refusal_text(user: User) -> str:
    return (
        "Sorry, I can't help with that request."
        if user.locale == "en"
        else "Вибач, з цим запитом я допомогти не можу."
    )


def run_chat(
    db: Session,
    user: User,
    text: str,
    image: tuple[bytes, str, str] | None,  # (data, media_type, ext)
    day: date,
    meal: int | None,
) -> dict:
    client = ai_client.client_for(user)  # 402 no_api_key
    model = user.ai_model or settings.default_ai_model

    history = history_messages(db, user)
    image_name = None
    stored_user: list[dict] = []
    if image:
        data, media_type, ext = image
        image_name = f"u{user.id}_{uuid.uuid4().hex}.{ext}"
        (images_dir() / image_name).write_bytes(data)
        stored_user.append({"type": "image_ref", "name": image_name, "media_type": media_type})
    stored_user.append({"type": "text", "text": text})
    user_row = ChatMessage(user_id=user.id, role="user", content=stored_user, display_text=text, actions=[])
    db.add(user_row)
    db.commit()  # tools commit their own work; keep the user's message regardless

    # API form of the current user turn: real image block + dynamic context (not stored)
    api_content: list[dict] = []
    if image:
        import base64

        api_content.append(
            {"type": "image", "source": {"type": "base64", "media_type": image[1],
                                         "data": base64.standard_b64encode(image[0]).decode()}}
        )
    ctx_text = build_context(db, user, day, meal)
    api_content.append({"type": "text", "text": f"{ctx_text}\n\n{text or '(photo, no caption)'}"})
    messages = history + [{"role": "user", "content": api_content}]

    ctx = Ctx(db, user)
    new_rows: list[tuple[str, list[dict]]] = []  # consistent assistant/user(tool_result) rows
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
                output_config={"effort": "low"},  # `thinking` omitted: adaptive by default
                messages=messages,
            )
        except ai_client.API_ERRORS as e:
            error = ai_client.map_error(e)
            break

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
            final_text = "Done." if user.locale == "en" else "Готово."
        new_rows.append(("assistant", content))
        break
    else:
        final_text = (
            "I could not finish that, please try again." if user.locale == "en"
            else "Не вдалося завершити це, спробуй ще раз."
        )
        new_rows.append(("assistant", [{"type": "text", "text": final_text}]))

    if error and not new_rows:
        # nothing happened: drop the user's message (and photo) so history stays clean
        db.execute(delete(ChatMessage).where(ChatMessage.id == user_row.id))
        db.commit()
        if image_name:
            (images_dir() / image_name).unlink(missing_ok=True)
        raise error

    assistant_row = None
    for i, (role, content) in enumerate(new_rows):
        is_final = final_text is not None and i == len(new_rows) - 1
        row = ChatMessage(
            user_id=user.id,
            role=role,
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
