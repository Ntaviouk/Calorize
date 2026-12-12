"""Anthropic path with the REAL SDK talking to a scripted fake server: serialization, error mapping, history replay."""
import json

import httpx2
import pytest
from sqlalchemy import select

from app.ai import client as ai_client
from app.db import SessionLocal
from app.models import ChatMessage
from tests.conftest import setup_profile
from tests.factories import TODAY
from tests.fakes import ScriptedAnthropicServer, error_json, message_json

KEY = "fake-placeholder-key-0000"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def text_block(t):
    return {"type": "text", "text": t}


def tool_block(id_, name, **inp):
    return {"type": "tool_use", "id": id_, "name": name, "input": inp}


@pytest.fixture()
def server(client, user, monkeypatch):
    """A user with an Anthropic key + model whose SDK client is routed to a ScriptedAnthropicServer."""
    setup_profile(client)
    srv = ScriptedAnthropicServer()
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    r = client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    assert r.status_code == 200, r.text
    assert client.patch("/api/me", json={"ai_model": "claude-haiku-5-5"}).status_code == 200
    return srv


def chat(client, text="привіт", **kw):
    return client.post("/api/chat", data={"text": text, "date": TODAY, **kw})


# ----------------------------------------------------------------- API errors -> `ai_error: …`
@pytest.mark.parametrize(
    ("status", "error_type", "expected"),
    [
        (401, "authentication_error", "ai_error: invalid API key"),
        (429, "rate_limit_error", "ai_error: rate limit reached, try again in a minute"),
        (403, "permission_error", "ai_error: not allowed"),
        (400, "invalid_request_error", "ai_error: not allowed"),
        (404, "not_found_error", "ai_error: not allowed"),
        (500, "api_error", "ai_error: not allowed"),
        (503, "overloaded_error", "ai_error: not allowed"),
        (529, "overloaded_error", "ai_error: not allowed"),
    ],
)
def test_http_errors_map_to_ai_error_and_leave_no_trace(client, server, status, error_type, expected):
    server.script = [(status, error_json(error_type, "not allowed"))]
    r = chat(client)
    assert r.status_code == 400 and r.json()["detail"] == expected
    assert client.get("/api/chat/messages").json() == []  # the failed turn is rolled back


@pytest.mark.parametrize(
    "exc",
    [httpx2.ReadTimeout("timed out"), httpx2.ConnectTimeout("timed out"), httpx2.ConnectError("refused"),
     httpx2.RemoteProtocolError("server disconnected")],
    ids=lambda e: type(e).__name__,
)
def test_timeouts_and_connection_errors_map_to_ai_error(client, server, exc):
    server.script = [exc]
    r = chat(client)
    assert r.status_code == 400 and r.json()["detail"] == "ai_error: could not reach the Anthropic API"
    assert client.get("/api/chat/messages").json() == []


def test_error_after_tools_ran_keeps_the_partial_work_and_reports_the_error(client, server):
    server.script = [
        message_json([tool_block("t1", "log_water", date=TODAY, ml=300)], "tool_use"),
        (503, error_json("overloaded_error", "Overloaded")),
    ]
    r = chat(client, "300 мл води")
    assert r.status_code == 400 and r.json()["detail"] == "ai_error: Overloaded"
    assert client.get(f"/api/water/{TODAY}").json()["water_ml"] == 300  # the tool already committed
    # the user's message is kept (something happened), hidden tool rows are stored but not listed
    assert [m["role"] for m in client.get("/api/chat/messages").json()] == ["user"]


def test_invalid_key_on_validation_is_a_400_and_nothing_is_stored(client, user, monkeypatch):
    srv = ScriptedAnthropicServer(models_status=401)
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    r = client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    assert r.status_code == 400 and r.json()["detail"] == "invalid_api_key"
    assert client.get("/api/me").json()["providers"]["anthropic"]["has_key"] is False


@pytest.mark.parametrize(("status", "valid"), [(200, True), (401, False), (403, False), (400, False), (500, False),
                                               (429, True)])
def test_key_validation_by_models_list_status(client, user, monkeypatch, status, valid):
    srv = ScriptedAnthropicServer(models_status=status)
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    assert ai_client.validate_api_key(KEY) is valid
    assert srv.requests[0]["path"] == "/v1/models" and srv.requests[0]["json"] is None


def test_key_validation_unreachable_api(client, user, monkeypatch):
    class Boom(ScriptedAnthropicServer):
        def __call__(self, request):
            raise httpx2.ConnectError("dns")

    monkeypatch.setattr(ai_client, "make_client", lambda key: Boom().client(key))
    r = client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    assert r.status_code == 400 and r.json()["detail"] == "ai_error: could not reach the Anthropic API"


def test_map_error_handles_unexpected_exception_types():
    e = ai_client.map_error(RuntimeError("boom"))
    assert e.status_code == 400 and e.detail == "ai_error: boom"


# ----------------------------------------------------------------- what the app sends
def test_request_carries_model_tools_system_and_beta_flags(client, server):
    server.script = [message_json([text_block("Привіт!")])]
    assert chat(client).status_code == 200
    call = server.messages_calls[0]
    body = call["json"]
    assert call["method"] == "POST" and call["path"] == "/v1/messages"
    assert body["model"] == "claude-haiku-5-5" and body["max_tokens"] == 16000
    assert body["output_config"] == {"effort": "low"}
    assert body["thinking"] == {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}
    assert body["fallbacks"] == "default"
    assert call["headers"]["anthropic-beta"] == f"{ai_client.FALLBACK_BETA},{ai_client.THINKING_BINDING_BETA}"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert len(body["tools"]) == 14 and all("strict" in t for t in body["tools"])
    assert body["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    first = body["messages"][-1]
    assert first["role"] == "user" and "<context>" in first["content"][0]["text"] and "привіт" in first["content"][0]["text"]


def test_tool_loop_over_the_wire(client, server):
    buck = client.get("/api/products/search", params={"q": "гречка"}).json()[0]
    entry = {"date": TODAY, "meal": 2, "product_id": buck["id"], "product": None, "grams": 150, "approximate": False,
             "calories": None, "proteins": None, "fats": None, "carbohydrates": None, "is_drink": None, "category": None}
    server.script = [
        message_json([text_block("Шукаю."), tool_block("toolu_a", "search_products", query="гречка")], "tool_use"),
        message_json([tool_block("toolu_b", "add_food_entries", entries=[entry])], "tool_use"),
        message_json([text_block("Додала гречку на обід.")]),
    ]
    r = chat(client, "гречка на обід")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["messages"][1]["text"] == "Додала гречку на обід."
    assert [a["type"] for a in out["messages"][1]["actions"]] == ["food_added"] and out["changed"] == ["diary"]
    # 2nd request: assistant tool_use block + user tool_result, exactly as the SDK serialized them
    second = server.messages_calls[1]["json"]["messages"]
    assert second[-2]["role"] == "assistant" and second[-2]["content"][1] == tool_block("toolu_a", "search_products", query="гречка")
    result = second[-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_a"
    assert json.loads(result["content"])[0]["id"] == buck["id"]
    assert client.get(f"/api/diary/{TODAY}").json()["meals"]["2"][0]["grams"] == 150


def test_tool_errors_are_returned_to_the_model_with_is_error(client, server):
    server.script = [
        message_json([tool_block("t1", "delete_food_entry", id=424242)], "tool_use"),
        message_json([text_block("Не знайшла.")]),
    ]
    assert chat(client, "видали").json()["messages"][1]["actions"] == []
    result = server.messages_calls[1]["json"]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "not found" in result["content"]


def test_unknown_tool_name_does_not_crash_the_loop(client, server):
    server.script = [
        message_json([tool_block("t1", "format_disk", path="/")], "tool_use"),
        message_json([text_block("Не можу.")]),
    ]
    assert chat(client).status_code == 200
    result = server.messages_calls[1]["json"]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "unknown tool" in result["content"]


# ----------------------------------------------------------------- stop reasons
def test_refusal_becomes_a_polite_stored_answer(client, server):
    server.script = [message_json([], "refusal")]
    out = chat(client).json()
    assert out["messages"][1]["text"] == "Вибач, з цим запитом я допомогти не можу."


def test_refusal_is_localized(client, server):
    client.patch("/api/me", json={"locale": "en"})
    server.script = [message_json([], "refusal")]
    assert chat(client).json()["messages"][1]["text"] == "Sorry, I can't help with that request."


def test_pause_turn_continues_the_same_turn(client, server):
    server.script = [
        message_json([{"type": "text", "text": "…"}], "pause_turn"),
        message_json([text_block("Готово після паузи.")]),
    ]
    assert chat(client).json()["messages"][1]["text"] == "Готово після паузи."
    assert len(server.messages_calls) == 2
    assert server.messages_calls[1]["json"]["messages"][-1]["role"] == "assistant"  # replayed for the continuation


@pytest.mark.parametrize("stop", ["max_tokens", "stop_sequence", "end_turn"])
def test_other_stop_reasons_end_the_turn_with_the_visible_text(client, server, stop):
    server.script = [message_json([text_block("Відповідь"), text_block("друга частина")], stop)]
    assert chat(client).json()["messages"][1]["text"] == "Відповідь\nдруга частина"


@pytest.mark.parametrize(("locale", "expected"), [("uk", "Готово."), ("en", "Done.")])
def test_empty_final_text_gets_a_placeholder(client, server, locale, expected):
    client.patch("/api/me", json={"locale": locale})
    server.script = [message_json([])]
    assert chat(client).json()["messages"][1]["text"] == expected


@pytest.mark.parametrize(("locale", "expected"), [
    ("uk", "Не вдалося завершити це, спробуй ще раз."), ("en", "I could not finish that, please try again.")])
def test_runaway_tool_loop_stops_after_eight_iterations(client, server, locale, expected):
    client.patch("/api/me", json={"locale": locale})
    server.script = [message_json([tool_block(f"t{i}", "get_profile_and_plan")], "tool_use") for i in range(8)]
    out = chat(client).json()
    assert out["messages"][1]["text"] == expected
    assert len(server.messages_calls) == 8 and not server.script


def test_parallel_tool_results_go_back_in_one_user_message(client, server):
    server.script = [
        message_json([tool_block("p1", "log_water", date=TODAY, ml=100), tool_block("p2", "log_water", date=TODAY, ml=200),
                      tool_block("p3", "log_weight", date=TODAY, kg=90.5)], "tool_use"),
        message_json([text_block("ok")]),
    ]
    out = chat(client).json()
    assert [a["type"] for a in out["messages"][1]["actions"]] == ["water_added", "water_added", "weight_logged"]
    assert set(out["changed"]) == {"water", "weight", "profile"}
    last = server.messages_calls[1]["json"]["messages"][-1]
    assert [b["tool_use_id"] for b in last["content"]] == ["p1", "p2", "p3"]
    assert client.get(f"/api/water/{TODAY}").json()["water_ml"] == 300


# ----------------------------------------------------------------- stored history is replayed unchanged
THINKING = {"type": "thinking", "thinking": "Користувач хоче воду.", "signature": "sig-abc-123"}


def test_provider_blocks_are_stored_and_replayed_unchanged(client, server):
    server.script = [
        message_json([THINKING, tool_block("t1", "log_water", date=TODAY, ml=250)], "tool_use"),
        message_json([text_block("Записала.")]),
        message_json([text_block("Ще щось?")]),
    ]
    assert chat(client, "250 мл").status_code == 200
    with SessionLocal() as db:
        rows = list(db.scalars(select(ChatMessage).order_by(ChatMessage.id)))
    assert [(r.role, r.provider) for r in rows] == [("user", "anthropic"), ("assistant", "anthropic"),
                                                    ("user", "anthropic"), ("assistant", "anthropic")]
    assert rows[1].content[0] == THINKING  # thinking block + signature untouched
    assert rows[1].display_text is None and rows[2].display_text is None  # tool turns are hidden
    assert rows[3].display_text == "Записала."

    assert chat(client, "дякую").status_code == 200
    replay = server.messages_calls[2]["json"]["messages"]
    assert replay[1] == {"role": "assistant", "content": rows[1].content}  # byte-for-byte what we stored
    assert replay[2]["role"] == "user" and replay[2]["content"][0]["type"] == "tool_result"
    assert [m["role"] for m in replay] == ["user", "assistant", "user", "assistant", "user"]


def test_history_is_capped_and_never_starts_mid_turn(client, server):
    server.script = [message_json([text_block(f"відповідь {i}")]) for i in range(16)]
    for i in range(16):
        assert chat(client, f"питання {i}").status_code == 200
    server.script = [message_json([text_block("останнє")])]
    chat(client, "фінал")
    sent = server.messages_calls[-1]["json"]["messages"]
    assert len(sent) <= 21  # 20 replayed rows + the new message
    assert sent[0]["role"] == "user" and isinstance(sent[0]["content"], list)
    assert sent[-1]["role"] == "user" and "фінал" in sent[-1]["content"][0]["text"]
    assert [m["role"] for m in sent][::2] == ["user"] * len(sent[::2])  # strictly alternating


def test_a_past_photo_is_replayed_as_a_text_note(client, server):
    server.script = [message_json([text_block("Схоже на борщ.")]), message_json([text_block("ок")])]
    r = client.post("/api/chat", data={"text": "що це?", "date": TODAY}, files={"image": ("p.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200
    first_user = server.messages_calls[0]["json"]["messages"][-1]["content"]
    assert first_user[0]["type"] == "image" and first_user[0]["source"]["media_type"] == "image/jpeg"
    chat(client, "дякую")
    replay = server.messages_calls[1]["json"]["messages"][0]
    assert replay["content"][0] == {"type": "text", "text": "[photo sent earlier]"}
    assert not any(b["type"] == "image" for m in server.messages_calls[1]["json"]["messages"]
                   for b in (m["content"] if isinstance(m["content"], list) else []))


# ----------------------------------------------------------------- precondition errors
def test_chat_without_key_or_model(client, user, monkeypatch):
    assert chat(client).json() == {"detail": "no_api_key"}
    srv = ScriptedAnthropicServer()
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    r = chat(client)
    assert r.status_code == 402 and r.json() == {"detail": "no_model"}
    assert srv.messages_calls == []  # nothing is sent without a chosen model
    assert client.get("/api/chat/messages").json() == []


def test_chat_with_a_key_that_can_no_longer_be_decrypted(client, server):
    from app.models import User

    with SessionLocal() as db:
        u = db.scalars(select(User)).first()
        u.anthropic_key_enc = "not-a-valid-fernet-token"
        db.commit()
    r = chat(client)
    assert r.status_code == 402 and r.json()["detail"] == "no_api_key"


# ----------------------------------------------------------------- photo -> product
def photo(client, **kw):
    return client.post("/api/products/from-photo", files={"image": ("a.jpg", JPEG, kw.pop("ctype", "image/jpeg"))}, **kw)


PRODUCT_JSON = {"title": "Йогурт", "brand": "Галичина", "category": "dairy", "is_drink": False, "default_portion_g": 125,
                "calories": 60, "proteins": 4, "fats": 2, "carbohydrates": 7, "fiber": 0, "sugar": 6, "sodium": 50,
                "saturated_fat": 1}


def test_from_photo_uses_structured_output_and_creates_a_private_product(client, server):
    server.script = [message_json([text_block(json.dumps(PRODUCT_JSON))])]
    r = photo(client)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["title"] == "Йогурт" and p["is_mine"] and p["source"] == "ai" and p["per100"]["calories"] == 60
    body = server.messages_calls[0]["json"]
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"


def test_from_photo_hint_is_passed_to_the_model(client, server):
    server.script = [message_json([text_block(json.dumps(PRODUCT_JSON))])]
    photo(client, data={"hint": "Йогурт Галичина 2%"})
    assert "Йогурт Галичина 2%" in server.messages_calls[0]["json"]["messages"][0]["content"][1]["text"]


@pytest.mark.parametrize(
    ("script", "detail"),
    [
        ([message_json([], "refusal")], "ai_error: the image could not be processed"),
        ([message_json([text_block("this is not json")])], "ai_error: unreadable response"),
        ([(401, error_json("authentication_error", "x"))], "ai_error: invalid API key"),
        ([(429, error_json("rate_limit_error", "x"))], "ai_error: rate limit reached, try again in a minute"),
        ([httpx2.ConnectError("x")], "ai_error: could not reach the Anthropic API"),
    ],
)
def test_from_photo_errors(client, server, script, detail):
    server.script = script
    r = photo(client)
    assert r.status_code == 400 and r.json()["detail"] == detail
    assert client.get("/api/products/mine").json() == []


def test_from_photo_input_checks(client, server):
    assert photo(client, ctype="image/gif").status_code == 415
    big = client.post("/api/products/from-photo", files={"image": ("a.jpg", b"\xff\xd8\xff" + b"0" * (8 * 1024 * 1024), "image/jpeg")})
    assert big.status_code == 413
    assert server.messages_calls == []


def test_from_photo_needs_key_and_model(client, user, monkeypatch):
    assert photo(client).json() == {"detail": "no_api_key"}
    srv = ScriptedAnthropicServer()
    monkeypatch.setattr(ai_client, "make_client", lambda key: srv.client(key))
    client.put("/api/me/api-key", json={"provider": "anthropic", "api_key": KEY})
    assert photo(client).json() == {"detail": "no_model"}


def test_system_prompt_requires_per_100_values_and_sanity_check():
    from app.ai.prompt import SYSTEM_PROMPT

    assert "ALWAYS per 100 g (per 100 ml for drinks), never per portion" in SYSTEM_PROMPT
    assert "sanity-check the portion total" in SYSTEM_PROMPT
    assert "state your assumption" in SYSTEM_PROMPT
    assert "respect it" in SYSTEM_PROMPT
