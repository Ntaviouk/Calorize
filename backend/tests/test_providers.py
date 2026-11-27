"""Multi-provider AI: key validation, provider switching, model catalogs, Gemini chat loop (fake client, no network)."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from types import SimpleNamespace

import pytest
from google.genai import errors as gerrors
from google.genai import types as gt

from app.ai import client as ai_client
from app.ai import gemini, providers
from tests.conftest import setup_profile

TODAY = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()  # the app's "today" is the user's local day
KEY = "fake-placeholder-key-0000"


def gmodel(name, display, actions=("generateContent",), desc="d"):
    return SimpleNamespace(name=f"models/{name}", display_name=display, description=desc, supported_actions=list(actions))


GEMINI_LIST = [
    gmodel("gemini-2.5-pro", "Gemini 2.5 Pro"),
    gmodel("gemini-2.5-flash", "Gemini 2.5 Flash"),
    gmodel("gemini-3-flash-preview", "Gemini 3 Flash Preview"),
    gmodel("gemini-3.1-flash", "Gemini 3.1 Flash"),
    gmodel("gemini-2.5-flash-lite", "Gemini 2.5 Flash-Lite"),
    gmodel("gemini-embedding-001", "Embedding", actions=("embedContent",)),
    gmodel("gemini-2.5-flash-preview-tts", "TTS"),
    gmodel("gemini-2.5-flash-image", "Image gen"),
    gmodel("gemini-2.5-flash-live", "Live"),
    gmodel("gemini-2.5-flash-native-audio", "Audio"),
    gmodel("gemini-old-embed-only", "No generate", actions=("countTokens",)),
    gmodel("gemma-3-27b", "Gemma"),
    gmodel("imagen-4", "Imagen"),
]


class FakeGeminiClient:
    """Scripted generate_content responses; records every request (contents snapshot)."""

    def __init__(self, script=(), models=GEMINI_LIST):
        self.script = list(script)
        self.requests = []
        self.models = self
        self._models = models

    def list(self, config=None):
        return list(self._models)

    def generate_content(self, *, model, contents, config=None):
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def reply(*parts, finish="STOP"):
    return gt.GenerateContentResponse(
        candidates=[gt.Candidate(content=gt.Content(role="model", parts=list(parts)), finish_reason=finish)]
    )


def call(name, id_=None, **args):
    return gt.Part(function_call=gt.FunctionCall(id=id_, name=name, args=args), thought_signature=b"sig-" + name.encode())


@pytest.fixture()
def fake_validators(monkeypatch):
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: k.startswith("fake-placeholder"))
    monkeypatch.setattr(gemini, "validate_api_key", lambda k: k.startswith("fake-placeholder"))


@pytest.fixture()
def gem(client, user, monkeypatch, fake_validators):
    """User with a Gemini key; `install(script)` swaps in a fake Gemini client."""
    setup_profile(client)
    providers._gemini_cache.clear()

    def install(script=(), models=GEMINI_LIST):
        fake = FakeGeminiClient(script, models)
        monkeypatch.setattr(gemini, "make_client", lambda key: fake)
        return fake

    install()
    assert client.put("/api/me/api-key", json={"provider": "gemini", "api_key": KEY}).status_code == 200
    return install


def put_key(client, provider, key=KEY):
    return client.put("/api/me/api-key", json={"provider": provider, "api_key": key})


# ----------------------------------------------------------------- keys & provider switching
def test_key_validation_and_provider_switching(client, user, fake_validators):
    me = client.get("/api/me").json()
    assert me["ai_provider"] is None and me["ai_model"] is None
    assert me["providers"] == {"anthropic": {"has_key": False, "hint": None}, "gemini": {"has_key": False, "hint": None}}

    assert put_key(client, "gemini", "bad-key-placeholder").json()["detail"] == "invalid_api_key"
    assert client.put("/api/me/api-key", json={"provider": "openai", "api_key": KEY}).status_code == 422

    me = put_key(client, "gemini").json()
    assert me["ai_provider"] == "gemini" and me["has_api_key"] and me["api_key_hint"].endswith("0000")
    assert me["providers"]["gemini"]["has_key"] and not me["providers"]["anthropic"]["has_key"]
    assert me["onboarding"]["has_api_key"] is False  # no model chosen yet

    # a Gemini model is set; adding an Anthropic key switches the provider and clears the foreign model
    from app.db import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        u = db.get(User, user["id"])
        u.ai_model = "gemini-2.5-flash"
        assert u.gemini_key_enc and "fake-placeholder" not in u.gemini_key_enc  # encrypted at rest
        db.commit()
    me = put_key(client, "anthropic", "fake-placeholder-key-9999").json()
    assert me["ai_provider"] == "anthropic" and me["ai_model"] is None
    assert me["providers"]["anthropic"]["hint"].endswith("9999") and me["providers"]["gemini"]["has_key"]

    # switching back requires a key; the model belongs to a provider so it is reset
    assert client.patch("/api/me", json={"ai_model": "claude-haiku-5-5"}).json()["ai_model"] == "claude-haiku-5-5"
    me = client.patch("/api/me", json={"ai_provider": "gemini"}).json()
    assert me["ai_provider"] == "gemini" and me["ai_model"] is None

    # delete a non-active key keeps the active provider; deleting the active one clears provider + model
    me = client.delete("/api/me/api-key", params={"provider": "anthropic"}).json()
    assert me["ai_provider"] == "gemini" and not me["providers"]["anthropic"]["has_key"]
    me = client.delete("/api/me/api-key", params={"provider": "gemini"}).json()
    assert me["ai_provider"] is None and me["ai_model"] is None and not me["has_api_key"]
    assert client.patch("/api/me", json={"ai_provider": "anthropic"}).status_code == 402


def test_onboarding_requires_chosen_model(client, user, fake_validators):
    put_key(client, "anthropic")
    assert client.get("/api/me").json()["onboarding"]["has_api_key"] is False
    me = client.patch("/api/me", json={"ai_model": "claude-haiku-5-5"}).json()
    assert me["onboarding"]["has_api_key"] is True and me["has_api_key"] is True


# ----------------------------------------------------------------- models endpoint & PATCH validation
def test_models_anthropic_static(client, user, fake_validators):
    assert client.get("/api/ai/models", params={"provider": "anthropic"}).json()["detail"] == "no_api_key"
    put_key(client, "anthropic")
    models = client.get("/api/ai/models", params={"provider": "anthropic"}).json()
    assert [m["id"] for m in models] == ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
    assert [m["recommended"] for m in models] == [False, False, True]
    assert all(set(m) == {"id", "label", "description", "price_hint", "recommended"} for m in models)
    assert "$0.10" in models[2]["price_hint"]


def test_models_gemini_live_filtered_and_cached(client, user, gem, monkeypatch):
    models = client.get("/api/ai/models", params={"provider": "gemini"}).json()
    ids = [m["id"] for m in models]
    assert ids == [
        "gemini-3.1-flash", "gemini-3-flash-preview", "gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite",
    ]  # no embedding/tts/image/live/audio, no non-generateContent, no gemma/imagen
    assert [m["id"] for m in models if m["recommended"]] == ["gemini-3.1-flash"]
    assert models[0]["label"] == "Gemini 3.1 Flash" and models[0]["price_hint"].startswith("Безкоштовний")
    # cached: a second call does not hit the API again
    monkeypatch.setattr(gemini, "make_client", lambda key: (_ for _ in ()).throw(AssertionError("not cached")))
    assert client.get("/api/ai/models", params={"provider": "gemini"}).status_code == 200
    # no key for the other provider
    assert client.get("/api/ai/models", params={"provider": "anthropic"}).status_code == 402


def test_patch_model_validation(client, user, gem):
    assert client.patch("/api/me", json={"ai_model": "gemini-nonexistent"}).status_code == 422
    assert client.patch("/api/me", json={"ai_model": "claude-opus-5-5"}).status_code == 422  # wrong provider
    me = client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"}).json()
    assert me["ai_model"] == "gemini-2.5-flash" and me["onboarding"]["has_api_key"] is True


def test_model_without_provider_rejected(client, user):
    assert client.patch("/api/me", json={"ai_model": "claude-opus-5-5"}).status_code == 422


# ----------------------------------------------------------------- Gemini chat
def test_chat_gemini_tool_loop(client, gem):
    client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"})
    buck = client.get("/api/products/search", params={"q": "гречка"}).json()[0]
    entry = {
        "date": TODAY, "meal": 3, "product_id": buck["id"], "grams": 200, "approximate": True,
    }
    fake = gem([
        reply(gt.Part(text="думаю", thought=True), call("search_products", id_="c1", query="гречка"),
              call("log_water", id_="c2", date=TODAY, ml=250)),
        reply(call("add_food_entries", id_="c3", entries=[entry])),
        reply(gt.Part(text="Дмитре, на вечерю внесла гречку.")),
    ])
    r = client.post("/api/chat", data={"text": "додай на вечерю 200 г гречки", "date": TODAY, "meal": "3"})
    assert r.status_code == 200, r.text
    body = r.json()
    assistant = body["messages"][1]
    assert assistant["text"] == "Дмитре, на вечерю внесла гречку."
    assert [a["type"] for a in assistant["actions"]] == ["water_added", "food_added"]
    assert set(body["changed"]) == {"diary", "water"}
    diary = client.get(f"/api/diary/{TODAY}").json()
    assert diary["meals"]["3"][0]["product"] == "Гречка варена" and diary["meals"]["3"][0]["approximate"] is True

    # request shape: chosen model, system prompt, function declarations, automatic calling disabled
    first = fake.requests[0]
    assert first["model"] == "gemini-2.5-flash"
    cfg = first["config"]
    assert cfg.automatic_function_calling.disable is True and cfg.system_instruction
    decls = cfg.tools[0].function_declarations
    assert len(decls) == 14 and {d.name for d in decls} >= {"add_food_entries", "get_profile_and_plan"}
    add = next(d for d in decls if d.name == "add_food_entries")
    assert add.parameters.properties["entries"].items.properties["product_id"].nullable is True
    # both parallel results go back in ONE user turn with matching ids
    second = fake.requests[1]["contents"]
    results = second[-1]
    assert results.role == "user" and [p.function_response.id for p in results.parts] == ["c1", "c2"]
    assert second[-2].role == "model" and second[-2].parts[0].thought is True
    assert second[-2].parts[1].thought_signature == b"sig-search_products"  # replayed unchanged

    # stored native history round-trips through the SDK models and is replayed on the next turn
    from app.db import SessionLocal
    from app.models import ChatMessage
    from sqlalchemy import select

    with SessionLocal() as db:
        rows = list(db.scalars(select(ChatMessage).order_by(ChatMessage.id)))
    assert {r.provider for r in rows} == {"gemini"}
    native = [r for r in rows if isinstance(r.content, dict)]
    assert len(native) == 5  # model(calls), user(results), model(calls), user(results), model(text)
    for r in native:
        c = gt.Content.model_validate(r.content)
        assert c.model_dump(mode="json", exclude_none=True) == r.content
    assert gt.Content.model_validate(native[0].content).parts[1].thought_signature == b"sig-search_products"

    fake.script = [reply(gt.Part(text="Окей."))]
    client.post("/api/chat", data={"text": "дякую", "date": TODAY})
    replay = fake.requests[-1]["contents"]
    assert [c.role for c in replay] == ["user", "model", "user", "model", "user", "model", "user"]
    assert replay[1].parts[1].function_call.name == "search_products"
    assert replay[1].parts[1].thought_signature == b"sig-search_products"


def test_chat_gemini_requires_model(client, user, fake_validators):
    put_key(client, "gemini")
    r = client.post("/api/chat", data={"text": "привіт", "date": TODAY})
    assert r.status_code == 402 and r.json()["detail"] == "no_model"


def test_chat_gemini_image_safety_and_errors(client, gem):
    client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"})
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    blocked = gt.GenerateContentResponse(
        candidates=[gt.Candidate(finish_reason="SAFETY")]
    )
    fake = gem([blocked])
    r = client.post("/api/chat", data={"text": "", "date": TODAY}, files={"image": ("p.jpg", jpeg, "image/jpeg")})
    assert r.status_code == 200 and r.json()["messages"][1]["text"]
    sent = fake.requests[0]["contents"][-1].parts
    assert sent[0].inline_data.data == jpeg and sent[0].inline_data.mime_type == "image/jpeg"

    quota = gerrors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    gem([quota])
    r = client.post("/api/chat", data={"text": "hi", "date": TODAY})
    assert r.status_code == 400 and r.json()["detail"].startswith("ai_error:") and "rate limit" in r.json()["detail"]
    bad = gerrors.ClientError(400, {"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}})
    gem([bad])
    r = client.post("/api/chat", data={"text": "hi", "date": TODAY})
    assert r.json()["detail"] == "ai_error: invalid API key"
    assert len(client.get("/api/chat/messages").json()) == 2  # failed turns leave no trace


def test_history_crosses_providers_as_plain_text(client, gem, monkeypatch):
    from tests.test_chat import FakeClient, Resp, text

    client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"})
    fake_g = gem([reply(call("log_water", id_="c1", date=TODAY, ml=100)), reply(gt.Part(text="Готово, вода."))])
    client.post("/api/chat", data={"text": "100 мл води", "date": TODAY})

    # switch to Anthropic: Gemini turns arrive as plain text turns only
    put_key(client, "anthropic", "fake-placeholder-key-1111")
    client.patch("/api/me", json={"ai_model": "claude-haiku-5-5"})
    fake_a = FakeClient([Resp("end_turn", [text("Окей.")])])
    monkeypatch.setattr(ai_client, "make_client", lambda key: fake_a)
    assert client.post("/api/chat", data={"text": "далі", "date": TODAY}).status_code == 200
    msgs = fake_a.requests[0]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"] == "100 мл води" and msgs[1]["content"] == "Готово, вода."

    # and back to Gemini: the Anthropic turn is plain text, earlier Gemini turns stay native
    client.patch("/api/me", json={"ai_provider": "gemini"})
    client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"})
    fake_g.script = [reply(gt.Part(text="Ага."))]
    client.post("/api/chat", data={"text": "ще", "date": TODAY})
    contents = fake_g.requests[-1]["contents"]
    assert [c.role for c in contents] == ["user", "model", "user", "model", "user", "model", "user"]
    assert contents[1].parts[0].function_call is not None
    assert contents[-2].parts[0].text == "Окей."


# ----------------------------------------------------------------- photo -> product
def test_from_photo_gemini(client, gem):
    client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"})
    payload = (
        '{"title":"Йогурт","brand":null,"category":"dairy","is_drink":false,"default_portion_g":125,'
        '"calories":60,"proteins":4,"fats":2,"carbohydrates":7,"fiber":0,"sugar":6,"sodium":50,"saturated_fat":1}'
    )
    fake = gem([gt.GenerateContentResponse(candidates=[gt.Candidate(
        content=gt.Content(role="model", parts=[gt.Part(text=payload)]), finish_reason="STOP")])])
    r = client.post("/api/products/from-photo", files={"image": ("a.jpg", b"\xff\xd8\xff\xe0abc", "image/jpeg")})
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Йогурт" and r.json()["source"] == "ai"
    cfg = fake.requests[0]["config"]
    assert cfg.response_mime_type == "application/json" and cfg.response_schema.properties["calories"].type == "NUMBER"
    assert cfg.response_schema.properties["brand"].nullable is True


def test_schema_conversion():
    from app.ai.tools import gemini_declarations

    decls = {d["name"]: d for d in gemini_declarations()}
    assert "parameters" not in decls["get_profile_and_plan"]
    entry = decls["add_food_entries"]["parameters"]["properties"]["entries"]["items"]
    assert entry["properties"]["meal"].get("enum") is None and entry["properties"]["product_id"]["nullable"] is True
    assert set(entry["required"]) == {"date", "meal", "grams", "approximate"}
