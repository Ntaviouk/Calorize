"""AI barcode lookup internals (parsing, validation, provider calls), Open Food Facts search, Google token check."""
import json
import time

import pytest
from google.genai import types as gt
from sqlalchemy import select

from app.ai import barcode_web
from app.db import SessionLocal
from app.models import Product
from app.services import google_auth, off
from tests.fakes import Block

GOOD = {
    "found": True, "title": "Йогурт", "brand": " Галичина ", "category": "dairy", "is_drink": False, "quantity": "125 г",
    "per100": {"calories": 60, "proteins": 4, "fats": 2, "carbohydrates": 7, "sugar": 6, "saturated_fat": 1},
    "confidence": "high", "source_url": "https://silpo.ua/p/1",
}


# ----------------------------------------------------------------- extract_json
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", None),
        (None, None),
        ("no json here", None),
        ('{"a": 1}', {"a": 1}),
        ('Ось результат: {"a": 1} дякую', {"a": 1}),
        ('```json\n{"a": 1}\n```', {"a": 1}),
        ('{"t": "a } b", "n": {"x": 1}}', {"t": "a } b", "n": {"x": 1}}),
        ('{"t": "quote \\" inside", "k": 2}', {"t": 'quote " inside', "k": 2}),
        ('{broken} {"ok": true}', {"ok": True}),
        ('[1, 2, 3]', None),
        ('{"unterminated": ', None),
        ('{"a": 1} {"b": 2}', {"a": 1}),
    ],
)
def test_extract_json_is_defensive(text, expected):
    assert barcode_web.extract_json(text) == expected


# ----------------------------------------------------------------- validate
def v(**over):
    d = json.loads(json.dumps(GOOD))
    for k, val in over.items():
        if k == "per100" and isinstance(val, dict):
            d["per100"].update(val)
        else:
            d[k] = val
    return d


@pytest.mark.parametrize(
    "answer",
    [
        None, [], "text", {}, {"found": False}, {"found": "true"}, {"found": 1},
        v(title=""), v(title="   "), v(title=None), v(confidence="low"), v(confidence="LOW"),
        v(per100=None), v(per100="x"), {**GOOD, "per100": {"proteins": 1}},
        v(per100={"calories": -1}), v(per100={"calories": 901}), v(per100={"calories": "много"}),
        v(per100={"proteins": 101}), v(per100={"sodium": 40001}), v(per100={"fiber": "x"}),
        v(per100={"proteins": 50, "fats": 40, "carbohydrates": 20}),  # sums to > 105 g per 100 g
        v(per100={"fats": 2, "saturated_fat": 5}),
        v(per100={"carbohydrates": 7, "sugar": 20}),
    ],
)
def test_validate_rejects_implausible_answers(answer):
    assert barcode_web.validate(answer) is None


def test_validate_normalizes_a_good_answer():
    out = barcode_web.validate(GOOD)
    assert out["brand"] == "Галичина" and out["category"] == "dairy" and out["source_url"] == "https://silpo.ua/p/1"
    assert out["per100"]["calories"] == 60 and out["per100"]["fiber"] == 0.0 and out["per100"]["added_sugar"] == 0.0
    assert out["is_drink"] is False and out["quantity"] == "125 г" and out["confidence"] == "high"


def test_validate_edge_values_and_defaults():
    out = barcode_web.validate(v(per100={"calories": 900, "proteins": 0, "fats": 100, "carbohydrates": 5, "saturated_fat": 50}))
    assert out["per100"]["calories"] == 900
    assert barcode_web.validate(v(per100={"calories": 0}))["per100"]["calories"] == 0  # zero-calorie products exist
    odd = barcode_web.validate(v(title="т" * 400, brand="", category="bogus", source_url="javascript:alert(1)",
                                 confidence=None, quantity="", is_drink=1))
    assert len(odd["title"]) == 255 and odd["brand"] is None and odd["category"] == "other"
    assert odd["source_url"] is None and odd["confidence"] == "medium" and odd["quantity"] is None and odd["is_drink"] is True
    assert barcode_web.validate(v(per100={"fiber": None, "sugar": None}))["per100"]["sugar"] == 0.0


def test_prompt_mentions_code_hint_and_retailers():
    p = barcode_web.build_prompt("4820000000019", {"title": "Сир", "brand": "Х", "category": None, "quantity": "200 г", "junk": "no"})
    assert "4820000000019" in p and "Сир" in p and "200 г" in p and "silpo.ua" in p and "junk" not in p
    assert "Already known" not in barcode_web.build_prompt("4820000000019", None)
    assert "Already known" not in barcode_web.build_prompt("4820000000019", {"title": None})


# ----------------------------------------------------------------- Claude provider
class Msg:
    def __init__(self, content, stop="end_turn"):
        self.content, self.stop_reason = content, stop


class ClaudeFake:
    def __init__(self, script):
        self.script, self.calls, self.beta = list(script), [], self
        self.messages = self

    def with_options(self, **kw):
        self.options = kw
        return self

    def create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


def web_result(url=None, error=False):
    content = type("E", (), {"error_code": "max_uses_exceeded"})() if error else [type("R", (), {"url": url})()]
    return Block(type="web_search_tool_result", content=content)


ANSWER = Block(type="text", text=json.dumps(GOOD))


def lookup_claude(script, model="claude-sonnet-5-5"):
    fake = ClaudeFake(script)
    return barcode_web.lookup("anthropic", fake, model, "4820000000019", None), fake


def test_claude_uses_the_dated_tool_and_the_basic_one_for_haiku():
    _, fake = lookup_claude([Msg([ANSWER])])
    assert fake.calls[0]["tools"] == [barcode_web.CLAUDE_TOOL] and fake.calls[0]["output_config"] == {"effort": "medium"}
    assert fake.options["max_retries"] == 0 and fake.options["timeout"] <= barcode_web.AI_BUDGET_S
    _, fake = lookup_claude([Msg([ANSWER])], model="claude-haiku-5-5")
    assert fake.calls[0]["tools"] == [barcode_web.CLAUDE_TOOL_BASIC]


def test_claude_source_url_falls_back_to_the_search_result():
    no_url = Block(type="text", text=json.dumps({**GOOD, "source_url": None}))
    out, _ = lookup_claude([Msg([web_result("https://zakaz.ua/x"), no_url])])
    assert out["source_url"] == "https://zakaz.ua/x"
    out, _ = lookup_claude([Msg([web_result("https://zakaz.ua/x"), ANSWER])])
    assert out["source_url"] == "https://silpo.ua/p/1"  # the model's own URL wins


def test_claude_search_tool_errors_are_tolerated():
    out, _ = lookup_claude([Msg([web_result(error=True), ANSWER])])
    assert out["title"] == "Йогурт"


def test_claude_refusal_and_unparseable_answers():
    with pytest.raises(ValueError):
        lookup_claude([Msg([], "refusal")])
    out, _ = lookup_claude([Msg([Block(type="text", text="I could not find anything")])])
    assert out is None


def test_claude_gives_up_after_too_many_pauses():
    pauses = [Msg([Block(type="text", text="searching…")], "pause_turn") for _ in range(barcode_web.MAX_PAUSES + 1)]
    out, fake = lookup_claude(pauses)
    assert out is None and len(fake.calls) == barcode_web.MAX_PAUSES + 1


def test_claude_budget_exhaustion_raises_timeout(monkeypatch):
    monkeypatch.setattr(barcode_web, "AI_BUDGET_S", 0.5)
    with pytest.raises(TimeoutError):
        lookup_claude([Msg([ANSWER])])


# ----------------------------------------------------------------- Gemini provider
class GeminiFake:
    def __init__(self, resp):
        self.resp, self.calls, self.models = resp, [], self

    def generate_content(self, **kw):
        self.calls.append(kw)
        return self.resp


def gresp(text, finish="STOP", chunks=None):
    gm = gt.GroundingMetadata(grounding_chunks=chunks) if chunks is not None else None
    return gt.GenerateContentResponse(candidates=[gt.Candidate(
        content=gt.Content(role="model", parts=[gt.Part(text=text)]), finish_reason=finish, grounding_metadata=gm)])


def lookup_gemini(resp):
    fake = GeminiFake(resp)
    return barcode_web.lookup("gemini", fake, "gemini-3.1-flash", "4820000000019", None), fake


def test_gemini_grounding_url_is_used_when_the_answer_has_none():
    chunk = gt.GroundingChunk(web=gt.GroundingChunkWeb(uri="https://vertexaisearch.example/redirect/1"))
    out, fake = lookup_gemini(gresp(json.dumps({**GOOD, "source_url": None}), chunks=[chunk]))
    assert out["source_url"] == "https://vertexaisearch.example/redirect/1"
    assert fake.calls[0]["config"].tools[0].google_search is not None


def test_gemini_without_grounding_metadata_and_blocked_answers():
    out, _ = lookup_gemini(gresp(json.dumps(GOOD)))
    assert out["source_url"] == "https://silpo.ua/p/1"
    out, _ = lookup_gemini(gresp(json.dumps({**GOOD, "source_url": None}), chunks=[gt.GroundingChunk()]))
    assert out["source_url"] is None
    with pytest.raises(ValueError):
        lookup_gemini(gresp("x", finish="SAFETY"))


def test_gemini_budget_exhaustion_raises_timeout(monkeypatch):
    monkeypatch.setattr(barcode_web, "AI_BUDGET_S", 0.5)
    with pytest.raises(TimeoutError):
        lookup_gemini(gresp(json.dumps(GOOD)))


# ----------------------------------------------------------------- the lookup chain: timeouts
def test_barcode_ai_timeout_is_a_soft_failure(client, user, monkeypatch):
    from app.ai import client as ai_client
    from app.services import barcode_lookup
    from tests.fakes import ScriptedAnthropicServer

    barcode_lookup.clear_negative_cache()
    srv = ScriptedAnthropicServer()
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-0000"})
    client.patch("/api/me", json={"ai_model": "claude-sonnet-5-5"})
    monkeypatch.setattr(barcode_web, "AI_BUDGET_S", -1.9)  # the caller waits AI_BUDGET_S + 2 = 0.1 s
    monkeypatch.setattr(barcode_web, "lookup", lambda *a, **k: time.sleep(0.5))
    r = client.get("/api/products/barcode/4820000009999")
    assert r.status_code == 404 and r.json()["detail"] == "not_found"
    assert any(key[0] == "err" for key in barcode_lookup._neg)  # a timeout is remembered as a (short-lived) error
    barcode_lookup.clear_negative_cache()


# ----------------------------------------------------------------- photo scan replaces a web estimate
def test_photo_with_barcode_replaces_the_estimated_global_product(client, user, monkeypatch):
    from app.ai import client as ai_client
    from app.ai import vision
    from tests.fakes import ScriptedAnthropicServer

    srv = ScriptedAnthropicServer()
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": "fake-placeholder-key-0000"})
    client.patch("/api/me", json={"ai_model": "claude-haiku-5-5"})
    with SessionLocal() as db:
        db.add(Product(owner_user_id=None, title="Оцінка з вебу", barcode="4820000011111", source="ai", estimated=True,
                       source_url="https://example.com", calories=999))
        db.commit()
    label = {"title": "Печиво з етикетки", "brand": "Рошен", "category": "sweets", "is_drink": False,
             "default_portion_g": 30, "calories": 450, "proteins": 6, "fats": 18, "carbohydrates": 65}
    monkeypatch.setattr(vision, "product_from_photo", lambda *a, **k: dict(label))
    r = client.post("/api/products/from-photo", files={"image": ("a.jpg", b"\xff\xd8\xff\xe0abc", "image/jpeg")},
                    data={"barcode": "4820000011111"})
    assert r.status_code == 200
    p = r.json()
    assert p["title"] == "Печиво з етикетки" and p["estimated"] is False and p["source_url"] is None
    assert p["per100"]["calories"] == 450 and p["per100"]["sodium"] == 0 and p["is_mine"] is False
    with SessionLocal() as db:
        rows = list(db.scalars(select(Product).where(Product.barcode == "4820000011111")))
    assert len(rows) == 1  # replaced, not duplicated


# ----------------------------------------------------------------- Open Food Facts
class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


def test_off_search_maps_results_and_drops_empty_ones(monkeypatch):
    body = {"products": [
        {"code": "1", "product_name": "Печиво", "nutriments": {"energy-kcal_100g": 450, "proteins_100g": 6}},
        {"code": "2", "product_name": "Без калорій", "nutriments": {"energy-kcal_100g": 0}},
        {"code": "3", "nutriments": {"energy-kcal_100g": 100}},  # nameless
    ]}
    seen = {}
    monkeypatch.setattr(off.requests, "get", lambda url, **kw: seen.update(url=url, **kw) or Resp(200, body))
    res = off.search_products("печиво", 5)
    assert [r["title"] for r in res] == ["Печиво"] and seen["params"]["search_terms"] == "печиво"
    assert seen["params"]["tag_0"] == "ukraine" and seen["headers"]["User-Agent"].startswith("Calorize")


@pytest.mark.parametrize("resp", [Resp(500), Resp(404), Resp(200, {"products": None})])
def test_off_search_and_barcode_fail_soft_on_bad_responses(monkeypatch, resp):
    monkeypatch.setattr(off.requests, "get", lambda *a, **k: resp)
    assert off.search_products("x") == []
    assert off.fetch_barcode("123456789012") is None


def test_off_barcode_edge_cases(monkeypatch):
    monkeypatch.setattr(off.requests, "get", lambda *a, **k: Resp(200, {"status": 0}))
    assert off.fetch_barcode("123456789012") is None
    monkeypatch.setattr(off.requests, "get", lambda *a, **k: Resp(200, {"status": 1, "product": {}}))
    assert off.fetch_barcode("123456789012") is None
    monkeypatch.setattr(off.requests, "get", lambda *a, **k: Resp(200, {"status": 1, "product": {"product_name": "Х", "nutriments": {"energy-kcal_100g": 10}}}))
    assert off.fetch_barcode("123456789012")["barcode"] == "123456789012"  # code filled from the request


def test_off_energy_unit_fallbacks():
    kj = off.map_record({"code": "1", "product_name": "A", "nutriments": {"energy-kj_100g": 836.8}})
    assert kj["per100"]["calories"] == 200 and kj["nutrition_complete"] is True
    bad = off.map_record({"code": "1", "product_name": "A", "nutriments": {"proteins_100g": "many", "energy-kcal_100g": ""}})
    assert bad["per100"]["proteins"] == 0 and bad["nutrition_complete"] is False


# ----------------------------------------------------------------- Google ID token verification
def test_google_credential_is_verified_against_the_configured_client_id(monkeypatch):
    from google.oauth2 import id_token

    seen = {}

    def fake_verify(credential, request, audience):
        seen.update(credential=credential, audience=audience)
        return {"sub": "1", "email": "u@example.com"}

    monkeypatch.setattr(id_token, "verify_oauth2_token", fake_verify)
    assert google_auth.verify_google_credential("token-value") == {"sub": "1", "email": "u@example.com"}
    assert seen["credential"] == "token-value" and seen["audience"].endswith(".apps.googleusercontent.com")
