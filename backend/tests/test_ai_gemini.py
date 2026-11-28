"""Gemini path: error mapping, key validation, blocked answers, loop limits (fake google-genai client, no network)."""
import httpx2
import pytest
from google.genai import errors as gerrors
from google.genai import types as gt

from app.ai import client as ai_client
from app.ai import gemini, providers
from tests.conftest import setup_profile
from tests.factories import TODAY
from tests.fakes import FakeGeminiClient, GEMINI_LIST, call, reply

KEY = "fake-placeholder-key-0000"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def api_error(code, message="boom", status="ERR"):
    cls = gerrors.ClientError if code < 500 else gerrors.ServerError
    return cls(code, {"error": {"code": code, "message": message, "status": status}})


@pytest.fixture()
def gem(client, user, monkeypatch):
    setup_profile(client)
    providers._gemini_cache.clear()
    monkeypatch.setattr(gemini, "validate_api_key", lambda k: True)

    def install(script=(), models=GEMINI_LIST):
        fake = FakeGeminiClient(script, models)
        monkeypatch.setattr(gemini, "make_client", lambda key: fake)
        return fake

    install()
    assert client.put("/api/me/api-key", json={"provider": "gemini", "api_key": KEY}).status_code == 200
    assert client.patch("/api/me", json={"ai_model": "gemini-2.5-flash"}).status_code == 200
    return install


def chat(client, text="привіт"):
    return client.post("/api/chat", data={"text": text, "date": TODAY})


# ----------------------------------------------------------------- map_error
@pytest.mark.parametrize(
    ("exc", "detail"),
    [
        (api_error(401, "unauthorized"), "ai_error: invalid API key"),
        (api_error(403, "forbidden"), "ai_error: invalid API key"),
        (api_error(400, "API key not valid. Please pass a valid API key."), "ai_error: invalid API key"),
        (api_error(400, "bad api_key supplied"), "ai_error: invalid API key"),
        (api_error(429, "quota"), "ai_error: rate limit or quota reached, try again later"),
        (api_error(404, "model not found"), "ai_error: model not found"),
        (api_error(500, "internal"), "ai_error: internal"),
        (api_error(503, "The model is overloaded."), "ai_error: The model is overloaded."),
        (api_error(400, "x" * 500), "ai_error: " + "x" * 300),
        (TimeoutError("slow"), "ai_error: could not reach the Gemini API"),
        (httpx2.ConnectError("refused"), "ai_error: could not reach the Gemini API"),
        (ConnectionResetError(), "ai_error: could not reach the Gemini API"),
    ],
    ids=lambda v: type(v).__name__ if isinstance(v, BaseException) else None,
)
def test_map_error(exc, detail):
    mapped = gemini.map_error(exc)
    assert mapped.status_code == 400 and mapped.detail == detail


@pytest.mark.parametrize("exc", [api_error(401), api_error(429, "quota"), api_error(503, "overloaded"),
                                 TimeoutError("t"), httpx2.ReadTimeout("t")], ids=lambda e: type(e).__name__)
def test_chat_provider_errors_become_400_and_leave_no_trace(client, gem, exc):
    gem([exc])
    r = chat(client)
    assert r.status_code == 400 and r.json()["detail"].startswith("ai_error: ")
    assert client.get("/api/chat/messages").json() == []


def test_503_in_the_middle_keeps_partial_work(client, gem):
    gem([reply(call("log_water", id_="c1", date=TODAY, ml=200)), api_error(503, "overloaded")])
    r = chat(client, "200 мл")
    assert r.status_code == 400 and r.json()["detail"] == "ai_error: overloaded"
    assert client.get(f"/api/water/{TODAY}").json()["water_ml"] == 200
    assert [m["role"] for m in client.get("/api/chat/messages").json()] == ["user"]


# ----------------------------------------------------------------- key validation / model list
class ListingClient:
    def __init__(self, exc=None):
        self.exc, self.models = exc, self

    def list(self, config=None):
        if self.exc:
            raise self.exc
        return [object()]


@pytest.mark.parametrize(
    ("exc", "result"),
    [(None, True), (api_error(429, "quota"), True), (api_error(400, "API key not valid"), False),
     (api_error(401), False), (api_error(403), False), (api_error(404), False)],
)
def test_validate_api_key_results(monkeypatch, exc, result):
    monkeypatch.setattr(gemini, "make_client", lambda key: ListingClient(exc))
    assert gemini.validate_api_key(KEY) is result


@pytest.mark.parametrize("exc", [api_error(503, "overloaded"), TimeoutError("t"), ConnectionError("down")])
def test_validate_api_key_infrastructure_failures_are_ai_errors(monkeypatch, exc):
    monkeypatch.setattr(gemini, "make_client", lambda key: ListingClient(exc))
    with pytest.raises(gemini.HTTPException) as info:
        gemini.validate_api_key(KEY)
    assert info.value.status_code == 400 and info.value.detail.startswith("ai_error:")


def test_put_api_key_rejects_an_invalid_gemini_key(client, user, monkeypatch):
    monkeypatch.setattr(gemini, "make_client", lambda key: ListingClient(api_error(400, "API key not valid")))
    r = client.put("/api/me/api-key", json={"provider": "gemini", "api_key": KEY})
    assert r.status_code == 400 and r.json()["detail"] == "invalid_api_key"


def test_model_list_failure_is_an_ai_error(client, gem, monkeypatch):
    providers._gemini_cache.clear()

    class Failing(FakeGeminiClient):
        def list(self, config=None):
            raise api_error(503, "listing unavailable")

    monkeypatch.setattr(gemini, "make_client", lambda key: Failing())
    r = client.get("/api/ai/models", params={"provider": "gemini"})
    assert r.status_code == 400 and r.json()["detail"] == "ai_error: listing unavailable"


def test_gemini_model_cache_is_invalidated_by_a_new_key(client, gem, monkeypatch):
    clients = []

    def make(key):
        clients.append(key)
        return FakeGeminiClient()

    monkeypatch.setattr(gemini, "make_client", make)
    providers._gemini_cache.clear()
    client.get("/api/ai/models", params={"provider": "gemini"})
    client.get("/api/ai/models", params={"provider": "gemini"})
    assert len(clients) == 1  # second call served from the cache
    client.put("/api/me/api-key", json={"provider": "gemini", "api_key": "fake-placeholder-key-9999"})
    client.get("/api/ai/models", params={"provider": "gemini"})
    assert len(clients) == 2 and clients[-1] == "fake-placeholder-key-9999"


def test_model_ids_belong_to_a_provider():
    assert providers.model_provider("claude-opus-5-5") == "anthropic"
    assert providers.model_provider("gemini-2.5-flash") == "gemini"
    assert providers.model_provider("gpt-5") is None and providers.model_provider(None) is None


def test_anthropic_model_catalog_is_localized(client, user, monkeypatch):
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    uk = client.get("/api/ai/models", params={"provider": "anthropic"}).json()
    client.patch("/api/me", json={"locale": "en"})
    en = client.get("/api/ai/models", params={"provider": "anthropic"}).json()
    assert uk[0]["id"] == en[0]["id"] and uk[0]["description"] != en[0]["description"]
    assert "per 1M tokens" in en[0]["price_hint"] and "за 1 млн" in uk[0]["price_hint"]


# ----------------------------------------------------------------- blocked / odd answers
@pytest.mark.parametrize("finish", ["SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"])
def test_blocked_finish_reasons_give_a_polite_refusal(client, gem, finish):
    gem([gt.GenerateContentResponse(candidates=[gt.Candidate(finish_reason=finish)])])
    assert chat(client).json()["messages"][1]["text"] == "Вибач, з цим запитом я допомогти не можу."


def test_blocked_prompt_feedback_and_empty_candidates(client, gem):
    resp = gt.GenerateContentResponse(prompt_feedback=gt.GenerateContentResponsePromptFeedback(block_reason="SAFETY"))
    gem([resp, gt.GenerateContentResponse(candidates=[])])
    assert chat(client).status_code == 200
    assert chat(client).status_code == 200


@pytest.mark.parametrize(("locale", "expected"), [("uk", "Готово."), ("en", "Done.")])
def test_a_thoughts_only_answer_becomes_a_placeholder(client, gem, locale, expected):
    client.patch("/api/me", json={"locale": locale})
    gem([reply(gt.Part(text="internal reasoning", thought=True))])
    out = chat(client).json()
    assert out["messages"][1]["text"] == expected
    assert "internal reasoning" not in out["messages"][1]["text"]


def test_finish_reason_max_tokens_still_returns_the_text(client, gem):
    gem([reply(gt.Part(text="частина відповіді"), finish="MAX_TOKENS")])
    assert chat(client).json()["messages"][1]["text"] == "частина відповіді"


def test_runaway_function_calls_stop_after_eight_iterations(client, gem):
    fake = gem([reply(call("get_profile_and_plan", id_=f"c{i}")) for i in range(8)])
    out = chat(client).json()
    assert out["messages"][1]["text"] == "Не вдалося завершити це, спробуй ще раз."
    assert len(fake.requests) == 8


def test_function_errors_are_reported_to_the_model(client, gem):
    fake = gem([reply(call("delete_food_entry", id_="c1", id=987654)), reply(gt.Part(text="Не знайшла."))])
    assert chat(client).status_code == 200
    part = fake.requests[1]["contents"][-1].parts[0]
    assert part.function_response.name == "delete_food_entry"
    assert "not found" in part.function_response.response["error"]
    unknown = gem([reply(call("rm_rf", id_="c9")), reply(gt.Part(text="ок"))])
    chat(client)
    assert "unknown tool" in unknown.requests[1]["contents"][-1].parts[0].function_response.response["error"]


def test_function_results_are_wrapped_as_output(client, gem):
    fake = gem([reply(call("log_water", id_="c1", date=TODAY, ml=150)), reply(gt.Part(text="ok"))])
    out = chat(client).json()
    assert out["changed"] == ["water"] and out["messages"][1]["actions"][0]["type"] == "water_added"
    assert fake.requests[1]["contents"][-1].parts[0].function_response.response["output"]["water_ml"] == 150


# ----------------------------------------------------------------- preconditions
def test_gemini_chat_without_key_or_model(client, user, monkeypatch):
    assert chat(client).json() == {"detail": "no_api_key"}
    monkeypatch.setattr(gemini, "validate_api_key", lambda k: True)
    monkeypatch.setattr(gemini, "make_client", lambda key: FakeGeminiClient())
    client.put("/api/me/api-key", json={"provider": "gemini", "api_key": KEY})
    assert chat(client).json() == {"detail": "no_model"}


def test_deleting_the_active_key_disables_chat_again(client, gem):
    client.delete("/api/me/api-key", params={"provider": "gemini"})
    r = chat(client)
    assert r.status_code == 402 and r.json()["detail"] == "no_api_key"


# ----------------------------------------------------------------- photo -> product
PRODUCT = (
    '{"title":"Сік","brand":null,"category":"beverages","is_drink":true,"default_portion_g":200,'
    '"calories":45,"proteins":0.5,"fats":0,"carbohydrates":10,"fiber":0,"sugar":9,"sodium":5,"saturated_fat":0}'
)


def photo(client):
    return client.post("/api/products/from-photo", files={"image": ("a.jpg", JPEG, "image/jpeg")})


def test_gemini_photo_success_and_failures(client, gem):
    ok = gt.GenerateContentResponse(candidates=[gt.Candidate(
        content=gt.Content(role="model", parts=[gt.Part(text=PRODUCT)]), finish_reason="STOP")])
    gem([ok])
    p = photo(client).json()
    assert p["title"] == "Сік" and p["is_drink"] is True and p["per100"]["calories"] == 45

    blocked = gt.GenerateContentResponse(candidates=[gt.Candidate(finish_reason="SAFETY")])
    garbage = gt.GenerateContentResponse(candidates=[gt.Candidate(
        content=gt.Content(role="model", parts=[gt.Part(text="nope")]), finish_reason="STOP")])
    for script, detail in (
        ([blocked], "ai_error: the image could not be processed"),
        ([garbage], "ai_error: unreadable response"),
        ([api_error(429, "quota")], "ai_error: rate limit or quota reached, try again later"),
        ([api_error(401)], "ai_error: invalid API key"),
    ):
        gem(script)
        r = photo(client)
        assert r.status_code == 400 and r.json()["detail"] == detail
    assert len(client.get("/api/products/mine").json()) == 1  # failures created nothing


def test_gemini_declarations_cover_every_tool():
    from app.ai.tools import TOOL_DEFS, gemini_declarations

    decls = gemini_declarations()
    assert [d["name"] for d in decls] == [t["name"] for t in TOOL_DEFS]
    for d in decls:
        assert d["description"]
        if "parameters" in d:
            assert "additionalProperties" not in str(d["parameters"])
            gt.FunctionDeclaration(**d)  # the SDK accepts every converted schema
