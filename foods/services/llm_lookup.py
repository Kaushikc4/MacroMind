"""LLM fallback for foods the local DB and USDA can't identify.

Calls Gemini (free tier, gemini-2.5-flash) with a tight Pydantic schema,
applies hard sanity bounds on every macro, and returns either a validated
dict or raises an explicit LLMOutOfBoundsError that the view turns into a
user-facing prompt to enter the food manually.

Banking-grade: bounds are conservative (kcal 0-900/100g, macro grams 0-100).
We do NOT trust the LLM output; the user must confirm before persistence.
"""

from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, ValidationError, field_validator

from django.conf import settings

from foods.models import GRAMS_MAX_PER_100G, KCAL_MAX_PER_100G


class LLMOutOfBoundsError(ValueError):
    """LLM returned a value outside physical sanity bounds."""


class FoodMacros(BaseModel):
    """Strict schema for the LLM's structured output."""

    name: str = Field(min_length=1, max_length=200)
    kcal_per_100g: Decimal = Field(ge=0, le=Decimal(KCAL_MAX_PER_100G))
    protein_g_per_100g: Decimal = Field(ge=0, le=Decimal(GRAMS_MAX_PER_100G))
    carb_g_per_100g: Decimal = Field(ge=0, le=Decimal(GRAMS_MAX_PER_100G))
    fat_g_per_100g: Decimal = Field(ge=0, le=Decimal(GRAMS_MAX_PER_100G))
    fiber_g_per_100g: Decimal = Field(ge=0, le=Decimal(GRAMS_MAX_PER_100G), default=Decimal('0'))
    common_portion_label: Optional[str] = Field(default=None, max_length=64)
    common_portion_g: Optional[Decimal] = Field(default=None, ge=Decimal('0.01'), le=Decimal('5000'))
    confidence: Decimal = Field(ge=0, le=1)

    @field_validator('kcal_per_100g', 'protein_g_per_100g', 'carb_g_per_100g',
                     'fat_g_per_100g', 'fiber_g_per_100g', mode='before')
    @classmethod
    def coerce_to_decimal(cls, v):
        if v is None:
            return Decimal('0')
        return Decimal(str(v))


SYSTEM_PROMPT = """You are a nutrition database assistant. The user will name a food item.
Return JSON conforming to this schema:
{
  "name": "<canonical food name, e.g. 'Paneer butter masala'>",
  "kcal_per_100g": <number 0-900>,
  "protein_g_per_100g": <number 0-100>,
  "carb_g_per_100g": <number 0-100>,
  "fat_g_per_100g": <number 0-100>,
  "fiber_g_per_100g": <number 0-100>,
  "common_portion_label": "<e.g. '1 katori', '1 cup'>" or null,
  "common_portion_g": <number> or null,
  "confidence": <0.0-1.0>
}

Use restaurant-style preparation as baseline unless the user specifies homemade.
Round macros to one decimal. Use Indian portion sizes (katori, roti, etc.) when applicable.
Return ONLY the JSON object, no prose.
"""

GEMINI_MODEL = 'gemini-2.5-flash'


def _build_default_client():
    """Build the real Gemini client. Imported lazily so tests can run
    without the google-genai package being importable in CI."""
    from google import genai
    return genai.Client(api_key=settings.GEMINI_API_KEY)


def _call_gemini(client, query: str) -> str:
    """Call Gemini and return raw response text."""
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=f'{SYSTEM_PROMPT}\n\nFood: {query}',
        config={
            'response_mime_type': 'application/json',
            'temperature': 0.1,
        },
    )
    return response.text or ''


def fetch(query: str, client=None) -> FoodMacros:
    """Ask Gemini for macro estimates for `query`.

    Returns a validated FoodMacros. Raises LLMOutOfBoundsError if Pydantic
    rejects the response (out-of-bounds value, missing field, wrong type).
    Caller is expected to show this to the user as 'we couldn't get reliable
    data — please enter manually'.

    `client` is injectable for testing; production passes None to get a real one.
    """
    if client is None:
        client = _build_default_client()

    raw = _call_gemini(client, query).strip()

    # Strip optional markdown fencing the model sometimes adds.
    if raw.startswith('```'):
        raw = raw.split('```', 2)[1]
        if raw.startswith('json'):
            raw = raw[4:]
        raw = raw.strip()

    try:
        return FoodMacros.model_validate_json(raw)
    except ValidationError as e:
        raise LLMOutOfBoundsError(str(e)) from e
