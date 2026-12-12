"""Antonia chat loop against a fake Anthropic client (no network)."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import anthropic
import httpx2
import pytest

from app.ai import client as ai_client
from app.ai.tools import TOOLS
from tests.conftest import setup_profile
from tests.fakes import FakeClient, Resp, text, tool_use

TODAY = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()  # the app's "today" is the user's local day

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


@pytest.fixture()
def antonia(client, user, monkeypatch):
    setup_profile(client)
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    assert client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-0000"}).status_code == 200
    assert client.patch("/api/me", json={"ai_model": "claude-opus-5-5"}).status_code == 200

    def install(script):
        fake = FakeClient(script)
        monkeypatch.setattr(ai_client, "make_client", lambda key: fake)
        return fake

    return install


def test_tool_schemas_are_strict():
    assert len(TOOLS) == 14
    assert {t["name"] for t in TOOLS if not t["strict"]} == {"log_activity", "log_measurements"}
    for t in TOOLS:
        s = t["input_schema"]
        assert s["additionalProperties"] is False and set(s["required"]) == set(s["properties"])


def test_chat_requires_key(client, user):
    r = client.post("/api/chat", data={"text": "привіт", "date": TODAY})
    assert r.status_code == 402 and r.json()["detail"] == "no_api_key"


def test_chat_add_food_tool_loop(client, antonia):
    buck = client.get("/api/products/search", params={"q": "гречка"}).json()[0]
    fake = antonia([
        Resp("tool_use", [
            text("Шукаю."),
            tool_use("toolu_1", "search_products", query="гречка"),
            tool_use("toolu_2", "log_water", date=TODAY, ml=250),
        ]),
        Resp("tool_use", [
            tool_use("toolu_3", "add_food_entries", entries=[{
                "date": TODAY, "meal": 3, "product_id": buck["id"], "product": None, "grams": 200,
                "approximate": True, "calories": None, "proteins": None, "fats": None, "carbohydrates": None,
                "is_drink": None, "category": None,
            }]),
        ]),
        Resp("end_turn", [text("Дмитре, на вечерю внесла гречку, 200 г, це 220 ккал.")]),
    ])
    r = client.post("/api/chat", data={"text": "додай на вечерю 200 г гречки", "date": TODAY, "meal": "3"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]
    assistant = body["messages"][1]
    assert "220 ккал" in assistant["text"]
    types = [a["type"] for a in assistant["actions"]]
    assert types == ["water_added", "food_added"]
    food_action = assistant["actions"][1]
    assert food_action["label"] == "Вечеря +1" and food_action["meal"] == 3 and food_action["count"] == 1
    assert set(body["changed"]) == {"diary", "water"}

    # the entry really exists
    diary = client.get(f"/api/diary/{TODAY}").json()
    assert diary["meals"]["3"][0]["product"] == "Гречка варена" and diary["meals"]["3"][0]["calories"] == 220
    assert diary["meals"]["3"][0]["approximate"] is True
    assert diary["water"]["water_ml"] == 250

    # request shape: model, effort, strict+cached tools, adaptive `thinking` with block binding drop, parallel results in ONE user message
    first = fake.requests[0]
    assert first["model"] == "claude-opus-5-5" and first["output_config"] == {"effort": "low"}
    assert first["max_tokens"] == 16000 and first["thinking"] == ai_client.THINKING_DROP_BLOCKS
    assert first["fallbacks"] == "default"
    assert first["betas"] == [ai_client.FALLBACK_BETA, ai_client.THINKING_BINDING_BETA]
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert sum(t["strict"] for t in first["tools"]) == 12
    second = fake.requests[1]
    last = second["messages"][-1]
    assert last["role"] == "user" and [b["tool_use_id"] for b in last["content"]] == ["toolu_1", "toolu_2"]
    assert second["messages"][-2]["role"] == "assistant"  # stored blocks replayed unchanged
    assert "<context>" in second["messages"][0]["content"][0]["text"]
    assert "Дмитро" in second["messages"][0]["content"][0]["text"]

    # history: only visible messages listed; hidden tool turns are replayed next time
    msgs = client.get("/api/chat/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    fake.script = [Resp("end_turn", [text("Окей.")])]
    client.post("/api/chat", data={"text": "дякую", "date": TODAY})
    replay = fake.requests[-1]["messages"]
    assert [m["role"] for m in replay] == ["user", "assistant", "user", "assistant", "user", "assistant", "user"]

    assert client.delete("/api/chat/messages").status_code == 204
    assert client.get("/api/chat/messages").json() == []


def test_chat_tool_error_is_reported_to_model(client, antonia):
    fake = antonia([
        Resp("tool_use", [tool_use("t1", "delete_food_entry", id=999999)]),
        Resp("end_turn", [text("Не знайшла такого запису.")]),
    ])
    r = client.post("/api/chat", data={"text": "видали запис", "date": TODAY})
    assert r.status_code == 200 and r.json()["messages"][1]["actions"] == []
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "not found" in result["content"]


def test_chat_cannot_touch_other_users_entries(client, antonia, monkeypatch):
    from tests.conftest import register

    e = client.post("/api/food-entries", json={"date": TODAY, "meal": 1, "grams": 10, "product": "mine", "calories": 10}).json()
    client.post("/api/auth/logout")
    register(client, email="other@example.com")
    # second user needs a key too
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-1111"})
    client.patch("/api/me", json={"ai_model": "claude-opus-5-5"})
    fake = FakeClient([
        Resp("tool_use", [tool_use("t1", "delete_food_entry", id=e["id"])]),
        Resp("end_turn", [text("ok")]),
    ])
    monkeypatch.setattr(ai_client, "make_client", lambda key: fake)
    client.post("/api/chat", data={"text": "delete", "date": TODAY})
    assert fake.requests[1]["messages"][-1]["content"][0]["is_error"] is True
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "dmytro@example.com", "password": "password123"})
    assert client.get(f"/api/diary/{TODAY}").json()["totals"]["calories"] == 10


def test_chat_image_and_refusal(client, antonia):
    fake = antonia([Resp("refusal", [])])
    r = client.post(
        "/api/chat", data={"text": "", "date": TODAY}, files={"image": ("p.jpg", JPEG, "image/jpeg")}
    )
    assert r.status_code == 200, r.text
    user_msg, assistant = r.json()["messages"]
    assert user_msg["image_url"].startswith("/api/chat/images/u")
    assert assistant["text"]  # graceful refusal message
    sent = fake.requests[0]["messages"][-1]["content"]
    assert sent[0]["type"] == "image" and sent[0]["source"]["type"] == "base64"
    assert sent[0]["source"]["media_type"] == "image/jpeg"
    img = client.get(user_msg["image_url"])
    assert img.status_code == 200 and img.content == JPEG
    assert client.post("/api/chat", data={"text": "x"}, files={"image": ("p.gif", b"GIF89a....", "image/gif")}).status_code == 415
    assert client.post("/api/chat", data={"text": ""}).status_code == 422


def test_chat_multiple_images_are_separate_blocks(client, antonia):
    fake = antonia([Resp("refusal", []), Resp("refusal", [])])
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    files = [("images", ("a.jpg", JPEG, "image/jpeg")), ("images", ("b.png", png, "image/png")), ("images", ("c.jpg", JPEG, "image/jpeg"))]
    r = client.post("/api/chat", data={"text": "обід", "date": TODAY}, files=files)
    assert r.status_code == 200, r.text
    user_msg = r.json()["messages"][0]
    assert len(user_msg["image_urls"]) == 3 and user_msg["image_url"] == user_msg["image_urls"][0]
    sent = fake.requests[0]["messages"][-1]["content"]
    assert [b["type"] for b in sent] == ["image", "image", "image", "text"]
    assert [b["source"]["media_type"] for b in sent[:3]] == ["image/jpeg", "image/png", "image/jpeg"]
    assert client.get(user_msg["image_urls"][1]).content == png
    # listed history shows all of them, and replay turns each into a note
    assert len(client.get("/api/chat/messages").json()[0]["image_urls"]) == 3
    client.post("/api/chat", data={"text": "ще", "date": TODAY})
    replay = fake.requests[1]["messages"][0]["content"]
    assert [b["text"] for b in replay[:3]] == ["[photo sent earlier]"] * 3
    # the legacy single field can be combined with the list
    antonia([Resp("refusal", [])])
    r = client.post("/api/chat", data={"text": "x"}, files=[("image", ("a.jpg", JPEG, "image/jpeg")), ("images", ("b.jpg", JPEG, "image/jpeg"))])
    assert r.status_code == 200 and len(r.json()["messages"][0]["image_urls"]) == 2


def test_chat_rejects_more_than_five_images(client, antonia):
    antonia([Resp("refusal", [])])
    files = [("images", (f"{i}.jpg", JPEG, "image/jpeg")) for i in range(6)]
    r = client.post("/api/chat", data={"text": "x", "date": TODAY}, files=files)
    assert r.status_code == 422 and r.json()["detail"] == "too_many_images"
    assert client.get("/api/chat/messages").json() == []
    ok = [("images", (f"{i}.jpg", JPEG, "image/jpeg")) for i in range(5)]
    antonia([Resp("refusal", [])])
    assert client.post("/api/chat", data={"text": "x", "date": TODAY}, files=ok).status_code == 200
    bad = [("images", ("a.jpg", JPEG, "image/jpeg")), ("images", ("g.gif", b"GIF89a....", "image/gif"))]
    assert client.post("/api/chat", data={"text": "x"}, files=bad).status_code == 415


def test_chat_api_errors_map_to_400(client, antonia):
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    resp = httpx2.Response(401, request=req, json={"error": {"type": "authentication_error", "message": "invalid x-api-key"}})
    antonia([anthropic.AuthenticationError("invalid x-api-key", response=resp, body=None)])
    r = client.post("/api/chat", data={"text": "hi", "date": TODAY})
    assert r.status_code == 400 and r.json()["detail"].startswith("ai_error:")
    assert client.get("/api/chat/messages").json() == []  # failed turn leaves no trace


def test_save_and_list_memory_via_chat(client, antonia):
    antonia([
        Resp("tool_use", [tool_use("t1", "save_memory_fact", fact="Не їсть глютен")]),
        Resp("end_turn", [text("Запам'ятала.")]),
    ])
    r = client.post("/api/chat", data={"text": "я без глютену", "date": TODAY})
    assert r.json()["changed"] == ["memory"] and r.json()["messages"][1]["actions"][0]["type"] == "memory_saved"
    assert client.get("/api/memory").json()[0]["fact"] == "Не їсть глютен"


def test_chat_history_is_append_only_for_claude(client, antonia):
    """The stored user row is exactly what was sent, so replayed thinking signatures stay valid."""
    fake = antonia([
        Resp("end_turn", [text("Привіт!")]),
        Resp("end_turn", [text("Будь ласка.")]),
    ])
    r = client.post("/api/chat", data={"text": "привіт", "date": TODAY})
    assert r.status_code == 200
    sent = fake.requests[0]["messages"][-1]["content"][-1]["text"]
    assert sent.startswith("<context>") and sent.endswith("привіт")

    # the UI shows the plain message only, never the context
    assert r.json()["messages"][0]["text"] == "привіт"
    assert [m["text"] for m in client.get("/api/chat/messages").json()] == ["привіт", "Привіт!"]

    # stored content == sent content, byte for byte
    from app.models import ChatMessage
    from app.db import SessionLocal

    with SessionLocal() as db:
        row = db.query(ChatMessage).filter_by(role="user").one()
        assert row.content == [{"type": "text", "text": sent}] and row.display_text == "привіт"

    client.post("/api/chat", data={"text": "дякую", "date": TODAY})
    assert fake.requests[1]["messages"][0] == {"role": "user", "content": [{"type": "text", "text": sent}]}
