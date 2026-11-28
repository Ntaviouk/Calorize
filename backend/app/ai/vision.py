"""Photo -> structured product JSON via Claude/Gemini vision + structured outputs (output_config.format)."""
import base64
import json

from fastapi import HTTPException

from app.ai import client as ai_client
from app.ai import gemini
from app.services.core import CATEGORIES

PRODUCT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "brand": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "category": {"type": "string", "enum": CATEGORIES},
        "is_drink": {"type": "boolean"},
        "default_portion_g": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "calories": {"type": "number"},
        "proteins": {"type": "number"},
        "fats": {"type": "number"},
        "carbohydrates": {"type": "number"},
        "fiber": {"type": "number"},
        "sugar": {"type": "number"},
        "sodium": {"type": "number"},
        "saturated_fat": {"type": "number"},
    },
    "required": [
        "title", "brand", "category", "is_drink", "default_portion_g", "calories", "proteins", "fats",
        "carbohydrates", "fiber", "sugar", "sodium", "saturated_fat",
    ],
    "additionalProperties": False,
}

INSTRUCTION = (
    "Look at this photo. If it shows a nutrition facts label or packaged product, read the values per 100 g "
    "(or per 100 ml for drinks) exactly as printed. If it shows a prepared dish or food, estimate typical "
    "values per 100 g for that dish. Give the title in the language written on the package, otherwise in "
    "Ukrainian. sodium is in milligrams per 100 g (convert from salt: salt g * 400). Use 0 for unknown "
    "numbers. default_portion_g is the pack/serving size in grams if visible, else a typical portion."
)


def product_from_photo(
    provider: str, client, model: str, image: bytes, media_type: str, hint: str | None = None
) -> dict:
    instruction = INSTRUCTION
    if hint:
        instruction += f" The product is probably: {hint[:200]}."
    if provider == "gemini":
        return gemini.product_from_photo(client, model, image, media_type, instruction, PRODUCT_SCHEMA)
    try:
        resp = ai_client.create_message(
            client,
            model=model,
            max_tokens=4000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": PRODUCT_SCHEMA}},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64.standard_b64encode(image).decode(),
                            },
                        },
                        {"type": "text", "text": instruction},
                    ],
                }
            ],
        )
    except ai_client.API_ERRORS as e:
        raise ai_client.map_error(e)
    if resp.stop_reason == "refusal":
        raise HTTPException(400, "ai_error: the image could not be processed")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except ValueError:
        raise HTTPException(400, "ai_error: unreadable response")
