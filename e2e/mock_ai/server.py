#!/usr/bin/env python3
"""Fake Anthropic and Gemini APIs for the Robot Framework E2E suite (standard library only).

The backend talks to this server through the SDKs' own base-URL switches, no production code is involved:

    ANTHROPIC_BASE_URL=http://127.0.0.1:4010        (anthropic SDK)
    GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:4010    (google-genai SDK)

What the app calls, and what is answered here:

    GET  /v1/models                        key validation (key containing "invalid" -> 401)
    POST /v1/messages                      Antonia chat loop, barcode web lookup, product-from-photo
    GET  /v1/models (x-goog-api-key)       Gemini key validation + model list (also under /v1beta)
    POST /v1/models/<m>:generateContent    Gemini chat (also under /v1beta)

Replies are scripted by keywords in the user's text (see `decide`), so tests stay deterministic:

    "гречк" / "buckwheat"      search_products -> add_food_entries -> confirmation (the diary entry is real)
    "води" / "water" + N мл    log_water
    "вага" / "weigh" + N       log_weight
    "тренув" / "workout"       log_activity (gym, 30 min)
    "запам'ятай" / "remember"  save_memory_fact
    "новий продукт"            create_product -> add_food_entries
    "__error_rate__"           HTTP 429          "__error_overloaded__"  HTTP 529
    "__slow__"                 answers after 2 s
    anything else              a plain echo answer

Control endpoints for tests: GET /__mock/requests (recorded calls), DELETE /__mock/requests, GET /__mock/health.
"""
import argparse
import json
import os
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LATENCY_S = float(os.environ.get("MOCK_AI_LATENCY_MS", "120")) / 1000
RECORDED: list[dict] = []
LOCK = threading.Lock()

GEMINI_MODELS = [
    ("gemini-2.5-flash", "Gemini 2.5 Flash", "Retired generation (hidden by the app)"),
    ("gemini-3.1-pro-preview", "Gemini 3.1 Pro Preview", "Most capable Gemini model"),
    ("gemini-3.1-flash", "Gemini 3.1 Flash", "Fast and cheap"),
    ("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite", "Cheapest and fastest"),
]

WEB_PRODUCT = {
    "found": True, "title": "Йогурт грецький (знайдено в мережі)", "brand": "Тестове молоко", "category": "dairy",
    "is_drink": False, "quantity": "140 г",
    "per100": {"calories": 97, "proteins": 9, "fats": 5, "carbohydrates": 4, "fiber": 0, "sugar": 4, "added_sugar": 0,
               "sodium": 40, "saturated_fat": 3},
    "confidence": "high", "source_url": "https://example.com/yogurt",
}
PHOTO_PRODUCT = {
    "title": "Печиво з етикетки", "brand": "Тест", "category": "sweets", "is_drink": False, "default_portion_g": 30,
    "calories": 450, "proteins": 6, "fats": 18, "carbohydrates": 65, "fiber": 2, "sugar": 25, "sodium": 380,
    "saturated_fat": 8,
}


# ------------------------------------------------------------------ scenario engine
class Turn:
    """What the model sees: the user's latest real message plus the tool results already collected for it."""

    def __init__(self, text: str, context: str, has_image: bool, results: list[tuple[str, object]]):
        self.text, self.context, self.has_image, self.results = text, context, has_image, results
        self.image_count = 0

    @property
    def date(self) -> str:
        m = re.search(r"selected_date: (\d{4}-\d{2}-\d{2})", self.context)
        return m.group(1) if m else time.strftime("%Y-%m-%d")

    @property
    def meal(self) -> int:
        m = re.search(r"preferred_meal: (\d)", self.context)
        return int(m.group(1)) if m else 2

    def result(self, name: str):
        for n, r in self.results:
            if n == name:
                return r
        return None


def _num(pattern: str, text: str, default: float) -> float:
    m = re.search(pattern, text)
    return float(m.group(1).replace(",", ".")) if m else default


def decide(turn: Turn) -> tuple[str, object]:
    """('tool', [(name, args), ...]) or ('text', str)."""
    t = turn.text.lower()
    done = {n for n, _ in turn.results}

    if "гречк" in t or "buckwheat" in t:
        grams = _num(r"(\d+(?:[.,]\d+)?)\s*(?:г\b|g\b|гр)", t, 200)
        if "search_products" not in done:
            return "tool", [("search_products", {"query": "гречка"})]
        if "add_food_entries" not in done:
            found = turn.result("search_products") or []
            if not found:
                return "text", "Не знайшла гречку в каталозі."
            entry = {
                "date": turn.date, "meal": turn.meal, "product_id": found[0]["id"], "product": None, "grams": grams,
                "approximate": False, "calories": None, "proteins": None, "fats": None, "carbohydrates": None,
                "is_drink": None, "category": None,
            }
            return "tool", [("add_food_entries", {"entries": [entry]})]
        added = (turn.result("add_food_entries") or {}).get("added", [{}])[0]
        return "text", f"Додала {added.get('product', 'гречку')}, {grams:g} г: {added.get('calories', '?')} ккал."

    if "новий продукт" in t or "create product" in t:
        if "create_product" not in done:
            return "tool", [("create_product", {
                "title": "Тестовий батончик", "category": "snacks", "is_drink": False, "default_portion_g": 40,
                "calories": 400, "proteins": 10, "fats": 20, "carbohydrates": 45, "fiber": None, "sugar": None,
                "sodium": None, "saturated_fat": None})]
        if "add_food_entries" not in done:
            product = turn.result("create_product") or {}
            entry = {
                "date": turn.date, "meal": turn.meal, "product_id": product.get("id"), "product": None, "grams": 40,
                "approximate": True, "calories": None, "proteins": None, "fats": None, "carbohydrates": None,
                "is_drink": None, "category": None,
            }
            return "tool", [("add_food_entries", {"entries": [entry]})]
        return "text", "Створила новий продукт «Тестовий батончик» і додала його в щоденник."

    if ("води" in t or "water" in t) and re.search(r"\d+\s*(?:мл|ml)", t):
        ml = int(_num(r"(\d+)\s*(?:мл|ml)", t, 250))
        if "log_water" not in done:
            return "tool", [("log_water", {"date": turn.date, "ml": ml})]
        return "text", f"Записала {ml} мл води."

    if "вага" in t or "weigh" in t:
        kg = _num(r"(\d+(?:[.,]\d+)?)", t, 80)
        if "log_weight" not in done:
            return "tool", [("log_weight", {"date": turn.date, "kg": kg})]
        return "text", f"Записала вагу {kg:g} кг."

    if "тренув" in t or "workout" in t:
        if "log_activity" not in done:
            return "tool", [("log_activity", {"date": turn.date, "activity_type": "gym", "duration_minutes": 30,
                                              "kcal_burned": None})]
        return "text", "Записала тренування: зал, 30 хв."

    if "запам'ятай" in t or "запамятай" in t or "remember" in t:
        fact = re.sub(r"^.*?(запам'ятай|запамятай|remember)[:,]?\s*", "", turn.text, flags=re.I).strip() or turn.text
        if "save_memory_fact" not in done:
            return "tool", [("save_memory_fact", {"fact": fact})]
        return "text", "Запам'ятала."

    if turn.has_image:
        note = f" Врахувала уточнення: «{turn.text[:80]}»." if turn.text else ""
        return "text", "Бачу фото. Схоже на страву, приблизно 350 ккал." + note
    return "text", f"Це тестова відповідь Антонії: «{turn.text[:80]}»"


# ------------------------------------------------------------------ provider adapters
def split_context(text: str) -> tuple[str, str]:
    m = re.search(r"<context>(.*?)</context>\s*", text, re.S)
    if not m:
        return "", text
    return m.group(1), text[m.end():].strip()


def anthropic_turn(body: dict) -> Turn:
    messages = body.get("messages", [])
    idx = -1
    for i, m in enumerate(messages):
        if m.get("role") != "user":
            continue
        c = m.get("content")
        if isinstance(c, str) or any(b.get("type") == "text" for b in c):
            idx = i
    last = messages[idx] if idx >= 0 else {"content": ""}
    c = last["content"]
    blocks = [{"type": "text", "text": c}] if isinstance(c, str) else c
    text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    ctx, user_text = split_context(text)
    has_image = any(b.get("type") == "image" for b in blocks)
    names: dict[str, str] = {}
    results: list[tuple[str, object]] = []
    for m in messages[idx + 1:]:
        c = m.get("content")
        if not isinstance(c, list):
            continue
        for b in c:
            if b.get("type") == "tool_use":
                names[b["id"]] = b["name"]
            elif b.get("type") == "tool_result" and not b.get("is_error"):
                try:
                    payload = json.loads(b.get("content") or "null")
                except ValueError:
                    payload = b.get("content")
                results.append((names.get(b["tool_use_id"], "?"), payload))
    turn = Turn(user_text, ctx, has_image, results)
    turn.image_count = sum(1 for b in blocks if b.get("type") == "image")
    return turn


def gemini_turn(body: dict) -> Turn:
    contents = body.get("contents", [])
    idx = -1
    for i, c in enumerate(contents):
        if c.get("role") == "user" and any("text" in p or "inlineData" in p for p in c.get("parts", [])):
            idx = i
    last = contents[idx] if idx >= 0 else {"parts": []}
    parts = last.get("parts", [])
    text = "\n".join(p["text"] for p in parts if "text" in p)
    ctx, user_text = split_context(text)
    results = []
    for c in contents[idx + 1:]:
        for p in c.get("parts", []):
            fr = p.get("functionResponse")
            if fr and "output" in (fr.get("response") or {}):
                results.append((fr["name"], fr["response"]["output"]))
    return Turn(user_text, ctx, any("inlineData" in p for p in parts), results)


def anthropic_reply(model: str, kind: str, payload) -> dict:
    if kind == "tool":
        content = [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:16], "name": n, "input": a} for n, a in payload]
        stop = "tool_use"
    else:
        content, stop = [{"type": "text", "text": payload}], "end_turn"
    return {"id": "msg_" + uuid.uuid4().hex[:16], "type": "message", "role": "assistant", "model": model,
            "content": content, "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 8}}


def gemini_reply(kind: str, payload) -> dict:
    if kind == "tool":
        parts = [{"functionCall": {"name": n, "args": a}} for n, a in payload]
    else:
        parts = [{"text": payload}]
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP", "index": 0}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8, "totalTokenCount": 20}}


# ------------------------------------------------------------------ HTTP handler
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet
        if os.environ.get("MOCK_AI_VERBOSE"):
            super().log_message(fmt, *args)

    # -- helpers
    def _send(self, status: int, body: dict | list | None):
        raw = json.dumps(body if body is not None else {}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json_body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            return {}

    def _record(self, **kw):
        with LOCK:
            RECORDED.append({"at": time.time(), "method": self.command, "path": self.path.split("?")[0], **kw})

    def _anthropic_error(self, status: int, etype: str, message: str):
        self._send(status, {"type": "error", "error": {"type": etype, "message": message}})

    def _key(self) -> str:
        bearer = (self.headers.get("authorization") or "").removeprefix("Bearer ")  # anthropic SDK 2.x
        return self.headers.get("x-api-key") or bearer or self.headers.get("x-goog-api-key") or ""

    # -- routing
    def do_GET(self):
        path = urlparse(self.path)
        if path.path == "/__mock/health":
            return self._send(200, {"status": "ok"})
        if path.path == "/__mock/requests":
            with LOCK:
                return self._send(200, list(RECORDED))
        if path.path == "/v1/models" and not self.headers.get("x-goog-api-key"):
            self._record(kind="models", provider="anthropic")
            if "invalid" in self._key():
                return self._anthropic_error(401, "authentication_error", "invalid x-api-key")
            ids = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
            data = [{"id": i, "type": "model", "display_name": i, "created_at": "2026-01-01T00:00:00Z"} for i in ids]
            return self._send(200, {"data": data, "has_more": False, "first_id": ids[0], "last_id": ids[-1]})
        if path.path in ("/v1beta/models", "/v1/models"):  # google-genai uses /v1 when a custom base URL is set
            self._record(kind="models", provider="gemini")
            if "invalid" in self._key():
                return self._send(400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.",
                                                  "status": "INVALID_ARGUMENT"}})
            models = [{"name": f"models/{i}", "displayName": d, "description": desc, "version": "1",
                       "supportedGenerationMethods": ["generateContent", "countTokens"]} for i, d, desc in GEMINI_MODELS]
            models.append({"name": "models/gemini-embedding-001", "displayName": "Embedding", "description": "",
                           "supportedGenerationMethods": ["embedContent"]})
            return self._send(200, {"models": models})
        self._send(404, {"error": "unknown path " + path.path})

    def do_DELETE(self):
        if self.path.split("?")[0] == "/__mock/requests":
            with LOCK:
                RECORDED.clear()
            return self._send(200, {"cleared": True})
        self._send(404, {"error": "unknown path"})

    def do_POST(self):
        path = urlparse(self.path).path
        body = self._json_body()
        if path == "/v1/messages":
            return self._anthropic_messages(body)
        m = re.match(r"^/v1(?:beta)?/models/([^:]+):generateContent$", path)
        if m:
            return self._gemini_generate(m.group(1), body)
        self._send(404, {"error": "unknown path " + path})

    # -- Anthropic
    def _anthropic_messages(self, body: dict):
        model = body.get("model", "claude-haiku-5-5")
        if "invalid" in self._key():
            self._record(kind="messages", provider="anthropic", model=model, status=401)
            return self._anthropic_error(401, "authentication_error", "invalid x-api-key")
        tools = body.get("tools") or []
        fmt = (body.get("output_config") or {}).get("format") or {}
        first_text = ""
        msgs = body.get("messages") or []
        if msgs:
            c = msgs[-1].get("content")
            first_text = c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if b.get("type") == "text")

        if any(str(t.get("type", "")).startswith("web_search") for t in tools):  # barcode web lookup
            self._record(kind="web_lookup", provider="anthropic", model=model)
            code = (re.search(r"barcode \(EAN/GTIN\) (\d+)", first_text) or [None, ""])[1]
            found = WEB_PRODUCT if code.startswith("4829") else {"found": False}
            time.sleep(LATENCY_S)
            return self._send(200, anthropic_reply(model, "text", json.dumps(found, ensure_ascii=False)))
        if fmt.get("type") == "json_schema":  # product from photo
            self._record(kind="photo_product", provider="anthropic", model=model)
            time.sleep(LATENCY_S)
            return self._send(200, anthropic_reply(model, "text", json.dumps(PHOTO_PRODUCT, ensure_ascii=False)))

        turn = anthropic_turn(body)
        self._record(kind="chat", provider="anthropic", model=model, text=turn.text, has_image=turn.has_image, image_count=turn.image_count, steps=len(turn.results),
                     betas=self.headers.get("anthropic-beta"), tools=len(tools), key_hint=self._key()[-4:])
        if "__error_rate__" in turn.text:
            return self._anthropic_error(429, "rate_limit_error", "rate limited by the mock")
        if "__error_overloaded__" in turn.text:
            return self._anthropic_error(529, "overloaded_error", "Overloaded")
        time.sleep(2.0 if "__slow__" in turn.text else LATENCY_S)
        kind, payload = decide(turn)
        self._send(200, anthropic_reply(model, kind, payload))

    # -- Gemini
    def _gemini_generate(self, model: str, body: dict):
        if "invalid" in self._key():
            return self._send(400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.",
                                              "status": "INVALID_ARGUMENT"}})
        turn = gemini_turn(body)
        self._record(kind="chat", provider="gemini", model=model, text=turn.text, steps=len(turn.results))
        if "__error_rate__" in turn.text:
            return self._send(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
        time.sleep(LATENCY_S)
        kind, payload = decide(turn)
        self._send(200, gemini_reply(kind, payload))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("MOCK_AI_PORT", "4010")))
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"mock AI listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
