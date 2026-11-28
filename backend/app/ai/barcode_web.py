"""Barcode -> nutrition via the model's web search (Claude web search server tool / Gemini Google Search grounding).

Everything here is best effort: any failure is logged and reported as "not found" by the caller.
"""
import json
import logging
import re
import time

from google.genai import types

from app.ai import client as ai_client
from app.ai import gemini
from app.services.core import CATEGORIES

log = logging.getLogger("calorize.barcode_web")

AI_BUDGET_S = 40.0  # whole AI step
MAX_SEARCHES = 5
MAX_PAUSES = 3
CLAUDE_TOOL = {"type": "web_search_20260209", "name": "web_search", "max_uses": MAX_SEARCHES}
CLAUDE_TOOL_BASIC = {"type": "web_search_20250305", "name": "web_search", "max_uses": MAX_SEARCHES}

SHOPS = (
    "silpo.ua, atbmarket.com, novus.ua, auchan.ua, metro.zakaz.ua / zakaz.ua, fozzyshop.ua, varus.ua, "
    "rozetka.com.ua and the manufacturer's own site"
)

SHAPE = (
    '{"found": boolean, "title": string (Ukrainian), "brand": string|null, "category": one of '
    + ", ".join(CATEGORIES)
    + ', "is_drink": boolean, "quantity": string|null, "per100": {"calories": number (kcal), "proteins": number, '
    '"fats": number, "carbohydrates": number, "fiber": number, "sugar": number, "added_sugar": number, '
    '"sodium": number (mg), "saturated_fat": number}, "confidence": "high"|"medium"|"low", "source_url": string|null}'
)


def build_prompt(code: str, hint: dict | None) -> str:
    known = ""
    if hint:
        bits = [f"{k}: {v}" for k, v in hint.items() if v and k in ("title", "brand", "category", "quantity")]
        if bits:
            known = " Already known from Open Food Facts (may be incomplete): " + "; ".join(bits) + "."
    return (
        f"Find the packaged food product with the barcode (EAN/GTIN) {code} on the web and report its nutrition "
        f"facts per 100 g (per 100 ml for drinks) exactly as printed on the label.{known} "
        f"Prefer Ukrainian retailers and producers: {SHOPS}. Only use a page that clearly shows this barcode or "
        "this exact product. Never guess or invent values: if you cannot find reliable nutrition data for this "
        'exact product, answer {"found": false}. Write the title in Ukrainian. Use 0 for nutrients that are '
        "genuinely zero (for example mineral water). sodium is in mg per 100 g (salt g * 400). "
        "Reply with ONLY one JSON object, no markdown and no commentary, shaped like: " + SHAPE
    )


# ----------------------------------------------------------------- parsing & validation
def extract_json(text: str) -> dict | None:
    """Defensively pull the first JSON object out of a model reply (code fences, prose around it)."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        pass
                    break
        start = text.find("{", start + 1)
    return None


def _f(v, lo: float, hi: float) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def validate(d: dict | None) -> dict | None:
    """Normalize the model's answer. None when it says not found, is low confidence or fails sanity checks."""
    if not isinstance(d, dict) or d.get("found") is not True:
        return None
    title = str(d.get("title") or "").strip()
    if not title or str(d.get("confidence") or "").lower() == "low":
        return None
    p = d.get("per100")
    if not isinstance(p, dict):
        return None
    cal = _f(p.get("calories"), 0, 900)
    if cal is None:
        return None
    vals: dict[str, float] = {"calories": cal}
    for k, hi in (("proteins", 100), ("fats", 100), ("carbohydrates", 100), ("fiber", 100), ("sugar", 100),
                  ("added_sugar", 100), ("sodium", 40000), ("saturated_fat", 100)):
        raw = p.get(k)
        v = 0.0 if raw is None else _f(raw, 0, hi)
        if v is None:
            return None
        vals[k] = v
    if vals["proteins"] + vals["fats"] + vals["carbohydrates"] > 105:
        return None
    if vals["saturated_fat"] > vals["fats"] + 1 or vals["sugar"] > vals["carbohydrates"] + 1:
        return None
    category = d.get("category") if d.get("category") in CATEGORIES else "other"
    url = str(d.get("source_url") or "").strip()
    brand = str(d.get("brand") or "").strip() or None
    return {
        "title": title[:255],
        "brand": brand[:255] if brand else None,
        "category": category,
        "is_drink": bool(d.get("is_drink")),
        "quantity": str(d.get("quantity") or "").strip() or None,
        "per100": vals,
        "confidence": str(d.get("confidence") or "medium").lower(),
        "source_url": url[:1024] if url.startswith(("http://", "https://")) else None,
    }


# ----------------------------------------------------------------- providers
def _claude_lookup(client, model: str, prompt: str, deadline: float) -> tuple[str, str | None]:
    tool = CLAUDE_TOOL_BASIC if "haiku" in model else CLAUDE_TOOL
    messages: list[dict] = [{"role": "user", "content": prompt}]
    text, found_url = "", None
    for _ in range(MAX_PAUSES + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 1:
            raise TimeoutError("ai budget exhausted")
        resp = ai_client.create_message(
            client.with_options(timeout=remaining, max_retries=0) if hasattr(client, "with_options") else client,
            model=model,
            max_tokens=4000,
            output_config={"effort": "medium"},
            tools=[tool],
            messages=messages,
        )
        if resp.stop_reason == "refusal":
            raise ValueError("refusal")
        for b in resp.content:
            if b.type == "web_search_tool_result":
                c = getattr(b, "content", None)
                if isinstance(c, list):
                    found_url = found_url or next((getattr(r, "url", None) for r in c), None)
                else:
                    log.info("web search tool error: %s", getattr(c, "error_code", c))
        text = "".join(b.text for b in resp.content if b.type == "text") or text
        if resp.stop_reason != "pause_turn":
            return text, found_url
        messages = [messages[0], {"role": "assistant", "content": resp.content}]
    return text, found_url


def _gemini_lookup(client, model: str, prompt: str, deadline: float) -> tuple[str, str | None]:
    remaining = deadline - time.monotonic()
    if remaining <= 1:
        raise TimeoutError("ai budget exhausted")
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            http_options=types.HttpOptions(timeout=int(remaining * 1000)),
        ),
    )
    if gemini.blocked(resp):
        raise ValueError("blocked")
    url = None
    try:
        gm = resp.candidates[0].grounding_metadata
        for ch in (gm.grounding_chunks or []) if gm else []:
            if ch.web and ch.web.uri:
                url = ch.web.uri
                break
    except (AttributeError, IndexError):
        pass
    return (resp.text or ""), url


def lookup(provider: str, client, model: str, code: str, hint: dict | None = None) -> dict | None:
    """Web lookup for a barcode. Returns a validated product dict, None for "not found".

    Raises on provider/network errors (the caller treats those as not found but caches them more briefly).
    """
    deadline = time.monotonic() + AI_BUDGET_S
    prompt = build_prompt(code, hint)
    if provider == "gemini":
        text, url = _gemini_lookup(client, model, prompt, deadline)
    else:
        text, url = _claude_lookup(client, model, prompt, deadline)
    out = validate(extract_json(text))
    if out and not out["source_url"]:
        out["source_url"] = url
    return out
