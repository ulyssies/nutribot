"""
Meal analysis via Claude Vision API.
Accepts raw photo bytes, returns structured nutrition estimates.
"""
from __future__ import annotations

import json
import logging
import os
import re
import base64

import anthropic

logger = logging.getLogger(__name__)

MEAL_ANALYSIS_PROMPT = """You are a nutrition analyst for a fitness tracking app. Analyze the meal in this photo.

If a human hand is visible in the frame, use it as a size reference to calibrate portion estimates.

Return ONLY a JSON object — no explanation, no markdown, no surrounding text:
{
  "meal_description": "<concise 3–8 word description of the meal>",
  "calories": <total estimated calories as integer>,
  "protein": <estimated grams of protein as integer>,
  "carbs": <estimated grams of carbohydrates as integer>,
  "fat": <estimated grams of fat as integer>
}

Guidelines:
- Be realistic — do not under or overestimate
- If multiple items are on the plate, estimate the combined total
- If the image is unclear, make your best estimate and reflect uncertainty in the description"""


async def analyze_meal_photo(photo_bytes: bytes) -> dict:
    """
    Send a meal photo to Claude Vision and return structured nutrition data.

    Args:
        photo_bytes: Raw image bytes (JPEG from Telegram).

    Returns:
        Dict with keys: meal_description, calories, protein, carbs, fat.

    Raises:
        ValueError: If the API response cannot be parsed as valid nutrition data.
    """
    client = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    image_data = base64.standard_b64encode(photo_bytes).decode("utf-8")

    message = await client.messages.create(
        model="claude-opus-4-6",
        max_tokens=512,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": image_data,
                        },
                    },
                    {
                        "type": "text",
                        "text": MEAL_ANALYSIS_PROMPT,
                    },
                ],
            }
        ],
    )

    response_text = message.content[0].text
    return _parse_nutrition_json(response_text)


def _parse_nutrition_json(text: str) -> dict:
    """
    Extract and validate the nutrition JSON from Claude's response.
    Handles cases where Claude wraps the JSON in prose or markdown fences.
    """
    # Try direct parse first
    try:
        data = json.loads(text.strip())
        return _validate(data)
    except (json.JSONDecodeError, KeyError, TypeError):
        pass

    # Fall back to extracting a JSON object from surrounding text
    match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if match:
        data = json.loads(match.group())
        return _validate(data)

    raise ValueError(f"Could not parse nutrition JSON from response: {text[:200]}")


def _validate(data: dict) -> dict:
    """Ensure required fields are present and coerce types."""
    required = ("meal_description", "calories", "protein", "carbs", "fat")
    for field in required:
        if field not in data:
            raise KeyError(f"Missing field: {field}")

    return {
        "meal_description": str(data["meal_description"]),
        "calories":         int(data["calories"]),
        "protein":          int(data["protein"]),
        "carbs":            int(data["carbs"]),
        "fat":              int(data["fat"]),
    }
