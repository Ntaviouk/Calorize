"""Barcode lookup chain: local -> Open Food Facts -> AI web search -> not found with hints (no real network)."""
import json

import pytest
from google.genai import types as gt
from sqlalchemy import select

from app.ai import client as ai_client
from app.ai import barcode_web, gemini, vision
from app.db import SessionLocal
from app.models import Product
from app.services import barcode_lookup, off

MORSHYN = "4820017000277"
KEY = "fake-placeholder-key-0000"


class Block:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Resp:
    def __init__(self, text=None, stop_reason="end_turn", extra=()):
        self.stop_reason = stop_reason
        self.content = list(extra) + ([Block(type="text", text=text)] if text is not None else [])


class FakeClaude:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.requests.append(kw)
        nxt = self.script.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


class FakeOff:
    def __init__(self, product=None, status=1):
        self.product, self.status, self.calls = product, status, []

    def get(self, url, **kw):
        self.calls.append(url)
        body = {"status": self.status, "product": self.product} if self.product is not None else {"status": 0}
        return type("R", (), {"status_code": 200, "json": lambda s: body})()


def ai_json(**over):
    d = {
        "found": True, "title": "Вода мінеральна Моршинська", "brand": "Моршинська", "category": "beverages",
        "is_drink": True, "quantity": "1.5 л",
        "per100": {"calories": 0, "proteins": 0, "fats": 0, "carbohydrates": 0, "fiber": 0, "sugar": 0,
                   "added_sugar": 0, "sodium": 5, "saturated_fat": 0},
        "confidence": "high", "source_url": "https://silpo.ua/product/morshynska",
    }
    d.update(over)
    return json.dumps(d, ensure_ascii=False)


@pytest.fixture(autouse=True)
def _clean_neg():
    barcode_lookup.clear_negative_cache()


@pytest.fixture()
def offmock(monkeypatch):
    def install(product=None):
        fake = FakeOff(product)
        monkeypatch.setattr(off.requests, "get", fake.get)
        return fake

    return install


@pytest.fixture()
def claude(client, user, monkeypatch):
    monkeypatch.setattr(ai_client, "validate_api_key", lambda k: True)
    assert client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY}).status_code == 200
    assert client.patch("/api/me", json={"ai_model": "claude-sonnet-5-5"}).status_code == 200

    def install(script):
        fake = FakeClaude(script)
        monkeypatch.setattr(ai_client, "make_client", lambda key: fake)
        return fake

    return install


EMPTY_OFF = {"code": MORSHYN, "categories_tags": ["en:mineral-waters"], "lang": "uk"}


def test_empty_off_record_goes_to_ai_and_is_saved_globally(client, claude, offmock):
    offmock(EMPTY_OFF)
    ai = claude([Resp(ai_json())])
    r = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r.status_code == 200
    p = r.json()
    assert p["estimated"] is True and p["source"] == "ai" and p["source_url"] == "https://silpo.ua/product/morshynska"
    assert p["barcode"] == MORSHYN and p["is_drink"] is True and p["per100"]["sodium"] == 5
    tool = ai.requests[0]["tools"][0]
    assert tool["name"] == "web_search" and tool["type"] == "web_search_20260209" and tool["max_uses"] == 5
    with SessionLocal() as db:
        row = db.scalar(select(Product).where(Product.barcode == MORSHYN))
        assert row.owner_user_id is None and row.estimated is True
    # second scan is served from the local DB without another AI call
    r2 = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r2.json()["id"] == p["id"] and r2.json()["estimated"] is True
    assert len(ai.requests) == 1


def test_ai_not_found_returns_hint_and_negative_cache(client, claude, offmock):
    offmock(EMPTY_OFF)
    ai = claude([Resp('{"found": false}')])
    r = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r.status_code == 404 and r.json()["detail"] == "not_found"
    hint = r.json()["hint"]
    assert hint["title"] == "Мінеральна вода" and hint["category"] == "beverages" and hint["is_drink"] is True
    r = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r.status_code == 404 and r.json()["hint"]["title"] == "Мінеральна вода"
    assert len(ai.requests) == 1  # negative cache: no second AI call


def test_ai_error_is_not_found_not_400(client, claude, offmock):
    offmock(EMPTY_OFF)
    claude([RuntimeError("quota")])
    r = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r.status_code == 404 and r.json()["detail"] == "not_found"


def test_zero_calorie_water_with_name_is_complete(client, user, offmock):
    fake = offmock({"code": MORSHYN, "product_name": "Моршинська", "brands": "Моршинська",
                    "categories_tags": ["en:beverages", "en:waters", "en:mineral-waters"], "nutriments": {}})
    r = client.get(f"/api/products/barcode/{MORSHYN}")  # user has no AI key: must be accepted by OFF alone
    assert r.status_code == 200
    p = r.json()
    assert p["source"] == "off" and p["estimated"] is False and p["per100"]["calories"] == 0
    assert p["title"] == "Моршинська" and len(fake.calls) == 1


def test_name_without_energy_is_incomplete_and_uses_ai(client, claude, offmock):
    offmock({"code": "4820000000101", "product_name": "Сир кисломолочний", "brands": "Галичина",
             "categories_tags": ["en:dairies", "en:cheeses"], "nutriments": {}})
    ai = claude([Resp(ai_json(title="Сир кисломолочний", brand="Галичина", category="dairy", is_drink=False,
                              per100={"calories": 155, "proteins": 18, "fats": 9, "carbohydrates": 2}))])
    r = client.get("/api/products/barcode/4820000000101")
    assert r.status_code == 200 and r.json()["estimated"] is True and r.json()["per100"]["calories"] == 155
    assert len(ai.requests) == 1
    assert "Галичина" in ai.requests[0]["messages"][0]["content"]  # OFF hints are passed to the model
    with SessionLocal() as db:  # the incomplete OFF record was not cached as an 'off' product
        assert db.scalar(select(Product).where(Product.barcode == "4820000000101", Product.source == "off")) is None


def test_no_key_skips_ai_and_returns_hint(client, user, offmock):
    offmock({"code": "4820000000102", "product_name": "Сир", "brands": "Галичина",
             "categories_tags": ["en:cheeses"], "nutriments": {}})
    r = client.get("/api/products/barcode/4820000000102")
    assert r.status_code == 404
    assert r.json()["hint"]["title"] == "Сир" and r.json()["hint"]["brand"] == "Галичина"


def test_no_hint_when_off_has_nothing(client, user, offmock):
    offmock(None)
    r = client.get("/api/products/barcode/4820000000103")
    assert r.status_code == 404 and r.json() == {"detail": "not_found", "hint": None}


def test_pause_turn_is_continued(client, claude, offmock):
    offmock(EMPTY_OFF)
    ai = claude([Resp(None, "pause_turn", [Block(type="server_tool_use", id="s1", name="web_search", input={})]),
                 Resp(ai_json())])
    assert client.get(f"/api/products/barcode/{MORSHYN}").status_code == 200
    assert len(ai.requests) == 2 and ai.requests[1]["messages"][-1]["role"] == "assistant"


def test_gemini_google_search_grounding(client, user, monkeypatch, offmock):
    offmock(EMPTY_OFF)
    monkeypatch.setattr(gemini, "validate_api_key", lambda k: True)
    assert client.put("/api/me/api-key", json={"provider": "gemini", "api_key": KEY}).status_code == 200
    monkeypatch.setattr(gemini, "list_models", lambda k: [type("M", (), {
        "name": "models/gemini-3-flash", "display_name": "G", "description": "", "supported_actions": ["generateContent"]})()])
    assert client.patch("/api/me", json={"ai_model": "gemini-3-flash"}).status_code == 200
    seen = {}

    class Models:
        def generate_content(self, **kw):
            seen.update(kw)
            return gt.GenerateContentResponse(candidates=[gt.Candidate(
                content=gt.Content(role="model", parts=[gt.Part(text="```json\n" + ai_json() + "\n```")]),
                finish_reason=gt.FinishReason.STOP)])

    fake = type("C", (), {"models": Models()})()
    monkeypatch.setattr(gemini, "make_client", lambda key: fake)
    r = client.get(f"/api/products/barcode/{MORSHYN}")
    assert r.status_code == 200 and r.json()["estimated"] is True
    assert seen["config"].tools[0].google_search is not None


def test_from_photo_with_barcode_is_global_and_replaces_estimate(client, claude, offmock, monkeypatch):
    claude([])
    label = {"title": "Печиво Тестове", "brand": "Рошен", "category": "sweets", "is_drink": False,
             "default_portion_g": 30, "calories": 450, "proteins": 6, "fats": 18, "carbohydrates": 65,
             "fiber": 2, "sugar": 25, "sodium": 380, "saturated_fat": 8}
    monkeypatch.setattr(vision, "product_from_photo", lambda *a, **k: dict(label))
    files = {"image": ("a.jpg", b"\xff\xd8\xff\xe0abc", "image/jpeg")}
    r = client.post("/api/products/from-photo", files=files, data={"barcode": "4820000000555"})
    assert r.status_code == 200 and r.json()["is_mine"] is False and r.json()["barcode"] == "4820000000555"
    with SessionLocal() as db:
        assert db.scalar(select(Product).where(Product.barcode == "4820000000555")).owner_user_id is None
    assert client.get("/api/products/barcode/4820000000555").json()["id"] == r.json()["id"]
    # without a barcode the product stays private
    r = client.post("/api/products/from-photo", files=files)
    assert r.json()["is_mine"] is True


def test_manual_product_with_barcode_found_by_owner_only(client, user):
    r = client.post("/api/products", json={"title": "Моє", "barcode": "4820000000777",
                                           "per100": {"calories": 100, "proteins": 1, "fats": 1, "carbohydrates": 1}})
    assert r.status_code == 200 and r.json()["is_mine"] is True
    assert client.get("/api/products/barcode/4820000000777").json()["id"] == r.json()["id"]


# ----------------------------------------------------------------- pure functions
def test_map_record_name_fallbacks_and_completeness():
    m = off.map_record({"code": "1", "product_name_ru": "Вода", "categories_tags": ["en:waters"]})
    assert m["title"] == "Вода" and m["nutrition_complete"] is True
    m = off.map_record({"code": "1", "generic_name_uk": "Сік яблучний", "categories_tags": ["en:juices"], "nutriments": {}})
    assert m["title"] == "Сік яблучний" and m["nutrition_complete"] is False
    m = off.map_record({"code": "1", "brands": "Моршинська", "categories_tags": ["en:mineral-waters"]})
    assert m["name_is_fallback"] is True and m["nutrition_complete"] is False and "Моршинська" in m["title"]
    assert off.map_record({"code": "1", "categories_tags": ["en:beverages"]}) is None
    m = off.map_record({"code": "1", "product_name": "X", "nutriments": {"energy_100g": 418.4}})
    assert m["nutrition_complete"] is True and m["per100"]["calories"] == 100
    sweet = off.map_record({"code": "1", "product_name": "Чай з цукром", "categories_tags": ["en:teas", "en:sweetened-beverages"]})
    assert sweet["nutrition_complete"] is False


def test_validate_rejects_bad_ai_answers():
    ok = json.loads(ai_json())
    assert barcode_web.validate(ok)["title"].startswith("Вода")
    assert barcode_web.validate({**ok, "found": False}) is None
    assert barcode_web.validate({**ok, "confidence": "low"}) is None
    assert barcode_web.validate({**ok, "per100": {**ok["per100"], "calories": 1200}}) is None
    assert barcode_web.validate({**ok, "per100": {"calories": 400, "proteins": 60, "fats": 40, "carbohydrates": 20}}) is None
    assert barcode_web.validate({**ok, "category": "nonsense"})["category"] == "other"
    assert barcode_web.extract_json('Ось: ```json\n{"found": false}\n``` дякую') == {"found": False}
